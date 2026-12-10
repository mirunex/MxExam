import random
from collections import defaultdict
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from pypdf import PdfReader, errors
from core.forms import (GroupForm, AdminGroupForm, ExamForm, InstitutionForm, PDFUploadForm, TeacherForm, AdminStudentEditForm, StudentForm)
from core.models import Group, ExamSession, Answer
from core.models.exam import Exam
from core.models.question import Question
from core.models.result import ExamResult
from core.services.pdf_import import parse_test_questions, parse_written_questions
from django.contrib.auth import get_user_model
from django.contrib.auth import authenticate, login
from django.conf import settings
from core.models import Institution
from core.forms import InstitutionAdminForm
from core.code_import import parse_code_tasks
from core.code_runner import run_python
from core.models import CodeTask, CodeTestCase
import json
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.views.decorators.http import require_POST
from core.code_runner import check_task
from core.models import CodeSubmission, CodeSubmissionAttempt
from core.excel_import import parse_students_excel
from django.db.models import Count, Q
from django.utils import timezone
from core.models import Violation
from datetime import timedelta
from django.utils.dateparse import parse_datetime
from core.models import ExamEvent
from core.code_runner import (
    run_code, run_code_timed, assess_time_complexity,
    complexity_timeout_message, LANGUAGES,
)
from core.excel_tasks import parse_tasks_excel, count_tasks_by_points
from core.task_build import build_tests
import math
import re
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

User = get_user_model()


def effective_task_max_score(exam, selected_tasks, task):
    base_total = sum(float(item.points) for item in selected_tasks)
    if exam.maximum_score is None or base_total <= 0:
        return float(task.points)
    return float(exam.maximum_score) * float(task.points) / base_total


ACTIVE_SESSION_GRACE = timedelta(seconds=45)
VIOLATION_KINDS = {'tab_hidden', 'window_blur', 'paste'}


def exam_has_active_sessions(exam, now=None):
    now = now or timezone.now()
    return ExamSession.objects.filter(
        exam=exam,
        last_seen_at__gte=now - ACTIVE_SESSION_GRACE,
    ).exists()


def current_warning_count(student, exam, session=None):
    session = session or ExamSession.objects.filter(student=student, exam=exam).first()
    warnings = Violation.objects.filter(student=student, exam=exam)
    if session and session.warning_reset_at:
        warnings = warnings.filter(created_at__gt=session.warning_reset_at)
    return warnings.count()


def warning_limit(exam):
    return max(1, int(exam.max_warnings or 3))


def problem_reset_limit(exam):
    return max(0, int(exam.max_problem_resets or 0))


def student_is_warning_blocked(student, exam, session=None):
    session = session or ExamSession.objects.filter(student=student, exam=exam).first()
    return bool(session and current_warning_count(student, exam, session) >= warning_limit(exam))


def student_accessible_exams(student):
    return Exam.objects.filter(groups__students=student).filter(
        Q(restrict_to_selected_students=False) | Q(allowed_students=student)
    ).distinct()


def parse_exam_source_file(exam, upload):
    questions, code_tasks, errors = [], [], []
    try:
        upload.seek(0)
        if exam.exam_type == 'code':
            code_tasks, errors = parse_tasks_excel(upload)
            if not errors:
                for index, task in enumerate(code_tasks, start=1):
                    errors.extend(build_tests(index, task))
        else:
            reader = PdfReader(upload)
            full_text = '\n'.join(page.extract_text() or '' for page in reader.pages)
            if not full_text.strip():
                errors.append('No readable text was found in the PDF.')
            elif exam.exam_type == 'written':
                questions, errors = parse_written_questions(full_text)
            else:
                questions, errors = parse_test_questions(full_text)
    except Exception:
        errors.append('The selected file could not be read.')

    found = code_tasks if exam.exam_type == 'code' else questions
    if exam.exam_type == 'code' and exam.enforce_time_complexity:
        missing = [
            str(task.get('number', index))
            for index, task in enumerate(code_tasks, start=1)
            if not task.get('time_complexity')
        ]
        if missing:
            errors.append(
                'Time complexity enforcement is enabled, but these Excel tasks have no valid complexity: '
                + ', '.join(missing) + '.'
            )
    if not found and not errors:
        errors.append('No problems were found in the selected file.')
    return questions, code_tasks, errors


def apply_exam_source_file(exam, teacher, upload, questions, code_tasks):
    old_source_name = exam.source_file.name if exam.source_file else None
    old_pending_name = exam.pending_source_file.name if exam.pending_source_file else None

    new_distribution = {}
    if exam.exam_type == 'code':
        available = count_tasks_by_points(code_tasks)
        old_distribution = exam.task_distribution or {}
        for points_key, count in available.items():
            try:
                requested = int(old_distribution.get(points_key, count))
            except (TypeError, ValueError):
                requested = count
            new_distribution[points_key] = min(max(requested, 0), count)
        if not any(new_distribution.values()):
            new_distribution = available

    upload.seek(0)
    with transaction.atomic():
        exam.questions.filter(is_archived=False).update(is_archived=True)
        exam.code_tasks.filter(is_archived=False).update(is_archived=True)
        new_version = exam.content_version + 1

        if exam.exam_type == 'code':
            for task in code_tasks:
                code_task = CodeTask.objects.create(
                    exam=exam,
                    language=task.get('language', 'python'),
                    title=task['title'],
                    title_en=task.get('title_en', ''),
                    title_ru=task.get('title_ru', ''),
                    description=task['description'],
                    description_en=task.get('description_en', ''),
                    description_ru=task.get('description_ru', ''),
                    reference_code=task['reference_code'],
                    points=task['points'],
                    time_complexity=task.get('time_complexity', ''),
                    starter_code=task['starter_code'],
                    content_version=new_version,
                )
                CodeTestCase.objects.bulk_create([
                    CodeTestCase(task=code_task, input_data=inp, expected_output=out, is_hidden=hidden)
                    for inp, out, hidden in task['tests']
                ])
            exam.task_distribution = new_distribution
        else:
            Question.objects.bulk_create([
                Question(
                    exam=exam,
                    created_by=teacher,
                    question_type=exam.exam_type,
                    content_version=new_version,
                    **question,
                )
                for question in questions
            ])
            exam.task_distribution = {}

        exam.source_file = upload
        exam.pending_source_file = None
        exam.content_version = new_version
        exam.save(update_fields=['source_file', 'pending_source_file', 'task_distribution', 'content_version'])

    new_source_name = exam.source_file.name
    for old_name in (old_source_name, old_pending_name):
        if old_name and old_name != new_source_name:
            exam.source_file.storage.delete(old_name)

def role_login_view(request, allowed_roles, title, subtitle, role_heading='Student Login'):
    if request.user.is_authenticated:
        return redirect('dashboard')

    error = None
    remember_me = request.POST.get('remember_me') == 'on' if request.method == 'POST' else True

    if request.method == 'POST':
        identifier = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(request, username=identifier, password=password)

        if user and user.role in allowed_roles:
            login(request, user)
            if remember_me:
                request.session.set_expiry(getattr(settings, 'SESSION_COOKIE_AGE', 60 * 60 * 24 * 14))
            else:
                request.session.set_expiry(0)
            return redirect('dashboard')

        error = 'The username, password, or account type is incorrect.'

    return render(request, 'login.html', {
        'error': error,
        'login_title': title,
        'login_subtitle': subtitle,
        'login_role_heading': role_heading,
        'remember_me': remember_me,
    })


def user_login_view(request):
    return role_login_view(request, ('teacher', 'student'), 'MxExam', 'Enter your account details to continue', 'Student Login')


def student_login_view(request):
    return role_login_view(request, ('student',), 'MxExam', 'Enter your account details to continue', 'Student Login')


def teacher_login_view(request):
    return role_login_view(request, ('teacher',), 'MxExam', 'Enter your account details to continue', 'Teacher Login')


def admin_login_view(request):
    return role_login_view(request, ('admin',), 'MxExam', 'Enter your account details to continue', 'Admin Login')


def superadmin_login_view(request):
    return role_login_view(request, ('superadmin',), 'MxExam', 'Enter your account details to continue', 'Super Admin Login')
@login_required
def admin_dashboard(request):
    if not request.user.is_admin():
        return redirect('dashboard')

    institution = request.user.institution

    context = {
        'institution': institution,
        'teacher_count': User.objects.filter(
            institution=institution, role='teacher'
        ).count(),
        'student_count': User.objects.filter(
            institution=institution, role='student'
        ).count(),
    }

    return render(request, 'admin_dashboard.html', context)

@login_required
def institution_admin_create_view(request, institution_id):
    # Superadmin yoxlaması
    if not request.user.is_superadmin():
        return redirect('dashboard')

    institution = get_object_or_404(Institution, id=institution_id)

    if request.method == 'POST':
        form = InstitutionAdminForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.role = 'admin'
            user.institution = institution
            user.save()

            messages.success(
                request,
                f"'{institution.name}'  administrator created successfully.",
            )
            return redirect('superadmin_dashboard')
    else:
        form = InstitutionAdminForm()

    return render(
        request,
        'institution_admin_create.html',
        {
            'form': form,
            'institution': institution,
        },
    )
@login_required
def teacher_create_view(request):

    if not request.user.is_admin():
        return redirect('dashboard')

    if request.method == 'POST':
        form = TeacherForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.role = 'teacher'
            user.institution = request.user.institution  
            user.save()

            messages.success(request, "Teacher created successfully.")
            return redirect('admin_dashboard')
    else:
        form = TeacherForm()

    return render(request, 'teacher_create.html', {'form': form})
@login_required
def admin_groups_view(request):
    if not request.user.is_admin():
        return redirect('dashboard')

    institution = request.user.institution

    if request.method == 'POST':
        form = AdminGroupForm(
            request.POST,
            institution=institution,
        )

        if form.is_valid():
            group = form.save(commit=False)
            group.institution = institution
            group.save()
            form.save_m2m()

            messages.success(
                request,
                f"'{group.name}' group created successfully.",
            )
            return redirect('admin_groups')
    else:
        form = AdminGroupForm(institution=institution)

    groups = Group.objects.filter(
        institution=institution,
    ).prefetch_related('teachers').order_by('name')

    return render(request, 'admin_groups.html', {
        'group_form': form,
        'groups': groups,
    })
@login_required
def institution_create_view(request):
    # Superadmin yoxlaması
    if not request.user.is_superadmin():
        return redirect('dashboard')

    if request.method == 'POST':
        form = InstitutionForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Institution created successfully.")
            return redirect('superadmin_dashboard')
    else:
        form = InstitutionForm()

    return render(request, 'institution_create.html', {'form': form})
@login_required
def dashboard_view(request):
    if request.user.is_teacher():
        return redirect('teacher_dashboard')
    
    if request.user.is_superadmin():
        return redirect('superadmin_dashboard')
    
    if request.user.is_admin():
        return redirect('admin_dashboard')
    return redirect('student_dashboard')

def teacher_dashboard(request):
    if not request.user.is_authenticated:
        return redirect('teacher_login')
    if not request.user.is_teacher():
        return redirect('student_dashboard')

    exams = Exam.objects.filter(created_by=request.user).order_by('-created_at')
    now = timezone.now()
    language_names = {'python': 'Python', 'java': 'Java'}
    for exam in exams:
        exam.exam_question_count = 0
        if exam.start_time and exam.end_time:
            duration_minutes = max(0, int((exam.end_time - exam.start_time).total_seconds() // 60))
        else:
            duration_minutes = exam.duration_minutes
        duration_hours, duration_remainder = divmod(duration_minutes, 60)
        if duration_hours and duration_remainder:
            exam.info_duration = f'{duration_hours}h {duration_remainder}m'
        elif duration_hours:
            exam.info_duration = f'{duration_hours}h'
        else:
            exam.info_duration = f'{duration_remainder} min'
        # If a replacement is waiting for students to re-enter, show the
        # newest uploaded file in the modal and make that file downloadable.
        displayed_source_file = exam.pending_source_file or exam.source_file
        exam.info_source_filename = (
            displayed_source_file.name.rsplit('/', 1)[-1]
            if displayed_source_file else 'Original file not stored — upload it again below'
        )
        exam.info_pending_file_name = (
            exam.pending_source_file.name.rsplit('/', 1)[-1]
            if exam.pending_source_file else ''
        )
        exam.info_editable = not exam.sessions.exists() and not exam.results.exists()
        exam.info_end_editable = exam.sessions.exists()
        edit_settings = {
            'title': exam.title,
            'start_time': timezone.localtime(exam.start_time).strftime('%Y-%m-%dT%H:%M') if exam.start_time else '',
            'end_time': timezone.localtime(exam.end_time).strftime('%Y-%m-%dT%H:%M') if exam.end_time else '',
            'max_warnings': exam.max_warnings,
            'max_problem_resets': exam.max_problem_resets,
            'maximum_score': exam.maximum_score or '',
            'allowed_languages': exam.allowed_languages or [],
            'allow_copy_paste': exam.allow_copy_paste,
            'hide_task_titles': exam.hide_task_titles,
            'questions_per_student': exam.questions_per_student,
            'task_distribution': [],
        }
        if exam.exam_type == 'code':
            exam.info_problem_reset_limit = exam.max_problem_resets
            grouped_points = {}
            for points in exam.code_tasks.filter(content_version=exam.content_version, is_archived=False).values_list('points', flat=True):
                points = float(points)
                grouped_points[points] = grouped_points.get(points, 0) + 1

            distribution = exam.task_distribution or {}
            problem_parts = []
            selected_points_total = 0.0
            for points, available in sorted(grouped_points.items()):
                requested = distribution.get(format(points, 'g'), available)
                try:
                    requested = max(0, int(requested))
                except (TypeError, ValueError):
                    requested = 0
                selected_count = min(requested, available)
                exam.exam_question_count += selected_count
                if selected_count:
                    problem_parts.append(f'{format(points, "g")} points × {selected_count}')
                    selected_points_total += points * selected_count
                edit_settings['task_distribution'].append({
                    'key': format(points, 'g'),
                    'available': available,
                    'selected': requested,
                })

            exam.info_problem_limit = ', '.join(problem_parts) or 'No problems selected'
            maximum_score = exam.maximum_score if exam.maximum_score is not None else selected_points_total
            edit_settings['maximum_score'] = maximum_score
            exam.info_maximum_score = f'{maximum_score:.2f}'
            exam.info_languages = ', '.join(
                language_names.get(language, language.title())
                for language in (exam.allowed_languages or [])
            ) or 'Not set'
        else:
            exam.info_problem_reset_limit = 'Not applicable'
            question_points = sorted(
                (float(points) for points in exam.questions.filter(content_version=exam.content_version, is_archived=False).values_list('points', flat=True)),
                reverse=True,
            )
            requested = exam.questions_per_student
            selected_points = question_points[:requested] if requested and requested < len(question_points) else question_points
            exam.exam_question_count = len(selected_points)
            exam.info_problem_limit = f'{len(selected_points)} of {len(question_points)} questions per student'
            exam.info_maximum_score = f'{sum(selected_points):.2f}'
            exam.info_languages = 'Not applicable'

        edit_settings['question_count'] = exam.questions.filter(content_version=exam.content_version, is_archived=False).count()
        exam.info_edit_settings = json.dumps(edit_settings)

        end_time = exam.scheduled_end_time()
        if exam.start_time and now < exam.start_time:
            exam.info_status = 'Upcoming'
        elif end_time and now >= end_time:
            exam.info_status = 'Ended'
        else:
            exam.info_status = 'Active'

    User = get_user_model()
    groups = request.user.teacher_groups.all()
    return render(request, 'teacher_dashboard.html', {
        'exams': exams,
        'teacher_group_count': groups.count(),
        'teacher_student_count': User.objects.filter(student_groups__teachers=request.user).distinct().count(),
        'teacher_active_exam_count': sum(1 for exam in exams if exam.info_status == 'Active'),
    })



@login_required
def superadmin_dashboard(request):

    if not request.user.is_superadmin():
        return redirect('dashboard')

    institutions = Institution.objects.all()

    context = {
        'institutions': institutions,
        'institution_count': institutions.count(),
        'admin_count': User.objects.filter(role='admin').count(),
        'teacher_count': User.objects.filter(role='teacher').count(),
        'student_count': User.objects.filter(role='student').count(),
    }

    return render(request, 'superadmin_dashboard.html', context)

@login_required
@login_required
def exam_group_students_view(request):
    if not request.user.is_teacher():
        return JsonResponse({'error': 'Only teachers can view group students.'}, status=403)
    raw_ids = request.GET.getlist('group_id')
    try:
        group_ids = {int(value) for value in raw_ids}
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Invalid group selection.'}, status=400)
    groups = list(
        Group.objects.filter(
            id__in=group_ids,
            institution=request.user.institution,
        ).prefetch_related('students').order_by('name')
    )
    if len(groups) != len(group_ids):
        return JsonResponse({'error': 'One or more groups are not available.'}, status=404)
    return JsonResponse({'groups': [
        {
            'id': group.id,
            'name': group.name,
            'students': [
                {
                    'id': student.id,
                    'name': student.get_full_name().strip() or student.username,
                    'username': student.username,
                }
                for student in group.students.filter(role='student').order_by('last_name', 'first_name', 'username')
            ],
        }
        for group in groups
    ]})


@login_required
def download_code_task_template_view(request):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    headers = [
        '№', 'Dil', 'Bal', 'Növ', 'Başlıq (az)', 'Başlıq (en)', 'Başlıq (ru)',
        'Təsvir (az)', 'Təsvir (en) (ixtiyari)', 'Təsvir (ru) (ixtiyari)',
        'Başlanğıc kod (ixtiyari)', 'Düzgün kod', 'Nümunə giriş',
        'Nümunə çıxış (ixtiyari)', 'Gizli test 1 giriş', 'Gizli test 1 çıxış (ixtiyari)',
        'Gizli test 2 giriş', 'Gizli test 2 çıxış (ixtiyari)',
        'Gizli test 3 giriş', 'Gizli test 3 çıxış (ixtiyari)',
        'Giriş generatoru (ixtiyari)', 'Time complexity (ixtiyari)',
    ]
    sample = [
        1, 'python', 3, 'stdin', 'Cüt ədədlərin sayı', 'Count even numbers', 'Количество чётных чисел',
        'Siyahıdakı cüt ədədlərin sayını çap edin.',
        'Print how many numbers in the list are even.',
        'Выведите количество чётных чисел в списке.', '',
        'n = int(input())\nvalues = list(map(int, input().split()))\nprint(sum(value % 2 == 0 for value in values))',
        '5\n1 2 3 4 5', '2', '4\n2 7 8 9', '2', '1\n6', '1', '', '', '', 'O(n)',
    ]
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Tapşırıqlar'
    sheet.append(headers)
    sheet.append(sample)
    header_fill = PatternFill('solid', fgColor='302044')
    header_font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
    sample_fill = PatternFill('solid', fgColor='F2EDFA')
    thin_purple = Side(style='thin', color='D8C9EE')
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = Border(bottom=Side(style='medium', color='8B5CF6'))
    for cell in sheet[2]:
        cell.fill = sample_fill
        cell.alignment = Alignment(vertical='top', wrap_text=True)
        cell.border = Border(bottom=thin_purple)
    sheet.row_dimensions[1].height = 48
    sheet.row_dimensions[2].height = 92
    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = sheet.dimensions
    widths = [7, 12, 10, 12, 25, 25, 25, 42, 42, 42, 30, 48, 24, 20, 24, 24, 24, 24, 24, 24, 30, 24]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    output = BytesIO()
    workbook.save(output)
    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="mxexam_tapsiriq_sablonu.xlsx"'
    return response


def create_exam_view(request):
    if not request.user.is_teacher():
        return redirect('student_dashboard')

    if request.method == 'POST':
        form = ExamForm(request.POST, teacher=request.user)
        pdf_form = PDFUploadForm(request.POST, request.FILES)
        form_ok = form.is_valid()
        pdf_ok = pdf_form.is_valid()
        selected_student_ids = []
        if form_ok:
            selected_groups = form.cleaned_data['groups']
            if selected_groups.exists():
                eligible_ids = set(User.objects.filter(
                    role='student', student_groups__in=selected_groups
                ).values_list('id', flat=True).distinct())
                try:
                    posted_ids = {int(value) for value in request.POST.getlist('allowed_student_ids')}
                except (TypeError, ValueError):
                    posted_ids = set()
                if not posted_ids or not posted_ids.issubset(eligible_ids):
                    form.add_error('groups', 'Select at least one valid student for the selected groups.')
                    form_ok = False
                else:
                    selected_student_ids = sorted(posted_ids)

        if form_ok and pdf_ok:
            exam_type = form.cleaned_data.get('exam_type')
            question_type = exam_type if exam_type in ('written', 'code') else 'test'

            questions = []
            code_tasks = []
            errors = []
            task_distribution = {}
            full_text = ""
            allowed_languages = []
            maximum_score = None
            allow_copy_paste = True
            hide_task_titles = False
            enforce_time_complexity = request.POST.get('enforce_time_complexity') == '1'

            upload = pdf_form.cleaned_data['pdf_file']
            is_excel = upload.name.lower().endswith('.xlsx')

            try:
                if question_type == 'code' and not is_excel:
                    pdf_form.add_error('pdf_file', 'Upload an Excel (.xlsx) file for a coding exam.')
                    full_text = None
                elif question_type != 'code' and is_excel:
                    pdf_form.add_error('pdf_file', 'Upload a PDF file for this exam type.')
                    full_text = None
                elif question_type == 'code':
                    code_tasks, errors = parse_tasks_excel(upload)
                    full_text = "excel"
                else:
                    reader = PdfReader(upload)
                    full_text = "\n".join(
                        page.extract_text() or "" for page in reader.pages
                    )
                    if question_type == 'written':
                        questions, errors = parse_written_questions(full_text)
                    else:
                        questions, errors = parse_test_questions(full_text)
            except Exception:
                pdf_form.add_error('pdf_file', 'Could not read the file.')
                full_text = None


            if full_text is not None:
                # Kod imtahanı: testləri hazırla (çıxışı olmayanlar etalon kodla hesablanır)
                if question_type == 'code' and not errors:
                    for i, task in enumerate(code_tasks, start=1):
                        errors += build_tests(i, task)
                    if enforce_time_complexity:
                        missing_complexities = [
                            str(task.get('number', index))
                            for index, task in enumerate(code_tasks, start=1)
                            if not task.get('time_complexity')
                        ]
                        if missing_complexities:
                            errors.append(
                                'Time complexity enforcement is enabled, but every Excel task must define a valid complexity. Missing: '
                                + ', '.join(missing_complexities) + '.'
                            )

                if question_type == 'code' and not errors:
                    available_by_points = count_tasks_by_points(code_tasks)
                    requested_total = 0
                    for points_key in available_by_points:
                        raw_count = request.POST.get(f'task_count_{points_key}', '').strip()
                        try:
                            requested_count = int(raw_count)
                            if requested_count < 0:
                                raise ValueError
                        except (TypeError, ValueError):
                            errors.append(f'Enter a non-negative whole number for {points_key}-point tasks.')
                            continue
                        task_distribution[points_key] = requested_count
                        requested_total += requested_count

                    if requested_total <= 0:
                        errors.append('Choose at least one task for each student.')
                    allowed_languages = [
                        language
                        for language in request.POST.getlist('allowed_languages')
                        if language in LANGUAGES
                    ]

                    if not allowed_languages:
                        errors.append('Choose at least one coding language.')

                    try:
                        maximum_score = float(request.POST.get('maximum_score', ''))
                        if not math.isfinite(maximum_score) or maximum_score <= 0:
                            raise ValueError
                    except (TypeError, ValueError):
                        errors.append('Enter a maximum score greater than zero.')

                    allow_copy_paste = request.POST.get('allow_copy_paste') == '1'
                    hide_task_titles = request.POST.get('hide_task_titles') == '1'
                found = code_tasks if question_type == 'code' else questions

                if not full_text.strip() or (not found and not errors):
                    pdf_form.add_error(
                        'pdf_file', 'No questions in the expected format were found in the PDF.'
                    )
                elif errors:
                    for error in errors:
                        pdf_form.add_error('pdf_file', error)
                else:
                    with transaction.atomic():
                        exam = form.save(commit=False)
                        exam.created_by = request.user
                        exam.task_distribution = task_distribution
                        exam.allowed_languages = allowed_languages
                        exam.maximum_score = maximum_score
                        exam.allow_copy_paste = allow_copy_paste
                        exam.hide_task_titles = hide_task_titles
                        exam.enforce_time_complexity = enforce_time_complexity
                        exam.restrict_to_selected_students = form.cleaned_data['groups'].exists()
                        upload.seek(0)
                        exam.source_file = upload
                        exam.save()
                        form.save_m2m()
                        if exam.restrict_to_selected_students:
                            exam.allowed_students.set(selected_student_ids)

                        if question_type == 'code':
                            for task in code_tasks:
                                ct = CodeTask.objects.create(
                                    exam=exam,
                                    language=task.get('language', 'python'),
                                    title=task['title'],
                                    title_en=task.get('title_en', ''),
                                    title_ru=task.get('title_ru', ''),
                                    description=task['description'],
                                    description_en=task.get('description_en', ''),
                                    description_ru=task.get('description_ru', ''),
                                    reference_code=task['reference_code'],
                                    points=task['points'],
                                    time_complexity=task.get('time_complexity', ''),
                                    starter_code=task['starter_code'],
                                )
                                CodeTestCase.objects.bulk_create([
                                    CodeTestCase(
                                        task=ct, input_data=inp, expected_output=out,
                                        is_hidden=hidden,
                                    )
                                    for inp, out, hidden in task['tests']
                                ])
                        else:
                            Question.objects.bulk_create([
                                Question(
                                    exam=exam,
                                    created_by=request.user,
                                    question_type=question_type,
                                    **q,
                                )
                                for q in questions
                            ])
                    messages.success(request, "Exam created successfully.")
                    return redirect('teacher_dashboard')
    else:
        form = ExamForm(teacher=request.user)
        pdf_form = PDFUploadForm()

    return render(request, 'exam_create.html', {
        'exam_form': form,
        'pdf_form': pdf_form,
    })


@login_required
@require_POST
def analyze_exam_upload_view(request):
    if not request.user.is_teacher():
        return JsonResponse({'errors': ['Only teachers can analyze exam files.']}, status=403)

    upload = request.FILES.get('pdf_file')
    if not upload or not upload.name.lower().endswith('.xlsx'):
        return JsonResponse({'errors': ['Choose an .xlsx task file.']}, status=400)
    if upload.size > 10 * 1024 * 1024:
        return JsonResponse({'errors': ['The file must not exceed 10 MB.']}, status=400)

    tasks, errors = parse_tasks_excel(upload)
    if errors:
        return JsonResponse({'errors': errors}, status=400)

    complexity_summary = {}
    for task in tasks:
        complexity = task.get('time_complexity') or 'Unspecified'
        complexity_summary[complexity] = complexity_summary.get(complexity, 0) + 1

    return JsonResponse({
    'counts': count_tasks_by_points(tasks),
    'complexity_summary': complexity_summary,
    'languages': [
        {'value': language, 'label': language.title()}
        for language in LANGUAGES
    ],
})

@login_required
def student_create_view(request):
    if not request.user.is_admin():
        return redirect('dashboard')

    if request.method == 'POST':
        form = StudentForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.role = 'student'
            user.institution = request.user.institution
            user.save()
            messages.success(request, "Student created successfully.")
            return redirect('admin_dashboard')
    else:
        form = StudentForm()

    return render(request, 'student_create.html', {'form': form})

@login_required
def student_import_view(request):
    if not request.user.is_admin() or request.user.institution is None:
        return redirect('dashboard')

    institution = request.user.institution

    if request.method == 'POST':
        file = request.FILES.get('excel_file')

        if file is None:
            messages.error(request, "No file was selected.")
        elif not file.name.lower().endswith('.xlsx'):
            messages.error(request, "Only .xlsx files are accepted.")
        elif file.size > 2 * 1024 * 1024:
            messages.error(request, "The file must not exceed 2 MB.")
        else:
            group_names = set(
                Group.objects.filter(institution=institution).values_list('name', flat=True)
            )
            existing = {
                u: (r, i)
                for u, r, i in User.objects.values_list('username', 'role', 'institution_id')
            }
            rows, fatal = parse_students_excel(file, group_names, existing, institution.id)

            if fatal:
                messages.error(request, fatal)
            else:
                valid = [r for r in rows if not r['errors']]
                request.session['import_rows'] = valid
                return render(request, 'student_import.html', {
                    'rows': rows,
                    'ok_count': len(valid),
                    'error_count': len(rows) - len(valid),
                    'preview': True,
                })

    return render(request, 'student_import.html', {'preview': False})


@login_required
def student_import_confirm_view(request):
    if not request.user.is_admin() or request.user.institution is None:
        return redirect('dashboard')
    if request.method != 'POST':
        return redirect('student_import')

    institution = request.user.institution
    rows = request.session.pop('import_rows', None)
    if not rows:
        messages.error(request, "The upload session expired. Upload the file again.")
        return redirect('student_import')

    created = added = skipped = 0
    with transaction.atomic():
        for row in rows:
            group = Group.objects.filter(
                name=row['group'], institution=institution
            ).first()
            if group is None:
                skipped += 1
                continue

            user = User.objects.filter(username=row['username']).first()
            if user is None:
                user = User.objects.create_user(
                    username=row['username'],
                    password=row['password'],
                    first_name=row['first_name'],
                    last_name=row['last_name'],
                    role='student',
                    institution=institution,
                )
                created += 1
            elif user.role == 'student' and user.institution_id == institution.id:
                added += 1
            else:
                skipped += 1
                continue

            group.students.add(user)

    messages.success(
        request,
        f"New students: {created}; existing students added to groups: {added}; skipped: {skipped}.",
    )
    return redirect('admin_dashboard')

@login_required
def grade_written_view(request, exam_id, student_id):
    if not request.user.is_teacher():
        return redirect('dashboard')

    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    student = get_object_or_404(User, id=student_id)
    result = get_object_or_404(ExamResult, exam=exam, student=student)

    answers = (
        Answer.objects
        .filter(student=student, question__exam=exam, question__question_type='written')
        .select_related('question')
        .order_by('question_id')
    )

    if request.method == 'POST':
        for a in answers:
            raw = request.POST.get(f'points_{a.id}', '').strip().replace(',', '.')
            if raw == '':
                continue
            try:
                value = float(raw)
            except ValueError:
                continue
            a.awarded_points = max(0.0, min(value, a.question.points))
            a.save()

        # Yekun nəticəni yenidən hesabla
        all_answers = Answer.objects.filter(
            student=student, question__exam=exam
        ).select_related('question')
        result.score = sum(x.awarded_points or 0 for x in all_answers)
        result.total = sum(x.question.points for x in all_answers)
        result.save()

        messages.success(request, "Scores saved.")
        return redirect('exam_results', exam_id=exam.id)

    return render(request, 'grade_written.html', {
        'exam': exam,
        'student': student,
        'result': result,
        'answers': answers,
    })

@login_required
def teacher_groups(request):
    if not request.user.is_teacher():
        return redirect('student_dashboard')

    institution = request.user.institution
    if institution is None:
        groups = Group.objects.none()
    else:
        groups = (
            Group.objects.filter(institution=institution, teachers=request.user)
            .prefetch_related('teachers')
            .prefetch_related('students')
            .order_by('name')
        )

    return render(request, 'teacher_groups.html', {'groups': groups})


@login_required
def teacher_group_detail(request, group_id):
    if not request.user.is_teacher() or request.user.institution is None:
        return redirect('dashboard')

    group = get_object_or_404(
        Group.objects.prefetch_related('students'),
        id=group_id,
        institution=request.user.institution,
        teachers=request.user,
    )

    if request.method == 'POST':
        student = group.students.filter(
            id=request.POST.get('student_id'), role='student'
        ).first()
        password = request.POST.get('new_password', '')
        confirmation = request.POST.get('confirm_password', '')

        if student is None:
            messages.error(request, 'That student is not in your group.')
        elif len(password) < 6:
            messages.error(request, 'The new password must be at least 6 characters.')
        elif password != confirmation:
            messages.error(request, 'The passwords do not match.')
        else:
            student.set_password(password)
            student.save(update_fields=['password'])
            messages.success(
                request,
                f'Password updated for {student.get_full_name() or student.username}.',
            )
        return redirect('teacher_group_detail', group_id=group.id)

    students = group.students.filter(role='student').order_by(
        'last_name', 'first_name', 'username'
    )
    return render(request, 'teacher_group_detail.html', {
        'group': group,
        'students': students,
    })


@login_required
def student_dashboard(request):
    if request.user.is_teacher():
        return redirect('teacher_dashboard')

    now = timezone.now()
    results = {
        r.exam_id: r
        for r in ExamResult.objects.filter(student=request.user)
    }
    all_exams = list(student_accessible_exams(request.user))
    for exam in all_exams:
        exam.result = results.get(exam.id)
        exam.start_is_pending = bool(exam.start_time and now < exam.start_time)
        exam.student_status = (
            'completed' if exam.result
            else 'missed' if exam.has_ended()
            else 'active' if exam.start_time and exam.start_time <= now
            else 'upcoming'
        )
        scheduled_end = exam.scheduled_end_time()
        exam.display_duration_minutes = (
            max(0, int((scheduled_end - exam.start_time).total_seconds() // 60))
            if exam.start_time and scheduled_end
            else exam.duration_minutes
        )
    status_order = {'active': 0, 'upcoming': 1, 'completed': 2, 'missed': 3}
    all_exams.sort(key=lambda exam: (
        status_order[exam.student_status],
        exam.start_time is None,
        exam.start_time or now,
    ))

    student_results = list(ExamResult.objects.filter(student=request.user).select_related('exam').order_by('-submitted_at'))
    for result in student_results:
        result.score_percent = min(100, max(0, round(result.score / result.total * 100))) if result.total > 0 else 0
    scored_results = [result.score / result.total * 100 for result in student_results if result.total > 0]
    average_score_display = f"{round(sum(scored_results) / len(scored_results))}%" if scored_results else '—%'
    best_score_display = f"{round(max(scored_results))}%" if scored_results else '—%'
    completed_exam_count = len(student_results)
    assigned_exam_count = max(len(all_exams), completed_exam_count)
    completion_rate = round(completed_exam_count / assigned_exam_count * 100) if assigned_exam_count else 0
    result_trend = list(reversed(student_results[:5]))
    trend_max_index = max(len(result_trend) - 1, 1)
    for index, result in enumerate(result_trend):
        result.chart_x = round(18 + index * 364 / trend_max_index)
        result.chart_y = round(90 - result.score_percent * 0.68)
    result_trend_points = ' '.join(f'{result.chart_x},{result.chart_y}' for result in result_trend)
    student_groups = list(request.user.student_groups.select_related('institution').order_by('name'))
    student_group_display = ', '.join(group.name for group in student_groups) or ''
    student_institution_display = ', '.join(dict.fromkeys(
        group.institution.name for group in student_groups if group.institution_id
    ))
    performance_types = []
    for exam_type, label in Exam.EXAM_TYPES:
        type_scores = [result.score / result.total * 100 for result in student_results if result.total > 0 and result.exam.exam_type == exam_type]
        if type_scores:
            performance_types.append({'label': label, 'average': round(sum(type_scores) / len(type_scores))})
    active_panel = {
        'student_exams': 'exams',
        'student_results': 'results',
        'student_profile': 'profile',
    }.get(request.resolver_match.url_name, 'dashboard')
    exam_mode = request.GET.get('type', 'all')
    exams = [exam for exam in all_exams if exam.exam_type == 'code'] if exam_mode == 'code' else all_exams
    upcoming_exams = [exam for exam in all_exams if exam.student_status == 'upcoming']
    exam_counts = {
        status: sum(1 for exam in exams if exam.student_status == status)
        for status in ('active', 'upcoming', 'completed', 'missed')
    }
    exam_status = request.GET.get('status', 'upcoming')
    if exam_status not in exam_counts:
        exam_status = 'upcoming'

    return render(request, 'student_dashboard.html', {
        'exams': upcoming_exams if active_panel == 'dashboard' else exams,
        'student_results': student_results,
        'active_panel': active_panel,
        'exam_mode': exam_mode,
        'exam_status': exam_status,
        'exam_counts': exam_counts,
        'average_score_display': average_score_display,
        'best_score_display': best_score_display,
        'completed_exam_count': completed_exam_count,
        'assigned_exam_count': assigned_exam_count,
        'completion_rate': completion_rate,
        'result_trend': result_trend,
        'result_trend_points': result_trend_points,
        'performance_types': performance_types,
        'student_group_display': student_group_display,
        'student_institution_display': student_institution_display,
    })


@login_required
def delete_exam_view(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    if request.method == 'POST':
        source_file = exam.source_file
        pending_source_file = exam.pending_source_file
        exam.delete()
        if source_file:
            source_file.delete(save=False)
        if pending_source_file:
            pending_source_file.delete(save=False)
    return redirect('teacher_dashboard')


@login_required
def download_exam_source_view(request, exam_id):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    source_file = exam.pending_source_file or exam.source_file
    if not source_file:
        raise Http404('No source file is stored for this exam.')
    filename = source_file.name.rsplit('/', 1)[-1]
    return FileResponse(source_file.open('rb'), as_attachment=True, filename=filename)


@login_required
@require_POST
def replace_exam_source_view(request, exam_id):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    form = PDFUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, 'Choose a valid PDF or Excel file (maximum 10 MB).')
        return redirect('teacher_dashboard')

    upload = form.cleaned_data['pdf_file']
    is_code_exam = exam.exam_type == 'code'
    if is_code_exam != upload.name.lower().endswith('.xlsx'):
        expected = 'Excel (.xlsx)' if is_code_exam else 'PDF'
        messages.error(request, f'This exam requires a {expected} file.')
        return redirect('teacher_dashboard')

    questions, code_tasks, errors = parse_exam_source_file(exam, upload)
    if errors:
        messages.error(request, 'File was not replaced: ' + ' '.join(errors))
        return redirect('teacher_dashboard')

    if exam_has_active_sessions(exam):
        old_pending_name = exam.pending_source_file.name if exam.pending_source_file else None
        upload.seek(0)
        exam.pending_source_file = upload
        exam.save(update_fields=['pending_source_file'])
        new_pending_name = exam.pending_source_file.name
        if old_pending_name and old_pending_name != new_pending_name:
            exam.pending_source_file.storage.delete(old_pending_name)
        messages.success(
            request,
            'The replacement file is queued. Current sessions keep their assigned problems; returning students receive the new problems when they start again.',
        )
    else:
        apply_exam_source_file(exam, request.user, upload, questions, code_tasks)
        messages.success(request, 'The source file and exam problems were replaced successfully.')
    return redirect(f'{reverse("teacher_dashboard")}?source_updated={exam.pk}')


@login_required
@require_POST
def edit_exam_settings_view(request, exam_id):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    has_started = exam.sessions.exists()
    has_results = exam.results.exists()
    if has_started or has_results:
        if has_started and request.POST.get('edit_mode') == 'end_time_only':
            raw_end = request.POST.get('end_time', '').strip()
            end_time = parse_datetime(raw_end) if raw_end else None
            if end_time is None:
                messages.error(request, 'Enter a valid end time.')
                return redirect(f"{reverse('teacher_dashboard')}?source_updated={exam.pk}")
            if timezone.is_naive(end_time):
                end_time = timezone.make_aware(end_time, timezone.get_current_timezone())
            if exam.start_time and end_time <= exam.start_time:
                messages.error(request, 'The end time must be later than the start time.')
                return redirect(f"{reverse('teacher_dashboard')}?source_updated={exam.pk}")
            exam.end_time = end_time
            exam.save(update_fields=['end_time'])
            messages.success(request, 'Exam end time updated.')
            return redirect(f"{reverse('teacher_dashboard')}?source_updated={exam.pk}")
        messages.error(request, 'Exam settings can only be edited before a student starts; after that, only end time can be changed.')
        return redirect('teacher_dashboard')

    errors = []
    title = request.POST.get('title', '').strip()
    if not title or len(title) > 200:
        errors.append('Enter an exam name of up to 200 characters.')

    def parse_local_time(field_name, label):
        raw_value = request.POST.get(field_name, '').strip()
        if not raw_value:
            return None
        value = parse_datetime(raw_value)
        if value is None:
            errors.append(f'Enter a valid {label}.')
            return None
        if timezone.is_naive(value):
            value = timezone.make_aware(value, timezone.get_current_timezone())
        return value

    start_time = parse_local_time('start_time', 'start time')
    end_time = parse_local_time('end_time', 'end time')
    if start_time and end_time and end_time <= start_time:
        errors.append('The end time must be later than the start time.')

    try:
        max_warnings = int(request.POST.get('max_warnings', ''))
        if max_warnings < 0:
            raise ValueError
    except (TypeError, ValueError):
        max_warnings = exam.max_warnings
        errors.append('Warning limit must be a non-negative whole number.')

    if exam.exam_type == 'code':
        try:
            max_problem_resets = int(request.POST.get('max_problem_resets', exam.max_problem_resets))
            if max_problem_resets < 0:
                raise ValueError
        except (TypeError, ValueError):
            max_problem_resets = exam.max_problem_resets
            errors.append('Problem-list reset limit must be a non-negative whole number.')
    else:
        max_problem_resets = exam.max_problem_resets

    if exam.exam_type == 'code':
        try:
            maximum_score = float(request.POST.get('maximum_score', ''))
            if not math.isfinite(maximum_score) or maximum_score <= 0:
                raise ValueError
        except (TypeError, ValueError):
            maximum_score = exam.maximum_score
            errors.append('Maximum score must be greater than zero.')

        allowed_languages = [
            language for language in request.POST.getlist('allowed_languages')
            if language in LANGUAGES
        ]
        if not allowed_languages:
            errors.append('Select at least one coding language.')

        task_distribution = {}
        available_by_points = count_tasks_by_points(list(exam.code_tasks.filter(is_archived=False)))
        for points_key in available_by_points:
            try:
                amount = int(request.POST.get(f'task_count_{points_key}', ''))
                if amount < 0:
                    raise ValueError
            except (TypeError, ValueError):
                errors.append(f'Enter a non-negative whole number for {points_key}-point problems.')
                continue
            task_distribution[points_key] = amount
        if task_distribution and not any(task_distribution.values()):
            errors.append('Choose at least one problem for each student.')
        questions_per_student = exam.questions_per_student
    else:
        maximum_score = exam.maximum_score
        allowed_languages = exam.allowed_languages
        task_distribution = exam.task_distribution
        try:
            questions_per_student = int(request.POST.get('questions_per_student', ''))
            if questions_per_student <= 0:
                raise ValueError
        except (TypeError, ValueError):
            questions_per_student = exam.questions_per_student
            errors.append('Problems per student must be a positive whole number.')

    if errors:
        messages.error(request, 'Settings were not saved: ' + ' '.join(errors))
        return redirect(f'{reverse("teacher_dashboard")}?source_updated={exam.pk}')

    with transaction.atomic():
        exam.title = title
        exam.start_time = start_time
        exam.end_time = end_time
        exam.max_warnings = max_warnings
        exam.max_problem_resets = max_problem_resets
        exam.questions_per_student = questions_per_student
        exam.maximum_score = maximum_score
        exam.allowed_languages = allowed_languages
        exam.task_distribution = task_distribution
        exam.allow_copy_paste = request.POST.get('allow_copy_paste') == '1'
        exam.hide_task_titles = request.POST.get('hide_task_titles') == '1'
        exam.save(update_fields=[
            'title', 'start_time', 'end_time', 'max_warnings', 'max_problem_resets', 'questions_per_student',
            'maximum_score', 'allowed_languages', 'task_distribution', 'allow_copy_paste',
            'hide_task_titles',
        ])

    messages.success(request, 'Exam settings updated successfully.')
    return redirect(f'{reverse("teacher_dashboard")}?source_updated={exam.pk}')


@login_required
@require_POST
def start_exam_now_view(request, exam_id):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    if exam.sessions.exists():
        messages.error(request, 'Start time cannot be shifted after a student starts.')
    else:
        now = timezone.now()
        if exam.start_time and exam.end_time and exam.end_time > exam.start_time:
            duration = exam.end_time - exam.start_time
        else:
            duration = timedelta(minutes=max(1, exam.duration_minutes))
        exam.start_time = now
        exam.end_time = now + duration
        exam.save(update_fields=['start_time', 'end_time'])
        messages.success(request, 'Exam was started now; its scheduled duration was preserved.')
    return redirect('teacher_dashboard')


@login_required
@require_POST
def end_exam_now_view(request, exam_id):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    now = timezone.now()
    if not exam.start_time or exam.start_time > now:
        exam.start_time = now
    exam.end_time = now
    exam.save(update_fields=['start_time', 'end_time'])
    messages.success(request, 'Exam was ended now.')
    return redirect('teacher_dashboard')


@login_required
def add_question_view(request, exam_id):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    get_object_or_404(Exam, id=exam_id, created_by=request.user)
    return redirect('teacher_dashboard')


@login_required
def upload_exam_pdf(request, exam_id):
    if not request.user.is_teacher():
        return redirect("student_dashboard")
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    form = PDFUploadForm()
    if request.method == "POST":
        form = PDFUploadForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                reader = PdfReader(form.cleaned_data["pdf_file"])
                full_text = "\n".join(
                    page.extract_text() or "" for page in reader.pages
                )
            except Exception:
                form.add_error("pdf_file", "Could not read the PDF file.")
            else:
                if not full_text.strip():
                    form.add_error(
                        "pdf_file",
                        "No text could be extracted from the PDF. Scanned PDFs are not supported.",
                    )
                else:
                    questions, errors = parse_test_questions(full_text)
                    can_confirm = bool(questions) and not errors

                    if can_confirm:
                        request.session[f"pdf_preview_{exam.id}"] = questions
                    return render(request, "pdf_preview.html", {
                        "exam": exam,
                        "questions": questions,
                        "errors": errors,
                        "can_confirm": can_confirm,
                    })
    return render(request, "pdf_upload.html", {
        "exam": exam,
        "exam_form": form,
    })


@login_required
def start_exam_view(request, exam_id):
    if request.user.role != 'student':
        return redirect('dashboard')

    exam = get_object_or_404(student_accessible_exams(request.user), id=exam_id)
    # Artıq təhvil verilibsə
    if ExamResult.objects.filter(student=request.user, exam=exam).exists():
        return redirect('student_dashboard')

    # İmtahan vaxtı yoxlanışı (POST üçün 30 saniyə güzəşt)
    if not exam.is_open(grace_seconds=30):
        return redirect('student_dashboard')

    session, created = ExamSession.objects.get_or_create(
        student=request.user, exam=exam
    )

    if request.method == 'GET' and not created and not exam.allow_reentry:
        return redirect('student_dashboard')

    if request.method == 'GET' and exam.pending_source_file:
        pending_file = exam.pending_source_file
        questions, code_tasks, errors = parse_exam_source_file(exam, pending_file)
        if not errors:
            # Imported questions belong to the exam's teacher, even when a
            # student is the one re-entering and activating the queued file.
            apply_exam_source_file(exam, exam.created_by, pending_file, questions, code_tasks)
            exam.refresh_from_db()

    if session.content_version != exam.content_version:
        if request.method == 'GET':
            session.questions.clear()
            session.assigned_code_tasks.clear()
            session.content_version = exam.content_version
            session.save(update_fields=['content_version'])

    session.last_seen_at = timezone.now()
    session.save(update_fields=["last_seen_at"])
    if request.method == 'POST' and student_is_warning_blocked(request.user, exam, session):
        messages.warning(request, 'You have reached the warning limit. Ask your teacher to reset warnings.')
        return redirect('student_dashboard')

    allowed_languages = exam.allowed_languages or list(LANGUAGES)
    if session.selected_language not in allowed_languages:
        session.selected_language = allowed_languages[0]
        session.save(update_fields=["selected_language"])

    if exam.exam_type != 'code' and (created or not session.questions.exists()):
        pool = list(exam.questions.filter(content_version=exam.content_version, is_archived=False))
        n = exam.questions_per_student
        chosen = random.sample(pool, n) if n and n < len(pool) else pool
        session.questions.set(chosen)

       
    if exam.exam_type == 'code':
        if created or not session.assigned_code_tasks.exists():
            pool = list(exam.code_tasks.filter(content_version=exam.content_version, is_archived=False))
            by_points = {}
            for task in pool:
                key = format(float(task.points), 'g')
                by_points.setdefault(key, []).append(task)

            chosen = []
            distribution = exam.task_distribution or {}
            for points_key, point_tasks in by_points.items():
                requested = distribution.get(points_key)
                if requested is None:
                    requested = len(point_tasks)
                try:
                    requested = max(0, int(requested))
                except (TypeError, ValueError):
                    requested = 0
                chosen.extend(random.sample(point_tasks, min(requested, len(point_tasks))))
            random.shuffle(chosen)
            session.assigned_code_tasks.set(chosen)
            session.seen_code_task_ids = sorted(set(session.seen_code_task_ids or []) | {task.id for task in chosen})
            session.save(update_fields=['seen_code_task_ids'])

        tasks = list(session.assigned_code_tasks.all().order_by('id'))
        for task in tasks:
            task.max_score = effective_task_max_score(exam, tasks, task)
        recent_task_ids = CodeSubmissionAttempt.objects.filter(
            student=request.user, task__in=tasks, submitted_at__gte=session.started_at,
            problem_round=session.problem_round,
        ).values_list('task_id', flat=True).distinct()
        subs = {
            s.task_id: s
            for s in CodeSubmission.objects.filter(
                student=request.user, task__in=tasks, task_id__in=recent_task_ids,
                problem_round=session.problem_round,
            )
        }

        if request.method == 'POST':
            score = 0.0
            total = 0.0
            try:
                active_task_ids = {
                    int(task_id) for task_id in request.POST.get('active_task_ids', '').split(',')
                    if task_id.strip()
                }
            except ValueError:
                active_task_ids = set()
            active_task_ids &= {task.id for task in tasks}
            for task in tasks:
                code = request.POST.get(f'code_{task.id}', '')
                language = request.POST.get(f'language_{task.id}', session.selected_language)
                if language not in allowed_languages:
                    language = session.selected_language
                task_max = effective_task_max_score(exam, tasks, task)
                has_new_code = bool(code.strip()) and code.strip() != task.starter_code.strip()
                submitted_this_visit = task.id in active_task_ids
                best_submission = subs.get(task.id)
                best_score = float(best_submission.score) if best_submission else 0.0
                if has_new_code and submitted_this_visit:
                    passed, count, _complexity_error, _case_results = check_task(
                        task, code, language=language,
                        enforce_complexity=exam.enforce_time_complexity,
                    )
                    earned = task_max * passed / count if count else 0.0
                    CodeSubmissionAttempt.objects.create(
                        student=request.user, task=task, code=code,
                        language=language, passed=passed, total=count, score=earned,
                        problem_round=session.problem_round,
                    )
                    if not best_submission or earned >= best_score:
                        best_submission, _ = CodeSubmission.objects.update_or_create(
                            student=request.user, task=task,
                            defaults={
                                'code': code, 'language': language,
                                'passed': passed, 'total': count, 'score': earned,
                                'problem_round': session.problem_round,
                            },
                        )
                        subs[task.id] = best_submission
                        best_score = earned
                else:
                    # Keep a prior best submission even if the current editor
                    # is empty, unchanged, or worse than an earlier attempt.
                    pass
                score += best_score
                total += task_max
            ExamResult.objects.update_or_create(
                student=request.user, exam=exam,
                defaults={'score': score, 'total': total},
            )
            return redirect('student_dashboard')

        for task in tasks:
            task.sub = subs.get(task.id)
            task.best_score = float(task.sub.score) if task.sub else None
            task.initial_language = task.sub.language if task.sub else session.selected_language
            if task.sub and task.sub.language == session.selected_language:
                task.initial_code = task.sub.code
            elif task.language == session.selected_language:
                task.initial_code = task.starter_code
            else:
                task.initial_code = ''
            if exam.hide_task_titles:
                task.t_az = f"Tapşırıq (bal {task.max_score:g})"
                task.t_en = f"Problem (score {task.max_score:g})"
                task.t_ru = f"Задача (балл {task.max_score:g})"
            else:
                task.t_az = task.title
                task.t_en = task.title_en or task.title
                task.t_ru = task.title_ru or task.title_en or task.title
            task.d_az = task.description or task.description_en
            task.d_en = task.description_en or task.description
            task.d_ru = task.description_ru or task.description_en or task.description

        return render(request, 'take_code_exam.html', {
            'exam': exam,
            'tasks': tasks,
            'remaining_seconds': exam.remaining_seconds(),
            'allowed_languages': allowed_languages,
            'selected_language': session.selected_language,
            'warning_count': current_warning_count(request.user, exam, session),
            'warning_limit': warning_limit(exam),
            'warning_blocked': student_is_warning_blocked(request.user, exam, session),
            'problem_reset_count': session.problem_reset_count,
            'problem_reset_limit': problem_reset_limit(exam),
            'problem_reset_success': request.GET.get('problem_reset') == '1',
        })

    questions = session.questions.all()

    if request.method == 'POST':
        score = 0.0
        total = 0.0

        for question in questions:
            total += question.points
            value = request.POST.get(f'question_{question.id}', '').strip()

            if question.question_type == 'written':
                # Yazılı: mətn saxlanır, bal müəllim yoxlayanda verilir
                Answer.objects.update_or_create(
                    student=request.user, question=question,
                    defaults={'text_answer': value, 'selected_option': '', 'awarded_points': None},
                )
            else:
                # Test: avtomatik yoxlanır
                earned = question.calculate_score(value) or 0.0
                score += earned
                Answer.objects.update_or_create(
                    student=request.user, question=question,
                    defaults={'selected_option': value.upper()[:1], 'text_answer': '', 'awarded_points': earned},
                )

        ExamResult.objects.update_or_create(
            student=request.user, exam=exam,
            defaults={'score': score, 'total': total},
        )
        return redirect('student_dashboard')

    return render(request, 'take_exam.html', {
        'exam': exam,
        'questions': questions,
        'remaining_seconds': exam.remaining_seconds(),
        'warning_count': current_warning_count(request.user, exam, session),
        'warning_limit': warning_limit(exam),
        'warning_blocked': student_is_warning_blocked(request.user, exam, session),
    })
@login_required
@require_POST
def save_exam_answer_view(request, exam_id):
    if request.user.role != 'student':
        return JsonResponse({'error': 'Not allowed.'}, status=403)

    exam = get_object_or_404(student_accessible_exams(request.user), id=exam_id)
    if exam.exam_type == 'code' or ExamResult.objects.filter(student=request.user, exam=exam).exists():
        return JsonResponse({'error': 'This exam is closed.'}, status=403)
    if not exam.is_open(grace_seconds=30):
        return JsonResponse({'error': 'This exam is closed.'}, status=403)

    session = get_object_or_404(ExamSession, student=request.user, exam=exam)
    if student_is_warning_blocked(request.user, exam, session):
        return JsonResponse({'error': 'You are blocked until your teacher resets your warnings.'}, status=423)

    try:
        data = json.loads(request.body)
        question_id = int(data.get('question_id'))
    except (ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({'error': 'Invalid answer.'}, status=400)
    question = session.questions.filter(exam=exam, pk=question_id).first()
    if question is None:
        return JsonResponse({'error': 'Question is not assigned to this exam session.'}, status=404)

    if question.question_type == 'written':
        answer_text = data.get('answer', '')
        if not isinstance(answer_text, str) or len(answer_text) > 50000:
            return JsonResponse({'error': 'Answer is too long.'}, status=400)
        Answer.objects.update_or_create(
            student=request.user, question=question,
            defaults={'text_answer': answer_text, 'selected_option': '', 'awarded_points': None},
        )
        earned = 0.0
    else:
        selected_option = str(data.get('answer', '')).strip().upper()
        allowed_options = {
            option for option, value in (
                ('A', question.option_a), ('B', question.option_b),
                ('C', question.option_c), ('D', question.option_d),
            ) if value
        }
        if selected_option and selected_option not in allowed_options:
            return JsonResponse({'error': 'Invalid answer option.'}, status=400)
        earned = question.calculate_score(selected_option) or 0.0
        Answer.objects.update_or_create(
            student=request.user, question=question,
            defaults={'selected_option': selected_option, 'text_answer': '', 'awarded_points': earned},
        )
    return JsonResponse({'saved': True, 'score': earned, 'total': question.points})


def _exam_result_score_snapshot(exam, roster, results_by_id, sessions_by_id,
                                assigned_question_ids, assigned_task_ids):
    scores = defaultdict(float)
    totals = {}
    submission_counts = defaultdict(int)

    if exam.exam_type == 'code':
        task_ids = set().union(*assigned_task_ids.values()) if assigned_task_ids else set()
        tasks_by_id = {task.id: task for task in CodeTask.objects.filter(id__in=task_ids)}
        for student_id, session in sessions_by_id.items():
            selected = [tasks_by_id[task_id] for task_id in assigned_task_ids.get(student_id, set()) if task_id in tasks_by_id]
            totals[student_id] = sum(effective_task_max_score(exam, selected, task) for task in selected)

        latest_seen = set()
        attempts = CodeSubmissionAttempt.objects.filter(
            student_id__in=[student.id for student in roster], task__exam=exam,
        ).order_by('student_id', 'task_id', '-score', '-submitted_at', '-id')
        best_submission_scores = {
            (submission.student_id, submission.task_id, submission.problem_round): submission.score
            for submission in CodeSubmission.objects.filter(
                student_id__in=[student.id for student in roster], task__exam=exam,
            )
        }
        for attempt in attempts:
            session = sessions_by_id.get(attempt.student_id)
            if not session or attempt.submitted_at < session.started_at:
                continue
            submission_counts[attempt.student_id] += 1
            if attempt.problem_round != session.problem_round:
                continue
            if attempt.task_id not in assigned_task_ids.get(attempt.student_id, set()):
                continue
            key = (attempt.student_id, attempt.task_id, session.problem_round)
            if key not in latest_seen:
                latest_seen.add(key)
                scores[attempt.student_id] += max(
                    float(best_submission_scores.get(key, attempt.score)),
                    float(attempt.score),
                )
    else:
        question_ids = set().union(*assigned_question_ids.values()) if assigned_question_ids else set()
        questions_by_id = {question.id: question for question in Question.objects.filter(id__in=question_ids)}
        for student_id in sessions_by_id:
            totals[student_id] = sum(
                questions_by_id[question_id].points
                for question_id in assigned_question_ids.get(student_id, set())
                if question_id in questions_by_id
            )
        answers = Answer.objects.filter(
            student_id__in=[student.id for student in roster], question_id__in=question_ids
        ).select_related('question')
        for answer in answers:
            session = sessions_by_id.get(answer.student_id)
            if not session or answer.question_id not in assigned_question_ids.get(answer.student_id, set()):
                continue
            if answer.selected_option or answer.text_answer.strip():
                submission_counts[answer.student_id] += 1
            if answer.awarded_points is not None:
                scores[answer.student_id] += answer.awarded_points

    snapshot = {}
    visible_scores = []
    for student in roster:
        result = results_by_id.get(student.id)
        has_session = student.id in sessions_by_id
        if result:
            score, total = result.score, result.total
        elif has_session:
            score, total = scores[student.id], totals.get(student.id, 0.0)
        else:
            score, total = None, None
        snapshot[student.id] = {
            'score': score,
            'total': total,
            'score_ready': has_session,
            'submitted_at': result.submitted_at.isoformat() if result else '',
            'submissions': submission_counts[student.id],
            'problem_reset_count': sessions_by_id[student.id].problem_reset_count if has_session else 0,
        }
        if has_session:
            visible_scores.append(score)

    stats = {
        'total_students': len(roster),
        'participants': len(sessions_by_id),
        'average_score': f'{sum(visible_scores) / len(visible_scores):.2f}' if visible_scores else '—',
        'maximum_score': f'{max(visible_scores):.2f}' if visible_scores else '—',
        'minimum_score': f'{min(visible_scores):.2f}' if visible_scores else '—',
    }
    return snapshot, stats


@login_required
def exam_results_view(request, exam_id):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    students = User.objects.filter(
        role='student', student_groups__exams=exam
    ).distinct().order_by('last_name', 'first_name', 'username')
    if exam.restrict_to_selected_students:
        students = students.filter(allowed_exams=exam)
    roster = list(students)
    student_ids = [student.id for student in roster]
    results_by_id = {
        result.student_id: result
        for result in exam.results.filter(student_id__in=student_ids).select_related('student')
    }
    sessions_by_id = {
        session.student_id: session
        for session in exam.sessions.filter(student_id__in=student_ids).select_related('student')
    }
    assigned_question_ids = {
        session.student_id: set(session.questions.values_list('id', flat=True))
        for session in sessions_by_id.values()
    }
    assigned_task_ids = {
        session.student_id: set(session.assigned_code_tasks.values_list('id', flat=True))
        for session in sessions_by_id.values()
    }
    score_snapshot, stats = _exam_result_score_snapshot(
        exam, roster, results_by_id, sessions_by_id,
        assigned_question_ids, assigned_task_ids,
    )
    if request.GET.get('live') == '1':
        live_warnings = defaultdict(int)
        for violation in Violation.objects.filter(
            exam=exam, student_id__in=student_ids
        ).only('student_id', 'created_at'):
            session = sessions_by_id.get(violation.student_id)
            if not session or (session.warning_reset_at and violation.created_at <= session.warning_reset_at):
                continue
            live_warnings[violation.student_id] += 1
        response = JsonResponse({
            'now': timezone.now().isoformat(),
            'stats': stats,
            'students': [{
                'id': student.id,
                **score_snapshot[student.id],
                'problem_reset_limit': problem_reset_limit(exam),
                'blocked': bool(
                    student.id in sessions_by_id
                    and live_warnings[student.id] >= warning_limit(exam)
                ),
                'warnings': live_warnings[student.id],
            } for student in roster],
        })
        response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        return response
    events_by_student = defaultdict(list)
    for event in ExamEvent.objects.filter(exam=exam, student_id__in=student_ids).order_by('-created_at'):
        session = sessions_by_id.get(event.student_id)
        if not session or event.created_at < session.started_at:
            continue
        if event.kind == 'run':
            description = f'Ran task {event.task_number} · {event.passed}/{event.total} public tests passed'
        else:
            description = f'Submitted task {event.task_number} · {event.score:g}/{event.max_score:g} points'
        events_by_student[event.student_id].append({'date': event.created_at, 'description': description})

    violation_labels = {
        'tab_hidden': 'Switched to another tab',
        'window_blur': 'Left the exam window',
        'paste': 'Pasted text',
    }
    violations_by_student = defaultdict(list)
    for violation in Violation.objects.filter(exam=exam, student_id__in=student_ids).order_by('-created_at'):
        violations_by_student[violation.student_id].append({
            'date': violation.created_at,
            'description': violation_labels.get(violation.kind, violation.kind),
        })

    attempts_by_student = defaultdict(list)
    for attempt in CodeSubmissionAttempt.objects.filter(
        task__exam=exam, student_id__in=student_ids
    ).select_related('task').order_by('-submitted_at'):
        session = sessions_by_id.get(attempt.student_id)
        if not session or attempt.submitted_at < session.started_at:
            continue
        attempts_by_student[attempt.student_id].append({
            'date': attempt.submitted_at,
            'title': attempt.task.get_title('az') or f'Task {attempt.task_id}',
            'summary': f'{attempt.language.title()} · {attempt.score:g} points · {attempt.passed}/{attempt.total} tests passed',
            'content': attempt.code,
            'content_label': 'View submitted code',
        })

    answers_by_student = defaultdict(list)
    current_question_ids = set().union(*assigned_question_ids.values()) if assigned_question_ids else set()
    for answer in Answer.objects.filter(
        question__exam=exam, question_id__in=current_question_ids, student_id__in=student_ids
    ).select_related('question').order_by('-id'):
        response = answer.text_answer if answer.question.question_type == 'written' else (
            f'Option {answer.selected_option}' if answer.selected_option else 'No answer'
        )
        if not response.strip() or answer.student_id not in results_by_id:
            continue
        awarded = 'Not graded' if answer.awarded_points is None else f'{answer.awarded_points:g}/{answer.question.points:g} points'
        answers_by_student[answer.student_id].append({
            'date': results_by_id[answer.student_id].submitted_at if answer.student_id in results_by_id else None,
            'title': answer.question.text[:160] or 'Question response',
            'summary': awarded,
            'content': response,
            'content_label': 'View answer',
        })

    now = timezone.now()
    for student in roster:
        student.exam_result = results_by_id.get(student.id)
        student.exam_session = sessions_by_id.get(student.id)
        snapshot = score_snapshot[student.id]
        student.score_ready = snapshot['score_ready']
        student.current_score = snapshot['score']
        student.current_total = snapshot['total']
        student.problem_reset_count = snapshot['problem_reset_count']
        student.is_online = bool(
            student.exam_session and student.exam_session.last_seen_at
            and student.exam_session.last_seen_at >= now - timedelta(seconds=45)
            and not student.exam_result
        )
        current_violations = violations_by_student[student.id]
        if student.exam_session and student.exam_session.warning_reset_at:
            current_violations = [
                item for item in current_violations
                if item['date'] > student.exam_session.warning_reset_at
            ]
        student.violation_count = len(current_violations)
        student.warning_blocked = bool(
            student.exam_session
            and student.violation_count >= warning_limit(exam)
        )
        student.submission_count = max(
            len(attempts_by_student[student.id]) + len(answers_by_student[student.id]),
            snapshot['submissions'],
        )
        activity = list(events_by_student[student.id]) + list(violations_by_student[student.id])
        if student.exam_session:
            activity.append({'date': student.exam_session.started_at, 'description': 'Started the exam'})
        if student.exam_result:
            activity.append({'date': student.exam_result.submitted_at, 'description': 'Submitted the exam'})
        student.activity_history = sorted(activity, key=lambda item: item['date'], reverse=True)
        student.submission_history = sorted(
            list(attempts_by_student[student.id]) + list(answers_by_student[student.id]),
            key=lambda item: item['date'].timestamp() if item['date'] else 0, reverse=True,
        )

    return render(request, 'exam_results.html', {'exam': exam, 'results': roster, 'stats': stats})


@login_required
def export_exam_results_view(request, exam_id):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    students = User.objects.filter(
        role='student', student_groups__exams=exam
    ).distinct().order_by('last_name', 'first_name', 'username')
    if exam.restrict_to_selected_students:
        students = students.filter(allowed_exams=exam)
    students = list(students)
    student_ids = [student.id for student in students]
    results = {
        result.student_id: result
        for result in ExamResult.objects.filter(exam=exam, student_id__in=student_ids)
    }
    sessions = {
        session.student_id: session
        for session in ExamSession.objects.filter(exam=exam, student_id__in=student_ids)
    }
    assigned_question_ids = {
        session.student_id: set(session.questions.values_list('id', flat=True))
        for session in sessions.values()
    }
    assigned_task_ids = {
        session.student_id: set(session.assigned_code_tasks.values_list('id', flat=True))
        for session in sessions.values()
    }
    score_snapshot, score_stats = _exam_result_score_snapshot(
        exam, students, results, sessions, assigned_question_ids, assigned_task_ids,
    )
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Results'
    sheet.append([f'{exam.title} — Exam results'])
    sheet.append(['Total students', len(students), 'Participated', score_stats['participants']])
    scores = [item['score'] for item in score_snapshot.values() if item['score_ready']]
    sheet.append([
        'Average score', round(sum(scores) / len(scores), 2) if scores else '—',
        'Maximum score', max(scores) if scores else '—',
        'Minimum score', min(scores) if scores else '—',
    ])
    sheet.append([])
    sheet.append(['#', 'Student', 'Username', 'Status', 'Started', 'Last login', 'Warnings', 'Submissions', 'Score', 'Maximum score', 'Submitted'])
    for index, student in enumerate(students, 1):
        result = results.get(student.id)
        session = sessions.get(student.id)
        student_question_ids = assigned_question_ids.get(student.id, set())
        warning_query = Violation.objects.filter(student=student, exam=exam)
        if session and session.warning_reset_at:
            warning_query = warning_query.filter(created_at__gt=session.warning_reset_at)
        snapshot = score_snapshot[student.id]
        sheet.append([
            index, student.get_full_name() or student.username, student.username,
            'Submitted' if result else ('In progress' if session else 'Not started'),
            timezone.localtime(session.started_at).strftime('%Y-%m-%d %H:%M') if session else '',
            timezone.localtime(student.last_login).strftime('%Y-%m-%d %H:%M') if student.last_login else '',
            warning_query.count(), snapshot['submissions'],
            snapshot['score'] if snapshot['score_ready'] else '', snapshot['total'] if snapshot['score_ready'] else '',
            timezone.localtime(result.submitted_at).strftime('%Y-%m-%d %H:%M') if result else '',
        ])

    history = workbook.create_sheet('Activity & Submissions')
    history.append(['Student', 'History type', 'Date', 'Description / submission', 'Details'])
    for student in students:
        student_name = student.get_full_name() or student.username
        for violation in Violation.objects.filter(student=student, exam=exam).order_by('created_at'):
            history.append([student_name, 'Activity', timezone.localtime(violation.created_at).strftime('%Y-%m-%d %H:%M:%S'), KIND_LABELS.get(violation.kind, violation.kind), ''])
        session = sessions.get(student.id)
        if session:
            history.append([student_name, 'Activity', timezone.localtime(session.started_at).strftime('%Y-%m-%d %H:%M:%S'), 'Started the exam', ''])
        result = results.get(student.id)
        if result:
            history.append([student_name, 'Activity', timezone.localtime(result.submitted_at).strftime('%Y-%m-%d %H:%M:%S'), 'Submitted the exam', f'{result.score:g}/{result.total:g} points'])
        event_query = ExamEvent.objects.filter(student=student, exam=exam)
        if session:
            event_query = event_query.filter(created_at__gte=session.started_at)
        else:
            event_query = event_query.none()
        for event in event_query.order_by('created_at'):
            description = f'Ran task {event.task_number}' if event.kind == 'run' else f'Submitted task {event.task_number}'
            details = f'{event.passed}/{event.total} tests passed'
            if event.kind != 'run':
                details += f' · {event.score:g}/{event.max_score:g} points'
            history.append([student_name, 'Activity', timezone.localtime(event.created_at).strftime('%Y-%m-%d %H:%M:%S'), description, details])
        for attempt in CodeSubmissionAttempt.objects.filter(
            student=student, task__exam=exam
        ).filter(submitted_at__gte=session.started_at if session else timezone.now()).select_related('task').order_by('submitted_at'):
            history.append([
                student_name, 'Submission', timezone.localtime(attempt.submitted_at).strftime('%Y-%m-%d %H:%M:%S'),
                attempt.task.get_title('az') or f'Task {attempt.task_id}',
                f'{attempt.language.title()} · {attempt.score:g} points · {attempt.passed}/{attempt.total} tests passed\n{attempt.code}',
            ])
        for answer in Answer.objects.filter(
            student=student, question__exam=exam, question_id__in=student_question_ids
        ).filter(Q(text_answer__gt='') | Q(selected_option__gt='')).select_related('question').order_by('id'):
            response = answer.text_answer or (f'Option {answer.selected_option}' if answer.selected_option else 'No answer')
            awarded = 'Not graded' if answer.awarded_points is None else f'{answer.awarded_points:g}/{answer.question.points:g} points'
            history.append([student_name, 'Submission', '', answer.question.text[:160] or 'Question response', f'{awarded}\n{response}'])

    header_fill = PatternFill('solid', fgColor='332A63')
    header_font = Font(color='FFFFFF', bold=True)
    for target_sheet in workbook.worksheets:
        target_sheet.freeze_panes = 'A6' if target_sheet is sheet else 'A2'
        target_sheet.auto_filter.ref = target_sheet.dimensions if target_sheet is history else f'A5:K{target_sheet.max_row}'
        for row in target_sheet.iter_rows():
            for cell in row:
                if cell.row == (5 if target_sheet is sheet else 1):
                    cell.fill = header_fill
                    cell.font = header_font
                cell.alignment = Alignment(vertical='top', wrap_text=True)
        for column_cells in target_sheet.columns:
            column_letter = get_column_letter(column_cells[0].column)
            width = min(max(max(len(str(cell.value or '').split('\n')[0]) for cell in column_cells) + 2, 12), 48)
            target_sheet.column_dimensions[column_letter].width = width
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return FileResponse(
        output, as_attachment=True, filename=f'exam-{exam.id}-results.xlsx',
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@login_required
def teacher_student_detail_view(request, exam_id, student_id):
    if not request.user.is_teacher():
        return redirect('dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    student = get_object_or_404(User, id=student_id, role='student', student_groups__exams=exam)
    session = ExamSession.objects.filter(student=student, exam=exam).first()
    attempts = CodeSubmissionAttempt.objects.filter(
        student=student, task__exam=exam,
        task_id__in=session.assigned_code_tasks.values_list('id', flat=True) if session else [],
    ).select_related('task')
    if session:
        attempts = attempts.filter(submitted_at__gte=session.started_at)
        events = ExamEvent.objects.filter(student=student, exam=exam, created_at__gte=session.started_at)
    else:
        attempts = attempts.none()
        events = ExamEvent.objects.none()
    violations = Violation.objects.filter(student=student, exam=exam)
    timeline = []
    for event in events:
        if event.kind == 'run':
            text = f"Ran task {event.task_number} ({event.passed}/{event.total} public tests passed)"
        else:
            text = f"Submitted task {event.task_number} ({event.score:g}/{event.max_score:g} points)"
        timeline.append({'created_at': event.created_at, 'text': text})
    violation_labels = {'tab_hidden': 'Switched to another tab', 'window_blur': 'Left the exam window', 'paste': 'Pasted text'}
    for violation in violations:
        timeline.append({'created_at': violation.created_at, 'text': violation_labels.get(violation.kind, violation.kind)})
    if session:
        timeline.append({'created_at': session.started_at, 'text': 'Started the exam'})
    result = ExamResult.objects.filter(student=student, exam=exam).first()
    if result:
        timeline.append({'created_at': result.submitted_at, 'text': 'Submitted the exam'})
    timeline.sort(key=lambda item: item['created_at'], reverse=True)
    return render(request, 'teacher_student_detail.html', {'exam': exam, 'student': student, 'session': session, 'attempts': attempts, 'timeline': timeline, 'result': result})


@login_required
@require_POST
def exam_presence_view(request, exam_id):
    if request.user.role != 'student':
        return JsonResponse({'error': 'Not allowed.'}, status=403)
    session = ExamSession.objects.filter(student=request.user, exam__in=student_accessible_exams(request.user), exam_id=exam_id).first()
    if not session or ExamResult.objects.filter(student=request.user, exam_id=exam_id).exists():
        return JsonResponse({'ok': False}, status=404)
    session.last_seen_at = timezone.now()
    session.save(update_fields=['last_seen_at'])
    return JsonResponse({
        'ok': True,
        'warning_count': current_warning_count(request.user, session.exam, session),
        'warning_limit': warning_limit(session.exam),
        'problem_reset_count': session.problem_reset_count,
        'problem_reset_limit': problem_reset_limit(session.exam),
        'blocked': student_is_warning_blocked(request.user, session.exam, session),
    })


@login_required
@require_POST
def exam_exit_view(request, exam_id):
    if request.user.role != 'student':
        return JsonResponse({'ok': False}, status=403)
    session = ExamSession.objects.filter(
        student=request.user,
        exam_id=exam_id,
        exam__in=student_accessible_exams(request.user),
    ).first()
    if session:
        session.last_seen_at = None
        session.save(update_fields=['last_seen_at'])
    return JsonResponse({'ok': True})

@login_required
@require_POST
def run_code_view(request, exam_id):
    if request.user.role != 'student':
        return JsonResponse({'error': 'Not allowed.'}, status=403)
    exam = get_object_or_404(student_accessible_exams(request.user), id=exam_id, exam_type='code')
    if ExamResult.objects.filter(student=request.user, exam=exam).exists() or not exam.is_open(grace_seconds=30):
        return JsonResponse({'error': 'This exam is closed.'}, status=403)
    try:
        data = json.loads(request.body)
        task = CodeTask.objects.filter(id=int(data.get('task_id')), exam=exam).first()
    except (ValueError, TypeError):
        return JsonResponse({'error': 'Invalid request.'}, status=400)
    if task is None:
        return JsonResponse({'error': 'Task not found.'}, status=404)
    session = get_object_or_404(ExamSession, student=request.user, exam=exam)
    if student_is_warning_blocked(request.user, exam, session):
        return JsonResponse({'error': 'You are blocked until your teacher resets your warnings.', 'blocked': True}, status=423)
    language = data.get('language')
    allowed = exam.allowed_languages or list(LANGUAGES)

    if language not in allowed:
        return JsonResponse({'error': 'This language is not allowed.'}, status=400)

    if not session.assigned_code_tasks.filter(pk=task.pk).exists():
        return JsonResponse({'error': 'Task is not assigned to your exam.'}, status=404)

    session.selected_language = language
    session.save(update_fields=['selected_language'])
    code = data.get('code', '')
    if not isinstance(code, str) or len(code) > 20000:
        return JsonResponse({'error': 'Code is too long.'}, status=400)
    visible_tests = list(task.test_cases.filter(is_hidden=False).order_by('id'))
    results = []
    complexity_samples = []
    complexity_timed_out = False
    passed = 0
    for case_no, test in enumerate(visible_tests, 1):
        output, error, elapsed = run_code_timed(code, test.input_data, language)
        complexity_samples.append((test.input_data, elapsed))
        complexity_timed_out = complexity_timed_out or error == 'Time limit exceeded'
        ok = not error and output == test.expected_output.strip()
        passed += int(ok)
        if error:
            if language == 'java' and ('error:' in error or 'cannot find symbol' in error):
                verdict = 'Compilation error'
            elif language == 'python':
                error_types = re.findall(r'\b([A-Za-z_][A-Za-z0-9_]*Error):', error)
                verdict = error_types[-1] if error_types else ('Time limit exceeded' if 'Time limit exceeded' in error else 'Runtime error')
            else:
                verdict = 'Runtime error'
        else:
            verdict = 'Accepted' if ok else 'Wrong answer'
        public_input = test.input_data
        if public_input.startswith('#HARNESS\n'):
            public_input = public_input[len('#HARNESS\n'):].strip('\n')
        results.append({
            'case': case_no,
            'verdict': verdict,
            'ok': ok,
            'input': public_input,
            'expected_output': test.expected_output,
            'actual_output': output,
            'error': complexity_timeout_message(task.time_complexity) if (
                error == 'Time limit exceeded' and exam.enforce_time_complexity and task.time_complexity
            ) else error[:16000],
            'diagnostic_truncated': len(error) > 16000,
        })
    ExamEvent.objects.create(student=request.user, exam=exam, kind='run', task_number=task_number(exam, task), passed=passed, total=len(visible_tests))
    complexity_error = ''
    if exam.enforce_time_complexity and task.time_complexity:
        complexity_error = (
            complexity_timeout_message(task.time_complexity)
            if complexity_timed_out else assess_time_complexity(task, complexity_samples, language)
        )
    return JsonResponse({
        'results': results, 'passed': passed, 'total': len(visible_tests),
        'complexity_error': complexity_error,
    })

@login_required
@require_POST
def submit_task_view(request, exam_id):
    if request.user.role != 'student':
        return JsonResponse({'error': 'You are not allowed to do this.'}, status=403)

    exam = get_object_or_404(
        student_accessible_exams(request.user), id=exam_id, exam_type='code'
    )
    if ExamResult.objects.filter(student=request.user, exam=exam).exists() \
            or not exam.is_open(grace_seconds=30):
        return JsonResponse({'error': 'This exam is closed.'}, status=403)

    try:
        data = json.loads(request.body)
        task = CodeTask.objects.filter(id=int(data.get('task_id')), exam=exam).first()
    except (ValueError, TypeError):
        return JsonResponse({'error': 'Invalid request.'}, status=400)

    if task is None:
        return JsonResponse({'error': 'Task not found.'}, status=404)

    session = get_object_or_404(ExamSession, student=request.user, exam=exam)
    if student_is_warning_blocked(request.user, exam, session):
        return JsonResponse({'error': 'You are blocked until your teacher resets your warnings.', 'blocked': True}, status=423)
    if not session.assigned_code_tasks.filter(pk=task.pk).exists():
        return JsonResponse({'error': 'Task is not assigned to your exam.'}, status=404)
    language = data.get('language')
    allowed_languages = exam.allowed_languages or list(LANGUAGES)
    if language not in allowed_languages:
        return JsonResponse({'error': 'This language is not allowed.'}, status=400)
    session.selected_language = language
    session.save(update_fields=['selected_language'])

    code = data.get('code', '')
    if not isinstance(code, str) or len(code) > 20000:
        return JsonResponse({'error': 'Code is too long.'}, status=400)

    assigned_tasks = list(session.assigned_code_tasks.all())
    task_max = effective_task_max_score(exam, assigned_tasks, task)
    hidden_total = task.test_cases.filter(is_hidden=True).count()
    is_untouched_starter = not code.strip() or code.strip() == task.starter_code.strip()
    complexity_error = ''
    if is_untouched_starter:
        passed, count = 0, 0
        hidden_case_results = [
            {
                'case': case_no, 'passed': False, 'verdict': 'Not run',
                'reason': 'Add or change your code before submitting this task.',
            }
            for case_no in range(1, hidden_total + 1)
        ]
    else:
        passed, count, complexity_error, hidden_case_results = check_task(
            task, code, language=language,
            enforce_complexity=exam.enforce_time_complexity,
        )
    current_score = task_max * passed / count if count else 0.0
    attempt_total = count or hidden_total

    previous_best_attempt = CodeSubmissionAttempt.objects.filter(
        student=request.user, task=task, submitted_at__gte=session.started_at,
        problem_round=session.problem_round,
    ).order_by('-score', '-submitted_at', '-id').first()
    previous_best = None
    if previous_best_attempt:
        stored_submission = CodeSubmission.objects.filter(
            student=request.user, task=task, problem_round=session.problem_round,
        ).first()
        if stored_submission and stored_submission.score >= previous_best_attempt.score:
            previous_best = stored_submission
        else:
            previous_best, _ = CodeSubmission.objects.update_or_create(
                student=request.user, task=task,
                defaults={
                    'code': previous_best_attempt.code,
                    'language': previous_best_attempt.language,
                    'passed': previous_best_attempt.passed,
                    'total': previous_best_attempt.total,
                    'score': previous_best_attempt.score,
                    'problem_round': session.problem_round,
                },
            )

    CodeSubmissionAttempt.objects.create(
        student=request.user, task=task, code=code, language=language,
        passed=passed, total=attempt_total, score=current_score,
        problem_round=session.problem_round,
    )
    if previous_best and current_score < previous_best.score:
        best_submission = previous_best
    else:
        best_submission, _ = CodeSubmission.objects.update_or_create(
            student=request.user, task=task,
            defaults={
                'code': code, 'language': language, 'passed': passed,
                'total': attempt_total, 'score': current_score,
                'problem_round': session.problem_round,
            },
        )
    best_score = float(best_submission.score)

    session_attempted_task_ids = CodeSubmissionAttempt.objects.filter(
        student=request.user,
        task__in=assigned_tasks,
        submitted_at__gte=session.started_at,
        problem_round=session.problem_round,
    ).values_list('task_id', flat=True).distinct()
    total_score = sum(CodeSubmission.objects.filter(
        student=request.user, task_id__in=session_attempted_task_ids,
        problem_round=session.problem_round,
    ).values_list('score', flat=True))
    total_max = sum(effective_task_max_score(exam, assigned_tasks, item) for item in assigned_tasks)
    current_hidden_passed = sum(1 for case in hidden_case_results if case['passed'])

    ExamEvent.objects.create(
    student=request.user, exam=exam, kind='submit_task',
    task_number=task_number(exam, task), passed=passed, total=attempt_total,
    score=current_score, max_score=task_max,
    )
    return JsonResponse({
        'task_id': task.id,
        'accepted': bool(count and passed == count and not complexity_error),
        'score': round(current_score, 2), 'max': round(task_max, 2),
        'best_score': round(best_score, 2),
        'best_passed': best_submission.passed,
        'best_total': best_submission.total,
        'total_score': round(total_score, 2),
        'total_max': round(total_max, 2),
        'time_limit_error': complexity_error,
        'hidden_passed': current_hidden_passed,
        'hidden_total': hidden_total,
        'hidden_results': hidden_case_results,
    })

@login_required
@require_POST
def reset_problem_list_view(request, exam_id):
    if request.user.role != 'student':
        return JsonResponse({'error': 'Not allowed.'}, status=403)
    exam = get_object_or_404(
        student_accessible_exams(request.user), id=exam_id, exam_type='code'
    )
    if ExamResult.objects.filter(student=request.user, exam=exam).exists() or not exam.is_open(grace_seconds=30):
        return JsonResponse({'error': 'This exam is closed.'}, status=403)

    with transaction.atomic():
        session = get_object_or_404(
            ExamSession.objects.select_for_update(), student=request.user, exam=exam,
        )
        if student_is_warning_blocked(request.user, exam, session):
            return JsonResponse({'error': 'You are blocked until your teacher resets your warnings.'}, status=423)
        limit = problem_reset_limit(exam)
        if session.problem_reset_count >= limit:
            return JsonResponse({'error': 'You have used all problem-list resets allowed for this exam.'}, status=429)

        pool = list(exam.code_tasks.filter(content_version=exam.content_version, is_archived=False))
        by_points = {}
        for task in pool:
            by_points.setdefault(format(float(task.points), 'g'), []).append(task)

        chosen = []
        distribution = exam.task_distribution or {}
        for points_key, point_tasks in by_points.items():
            try:
                requested = max(0, int(distribution.get(points_key, len(point_tasks))))
            except (TypeError, ValueError):
                requested = 0
            target = min(requested, len(point_tasks))
            if not target:
                continue
            chosen.extend(random.sample(point_tasks, target))

        if not chosen:
            return JsonResponse({'error': 'No problems are configured for this exam.'}, status=409)
        session.assigned_code_tasks.set(chosen)
        session.problem_reset_count += 1
        session.problem_round += 1
        session.save(update_fields=['problem_reset_count', 'problem_round'])

    return JsonResponse({
        'ok': True,
        'problem_reset_count': session.problem_reset_count,
        'problem_reset_limit': limit,
        'redirect_url': reverse('start_exam', args=[exam.id]) + '?problem_reset=1',
    })


@login_required
@require_POST
def reset_student_warnings_view(request, exam_id, student_id):
    if not request.user.is_teacher():
        return redirect('dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    students = User.objects.filter(
        id=student_id, role='student', student_groups__exams=exam
    )
    if exam.restrict_to_selected_students:
        students = students.filter(allowed_exams=exam)
    student = get_object_or_404(students)
    session = ExamSession.objects.filter(student=student, exam=exam).first()
    if session:
        session.warning_reset_at = timezone.now()
        session.save(update_fields=['warning_reset_at'])
    messages.success(request, f'Warnings reset for {student.get_full_name() or student.username}.')
    return redirect('exam_results', exam_id=exam.id)


@login_required
@require_POST
def reset_student_problem_resets_view(request, exam_id, student_id):
    if not request.user.is_teacher():
        return redirect('dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user, exam_type='code')
    students = User.objects.filter(
        id=student_id, role='student', student_groups__exams=exam,
    )
    if exam.restrict_to_selected_students:
        students = students.filter(allowed_exams=exam)
    student = get_object_or_404(students)
    session = ExamSession.objects.filter(student=student, exam=exam).first()
    if session:
        session.problem_reset_count = 0
        session.save(update_fields=['problem_reset_count'])
    messages.success(request, f'Problem-list resets were reset for {student.get_full_name() or student.username}.')
    return redirect('exam_results', exam_id=exam.id)


@login_required
@require_POST
def reset_result_view(request, exam_id, student_id):
    if not request.user.is_teacher():
        return redirect('dashboard')

    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    student = get_object_or_404(User, id=student_id)

    with transaction.atomic():
        ExamResult.objects.filter(student=student, exam=exam).delete()
        ExamSession.objects.filter(student=student, exam=exam).delete()
        Answer.objects.filter(student=student, question__exam=exam).delete()
        CodeSubmission.objects.filter(student=student, task__exam=exam).delete()
        CodeSubmissionAttempt.objects.filter(student=student, task__exam=exam).delete()
        Violation.objects.filter(student=student, exam=exam).delete()
        ExamEvent.objects.filter(student=student, exam=exam).delete()

    messages.success(
        request,
        f"{student.get_full_name() or student.username} exam result was reset.",
    )
    return redirect('exam_results', exam_id=exam.id)

@login_required
def admin_users_view(request):
    if not request.user.is_admin() or request.user.institution is None:
        return redirect('dashboard')

    institution = request.user.institution

    teachers = (
        User.objects.filter(institution=institution, role='teacher')
        .prefetch_related('teacher_groups')
        .order_by('last_name', 'first_name', 'username')
    )
    groups = (
        Group.objects.filter(institution=institution)
        .prefetch_related('teachers')
        .annotate(student_count=Count('students'))
        .order_by('name')
    )
    no_group_count = User.objects.filter(
        institution=institution, role='student', student_groups__isnull=True
    ).count()

    return render(request, 'admin_users.html', {
        'teachers': teachers,
        'groups': groups,
        'no_group_count': no_group_count,
    })


@login_required
@require_POST
def admin_assign_teacher_groups_view(request, teacher_id):
    if not request.user.is_admin() or request.user.institution is None:
        return redirect('dashboard')

    institution = request.user.institution

    teacher = get_object_or_404(
        User,
        id=teacher_id,
        role='teacher',
        institution=institution,
    )

    selected_ids = set(request.POST.getlist('group_ids'))

    if not selected_ids:
        messages.error(request, 'Select at least one group.')
        return redirect('admin_users')

    selected_groups = Group.objects.filter(
        id__in=selected_ids,
        institution=institution,
    )

    # POST ilə başqa müəssisənin və ya olmayan qrupun ID-si göndərilməsin.
    if selected_groups.count() != len(selected_ids):
        messages.error(request, 'One or more selected groups are invalid.')
        return redirect('admin_users')

    count = 0

    for group in selected_groups:
        group.teachers.add(teacher)
        count += 1

    messages.success(
        request,
        f'{count} group(s) assigned to {teacher.get_full_name() or teacher.username}.',
    )
    return redirect('admin_users')

@login_required
@require_POST
def admin_change_teacher_password_view(request, teacher_id):
    if not request.user.is_admin() or request.user.institution is None:
        return redirect('dashboard')

    teacher = get_object_or_404(
        User,
        id=teacher_id,
        role='teacher',
        institution=request.user.institution,
    )

    password = request.POST.get('new_password', '')
    confirmation = request.POST.get('confirm_password', '')

    if len(password) < 6:
        messages.error(request, 'Password must be at least 6 characters.')
    elif password != confirmation:
        messages.error(request, 'The passwords do not match.')
    else:
        teacher.set_password(password)
        teacher.save(update_fields=['password'])
        messages.success(
            request,
            f'Password updated for {teacher.get_full_name() or teacher.username}.',
        )

    return redirect('admin_users')

@login_required
@require_POST
def admin_transfer_group_view(request, group_id):
    if not request.user.is_admin() or request.user.institution is None:
        return redirect('dashboard')

    institution = request.user.institution

    group = get_object_or_404(
        Group,
        id=group_id,
        institution=institution,
    )

    target_teacher = get_object_or_404(
        User,
        id=request.POST.get('target_teacher_id'),
        role='teacher',
        institution=institution,
    )

    source_teacher = get_object_or_404(
        User,
        id=request.POST.get('source_teacher_id'),
        role='teacher',
        institution=institution,
    )

    if not group.teachers.filter(id=source_teacher.id).exists():
        messages.error(request, 'The selected teacher is not assigned to this group.')
        return redirect('admin_users')

    if source_teacher.id == target_teacher.id:
        messages.error(request, 'Choose a different teacher.')
        return redirect('admin_users')

    group.teachers.remove(source_teacher)
    group.teachers.add(target_teacher)

    messages.success(
        request,
        f'{group.name} was transferred from '
        f'{source_teacher.get_full_name() or source_teacher.username} '
        f'to {target_teacher.get_full_name() or target_teacher.username}.',
    )
    return redirect('admin_users')

@login_required
@require_POST
def admin_remove_group_teacher_view(request, group_id):
    if not request.user.is_admin() or request.user.institution is None:
        return redirect('dashboard')

    group = get_object_or_404(
        Group,
        id=group_id,
        institution=request.user.institution,
    )

    teacher = get_object_or_404(
        User,
        id=request.POST.get('teacher_id'),
        role='teacher',
        institution=request.user.institution,
    )
    if not group.teachers.filter(id=teacher.id).exists():
        messages.info(request, 'This teacher is not assigned to the group.')
    else:
        group.teachers.remove(teacher)
        messages.success(
            request,
            f'{group.name} was removed from {teacher.get_full_name() or teacher.username}.',
        )

    return redirect('admin_users')

@login_required
def admin_group_detail_view(request, group_id):
    if not request.user.is_admin() or request.user.institution is None:
        return redirect('dashboard')

    group = get_object_or_404(
        Group.objects.prefetch_related('teachers', 'students'),
        id=group_id,
        institution=request.user.institution,
    )

    if request.method == 'POST':
        action = request.POST.get('action')
        student_id = request.POST.get('student_id')

        if action == 'add':
            student = get_object_or_404(
                User,
                id=student_id,
                role='student',
                institution=request.user.institution,
            )

            if group.students.filter(id=student.id).exists():
                messages.info(request, 'This student is already in the group.')
            else:
                group.students.add(student)
                messages.success(
                    request,
                    f'{student.get_full_name() or student.username} was added to {group.name}.',
                )

        elif action == 'edit':
            student = get_object_or_404(
                group.students.filter(role='student'),
                id=student_id,
            )
            edit_form = AdminStudentEditForm(request.POST, instance=student)
            new_password = request.POST.get('new_password', '')
            confirm_password = request.POST.get('confirm_password', '')

            if new_password and len(new_password) < 6:
                messages.error(request, 'Password must be at least 6 characters.')
            elif new_password != confirm_password:
                messages.error(request, 'The passwords do not match.')
            elif edit_form.is_valid():
                student = edit_form.save(commit=False)

                if new_password:
                    student.set_password(new_password)

                student.save()
                messages.success(
                    request,
                    f'{student.get_full_name() or student.username} was updated.',
                )
            else:
                for errors in edit_form.errors.values():
                    for error in errors:
                        messages.error(request, error)

        else:
            student = group.students.filter(
                id=student_id,
                role='student',
            ).first()

            if student:
                group.students.remove(student)
                messages.success(
                    request,
                    f'{student.get_full_name() or student.username} was removed from the group.',
                )

        return redirect('admin_group_detail', group_id=group.id)

    students = group.students.filter(role='student').order_by(
        'last_name', 'first_name', 'username'
    )

    available_students = (
        User.objects.filter(
            institution=request.user.institution,
            role='student',
        )
        .exclude(student_groups=group)
        .order_by('last_name', 'first_name', 'username')
    )

    return render(request, 'admin_group_detail.html', {
        'group': group,
        'students': students,
        'available_students': available_students,
    })
@login_required
@require_POST
def exam_violation_view(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)

    if request.user.role != 'student' \
            or ExamResult.objects.filter(student=request.user, exam=exam).exists() \
            or not exam.is_open(grace_seconds=30):
        return JsonResponse({'ignored': True})

    try:
        kind = json.loads(request.body).get('kind')
    except ValueError:
        return JsonResponse({'error': 'Invalid request.'}, status=400)
    if kind not in VIOLATION_KINDS:
        return JsonResponse({'error': 'Invalid event type.'}, status=400)
    if kind == 'paste' and exam.allow_copy_paste:
        return JsonResponse({'ignored': True})

    # 3 saniyə ərzində təkrarlananları (blur + tab dəyişmə eyni anda) bir say
    session = ExamSession.objects.filter(student=request.user, exam=exam).first()
    if not session:
        return JsonResponse({'ignored': True})
    violations = Violation.objects.filter(student=request.user, exam=exam)
    if session and session.warning_reset_at:
        violations = violations.filter(created_at__gt=session.warning_reset_at)
    count_before = violations.count()
    limit = warning_limit(exam)
    if count_before >= limit:
        return JsonResponse({'count': count_before, 'max': limit, 'blocked': True})

    last = violations.order_by('-created_at').first()
    if last is None or (timezone.now() - last.created_at).total_seconds() >= 1:
        Violation.objects.create(student=request.user, exam=exam, kind=kind)

    count = violations.count()
    blocked = count >= limit
    return JsonResponse({'count': count, 'max': limit, 'blocked': blocked, 'removed': blocked})

KIND_LABELS = {
    'tab_hidden': 'Switched to another tab',
    'window_blur': 'Left the exam window',
    'paste': 'Pasted text',
}


@login_required
def teacher_live_view(request):
    if not request.user.is_teacher():
        return redirect('dashboard')
    return render(request, 'teacher_live.html')


@login_required
def teacher_live_feed_view(request):
    if not request.user.is_teacher():
        return JsonResponse({'error': 'forbidden'}, status=403)

    me = request.user
    now = timezone.now()
    since = parse_datetime(request.GET.get('since', '') or '') or (now - timedelta(hours=3))
    if timezone.is_naive(since):
        since = timezone.make_aware(since)

    def name(u):
        return u.get_full_name() or u.username

    events = []
    for s in ExamSession.objects.filter(
            exam__created_by=me, started_at__gt=since).select_related('student', 'exam'):
        events.append({'t': s.started_at, 'kind': 'entered', 'student': name(s.student),
                       'exam': s.exam.title, 'detail': 'Started the exam'})

    for v in Violation.objects.filter(
            exam__created_by=me, created_at__gt=since).select_related('student', 'exam'):
        events.append({'t': v.created_at, 'kind': 'warning', 'student': name(v.student),
                       'exam': v.exam.title, 'detail': KIND_LABELS.get(v.kind, v.kind)})

    # Emit a distinct live alert exactly at the warning that crosses the limit.
    for session in ExamSession.objects.filter(exam__created_by=me).select_related('student', 'exam'):
        warnings = Violation.objects.filter(student=session.student, exam=session.exam)
        if session.warning_reset_at:
            warnings = warnings.filter(created_at__gt=session.warning_reset_at)
        threshold_warning = warnings.order_by('created_at')[warning_limit(session.exam) - 1:warning_limit(session.exam)].first()
        if threshold_warning and threshold_warning.created_at > since:
            events.append({
                't': threshold_warning.created_at,
                'kind': 'blocked',
                'student': name(session.student),
                'exam': session.exam.title,
                'detail': 'Reached the warning limit. Exam access is blocked until warnings are reset.',
            })

    for r in ExamResult.objects.filter(
            exam__created_by=me, submitted_at__gt=since).select_related('student', 'exam'):
        events.append({'t': r.submitted_at, 'kind': 'submitted', 'student': name(r.student),
                       'exam': r.exam.title, 'detail': f'Finished the exam ({r.score:g} / {r.total:g})'})

    for ev in ExamEvent.objects.filter(
            exam__created_by=me, created_at__gt=since).select_related('student', 'exam'):
        if ev.kind == 'run':
            kind = 'run'
            detail = f'Task {ev.task_number}: ran code ({ev.passed}/{ev.total} public tests passed)'
        else:
            kind = 'task'
            detail = (f'Task {ev.task_number}: submitted code, {ev.passed}/{ev.total} tests passed, '
                      f'{ev.score:g}/{ev.max_score:g} points')
        events.append({'t': ev.created_at, 'kind': kind, 'student': name(ev.student),
                       'exam': ev.exam.title, 'detail': detail})

    events.sort(key=lambda e: e['t'])
    for e in events:
        e['t'] = e['t'].isoformat()

    # Hazırda imtahan verənlər
    finished = set(ExamResult.objects.filter(exam__created_by=me)
                   .values_list('student_id', 'exam_id'))
    warn_counts = {}
    active_sessions = ExamSession.objects.filter(exam__created_by=me).values(
        'student_id', 'exam_id', 'warning_reset_at'
    )
    for session_data in active_sessions:
        warnings = Violation.objects.filter(
            student_id=session_data['student_id'], exam_id=session_data['exam_id']
        )
        if session_data['warning_reset_at']:
            warnings = warnings.filter(created_at__gt=session_data['warning_reset_at'])
        warn_counts[(session_data['student_id'], session_data['exam_id'])] = warnings.count()
    active = []
    for s in ExamSession.objects.filter(
            exam__created_by=me, last_seen_at__gte=now - timedelta(seconds=45)
    ).select_related('student', 'exam'):
        key = (s.student_id, s.exam_id)
        if key in finished or not s.exam.is_open(grace_seconds=30):
            continue
        active.append({
            'student': name(s.student), 'exam': s.exam.title,
            'warnings': warn_counts.get(key, 0),
            'max': warning_limit(s.exam),
            'problem_resets': s.problem_reset_count,
            'problem_reset_limit': problem_reset_limit(s.exam) if s.exam.exam_type == 'code' else None,
            'blocked': warn_counts.get(key, 0) >= warning_limit(s.exam),
            'last_seen': s.last_seen_at.isoformat(),
        })
    active.sort(key=lambda a: -a['warnings'])

    return JsonResponse({'now': now.isoformat(), 'events': events, 'active': active})

@login_required
@require_POST
def select_code_language_view(request, exam_id):
    if request.user.role != 'student':
        return JsonResponse({'error': 'Not allowed.'}, status=403)

    exam = get_object_or_404(
        student_accessible_exams(request.user), id=exam_id, exam_type='code'
    )
    session = get_object_or_404(ExamSession, student=request.user, exam=exam)

    try:
        data = json.loads(request.body)
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Invalid request.'}, status=400)

    language = data.get('language')
    allowed = exam.allowed_languages or list(LANGUAGES)

    if language not in allowed:
        return JsonResponse({'error': 'This language is not allowed.'}, status=400)

    session.selected_language = language
    session.save(update_fields=['selected_language'])
    return JsonResponse({'ok': True})

def task_number(exam, task):
    ids = list(exam.code_tasks.filter(content_version=task.content_version).order_by('id').values_list('id', flat=True))
    return ids.index(task.id) + 1
