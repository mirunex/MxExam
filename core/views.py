import random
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
from core.models import Institution
from core.forms import InstitutionAdminForm
from core.code_import import parse_code_tasks
from core.code_runner import run_python
from core.models import CodeTask, CodeTestCase
import json
from django.http import FileResponse, Http404, JsonResponse
from django.views.decorators.http import require_POST
from core.code_runner import check_task
from core.models import CodeSubmission, CodeSubmissionAttempt
from core.excel_import import parse_students_excel
from django.db.models import Count
from django.utils import timezone
from core.models import Violation
from datetime import timedelta
from django.utils.dateparse import parse_datetime
from core.models import ExamEvent
from core.code_runner import run_code, LANGUAGES
from core.excel_tasks import parse_tasks_excel, count_tasks_by_points
from core.task_build import build_tests
import math

User = get_user_model()


def effective_task_max_score(exam, selected_tasks, task):
    base_total = sum(float(item.points) for item in selected_tasks)
    if exam.maximum_score is None or base_total <= 0:
        return float(task.points)
    return float(exam.maximum_score) * float(task.points) / base_total


ACTIVE_SESSION_GRACE = timedelta(seconds=45)


def exam_has_active_sessions(exam, now=None):
    now = now or timezone.now()
    return ExamSession.objects.filter(
        exam=exam,
        last_seen_at__gte=now - ACTIVE_SESSION_GRACE,
    ).exists()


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

def role_login_view(request, allowed_roles, title, subtitle):
    if request.user.is_authenticated:
        return redirect('dashboard')

    error = None

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(
            request,
            username=username,
            password=password,
        )

        if user and user.role in allowed_roles:
            login(request, user)
            return redirect('dashboard')

        error = 'The username, password, or account type is incorrect.'

    return render(request, 'login.html', {
        'error': error,
        'login_title': title,
        'login_subtitle': subtitle,
    })


def user_login_view(request):
    return role_login_view(
        request,
        ('teacher', 'student'),
        'MxExam',
        'Teacher and student sign-in',
    )


def admin_login_view(request):
    return role_login_view(
        request,
        ('admin',),
        'MxExam Admin',
        'Institution administrator sign-in',
    )


def superadmin_login_view(request):
    return role_login_view(
        request,
        ('superadmin',),
        'MxExam Control',
        'System super administrator sign-in',
    )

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

@login_required
def teacher_dashboard(request):
    if not request.user.is_teacher():
        return redirect('student_dashboard')

    exams = Exam.objects.filter(created_by=request.user).order_by('-created_at')
    now = timezone.now()
    language_names = {'python': 'Python', 'java': 'Java'}
    for exam in exams:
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
        edit_settings = {
            'title': exam.title,
            'start_time': timezone.localtime(exam.start_time).strftime('%Y-%m-%dT%H:%M') if exam.start_time else '',
            'end_time': timezone.localtime(exam.end_time).strftime('%Y-%m-%dT%H:%M') if exam.end_time else '',
            'max_warnings': exam.max_warnings,
            'maximum_score': exam.maximum_score or '',
            'allowed_languages': exam.allowed_languages or [],
            'allow_copy_paste': exam.allow_copy_paste,
            'hide_task_titles': exam.hide_task_titles,
            'questions_per_student': exam.questions_per_student,
            'task_distribution': [],
        }
        if exam.exam_type == 'code':
            grouped_points = {}
            for points in exam.code_tasks.filter(is_archived=False).values_list('points', flat=True):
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
            question_points = sorted(
                (float(points) for points in exam.questions.filter(is_archived=False).values_list('points', flat=True)),
                reverse=True,
            )
            requested = exam.questions_per_student
            selected_points = question_points[:requested] if requested and requested < len(question_points) else question_points
            exam.info_problem_limit = f'{len(selected_points)} of {len(question_points)} questions per student'
            exam.info_maximum_score = f'{sum(selected_points):.2f}'
            exam.info_languages = 'Not applicable'

        edit_settings['question_count'] = exam.questions.filter(is_archived=False).count()
        exam.info_edit_settings = json.dumps(edit_settings)

        end_time = exam.scheduled_end_time()
        if exam.start_time and now < exam.start_time:
            exam.info_status = 'Upcoming'
        elif end_time and now >= end_time:
            exam.info_status = 'Ended'
        else:
            exam.info_status = 'Active'

    return render(request, 'teacher_dashboard.html', {'exams': exams})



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
def create_exam_view(request):
    if not request.user.is_teacher():
        return redirect('student_dashboard')

    if request.method == 'POST':
        form = ExamForm(request.POST, teacher=request.user)
        pdf_form = PDFUploadForm(request.POST, request.FILES)
        form_ok = form.is_valid()
        pdf_ok = pdf_form.is_valid()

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
                        upload.seek(0)
                        exam.source_file = upload
                        exam.save()
                        form.save_m2m()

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

    return JsonResponse({
    'counts': count_tasks_by_points(tasks),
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

    exams = Exam.objects.filter(groups__students=request.user).distinct()
    exams = [e for e in exams if not e.has_ended()]
    now = timezone.now()

    results = {
        r.exam_id: r
        for r in ExamResult.objects.filter(student=request.user)
    }
    for exam in exams:
        exam.result = results.get(exam.id)
        exam.start_is_pending = bool(exam.start_time and now < exam.start_time)

    return render(request, 'student_dashboard.html', {
        'exams': exams,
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
    if exam.sessions.exists() or exam.results.exists():
        messages.error(request, 'Exam settings can only be edited before a student starts.')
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
        exam.questions_per_student = questions_per_student
        exam.maximum_score = maximum_score
        exam.allowed_languages = allowed_languages
        exam.task_distribution = task_distribution
        exam.allow_copy_paste = request.POST.get('allow_copy_paste') == '1'
        exam.hide_task_titles = request.POST.get('hide_task_titles') == '1'
        exam.save(update_fields=[
            'title', 'start_time', 'end_time', 'max_warnings', 'questions_per_student',
            'maximum_score', 'allowed_languages', 'task_distribution', 'allow_copy_paste',
            'hide_task_titles',
        ])

    messages.success(request, 'Exam settings updated successfully.')
    return redirect(f'{reverse("teacher_dashboard")}?source_updated={exam.pk}')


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

    exam = get_object_or_404(
        Exam,
        id=exam_id,
        groups__students=request.user,
    )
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

        tasks = list(session.assigned_code_tasks.all().order_by('id'))
        for task in tasks:
            task.max_score = effective_task_max_score(exam, tasks, task)
        subs = {
            s.task_id: s
            for s in CodeSubmission.objects.filter(student=request.user, task__in=tasks)
        }

        if request.method == 'POST':
            score = 0.0
            total = 0.0
            for task in tasks:
                code = request.POST.get(f'code_{task.id}', '')
                language = request.POST.get(f'language_{task.id}', session.selected_language)
                if language not in allowed_languages:
                    language = session.selected_language
                task_max = effective_task_max_score(exam, tasks, task)
                passed, count = check_task(task, code, language=language)
                earned = task_max * passed / count if count else 0.0
                CodeSubmissionAttempt.objects.create(
                    student=request.user, task=task, code=code,
                    language=language, passed=passed, total=count, score=earned,
                )
                CodeSubmission.objects.update_or_create(
                    student=request.user, task=task,
                    defaults={'code': code, 'language': language, 'passed': passed, 'total': count, 'score': earned},
                )
                score += earned
                total += task_max
            ExamResult.objects.update_or_create(
                student=request.user, exam=exam,
                defaults={'score': score, 'total': total},
            )
            return redirect('student_dashboard')

        for task in tasks:
            task.sub = subs.get(task.id)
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
    })
@login_required
def exam_results_view(request, exam_id):
    if not request.user.is_teacher():
        return redirect('student_dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    students = User.objects.filter(role='student', student_groups__exams=exam).distinct().order_by('last_name', 'first_name', 'username')
    results_by_id = {r.student_id: r for r in exam.results.select_related('student')}
    sessions_by_id = {s.student_id: s for s in exam.sessions.select_related('student')}
    roster = []
    for student in students:
        student.exam_result = results_by_id.get(student.id)
        student.exam_session = sessions_by_id.get(student.id)
        student.is_online = bool(student.exam_session and student.exam_session.last_seen_at and student.exam_session.last_seen_at >= timezone.now() - timedelta(seconds=45) and not student.exam_result)
        student.violation_count = Violation.objects.filter(student=student, exam=exam).count()
        student.submission_count = CodeSubmissionAttempt.objects.filter(student=student, task__exam=exam).count()
        roster.append(student)
    return render(request, 'exam_results.html', {'exam': exam, 'results': roster})


@login_required
def teacher_student_detail_view(request, exam_id, student_id):
    if not request.user.is_teacher():
        return redirect('dashboard')
    exam = get_object_or_404(Exam, id=exam_id, created_by=request.user)
    student = get_object_or_404(User, id=student_id, role='student', student_groups__exams=exam)
    session = ExamSession.objects.filter(student=student, exam=exam).first()
    attempts = CodeSubmissionAttempt.objects.filter(student=student, task__exam=exam).select_related('task')
    events = ExamEvent.objects.filter(student=student, exam=exam)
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
    session = ExamSession.objects.filter(student=request.user, exam_id=exam_id, exam__groups__students=request.user).first()
    if not session or ExamResult.objects.filter(student=request.user, exam_id=exam_id).exists():
        return JsonResponse({'ok': False}, status=404)
    session.last_seen_at = timezone.now()
    session.save(update_fields=['last_seen_at'])
    return JsonResponse({'ok': True})


@login_required
@require_POST
def exam_exit_view(request, exam_id):
    if request.user.role != 'student':
        return JsonResponse({'ok': False}, status=403)
    session = ExamSession.objects.filter(
        student=request.user,
        exam_id=exam_id,
        exam__groups__students=request.user,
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
    exam = get_object_or_404(Exam, id=exam_id, exam_type='code', groups__students=request.user)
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
    passed = 0
    for case_no, test in enumerate(visible_tests, 1):
        output, error = run_code(code, test.input_data, language)
        ok = not error and output == test.expected_output.strip()
        passed += int(ok)
        results.append({
            'case': case_no,
            'verdict': 'Accepted' if ok else ('Runtime Error' if error else 'Wrong Answer'),
            'ok': ok,
        })
    ExamEvent.objects.create(student=request.user, exam=exam, kind='run', task_number=task_number(exam, task), passed=passed, total=len(visible_tests))
    return JsonResponse({'results': results, 'passed': passed, 'total': len(visible_tests)})

@login_required
@require_POST
def submit_task_view(request, exam_id):
    if request.user.role != 'student':
        return JsonResponse({'error': 'You are not allowed to do this.'}, status=403)

    exam = get_object_or_404(
        Exam,
        id=exam_id,
        exam_type='code',
        groups__students=request.user,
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
    if not session.assigned_code_tasks.filter(pk=task.pk).exists():
        return JsonResponse({'error': 'Task is not assigned to your exam.'}, status=404)
    language = data.get('language')
    allowed_languages = exam.allowed_languages or list(LANGUAGES)
    if language not in allowed_languages:
        return JsonResponse({'error': 'This language is not allowed.'}, status=400)
    session.selected_language = language
    session.save(update_fields=['selected_language'])

    code = data.get('code', '')
    if len(code) > 20000:
        return JsonResponse({'error': 'Code is too long.'}, status=400)

    assigned_tasks = list(session.assigned_code_tasks.all())
    task_max = effective_task_max_score(exam, assigned_tasks, task)
    passed, count = check_task(task, code, language=language)
    earned = task_max * passed / count if count else 0.0

    CodeSubmissionAttempt.objects.create(student=request.user, task=task, code=code, language=language, passed=passed, total=count, score=earned)
    CodeSubmission.objects.update_or_create(
        student=request.user, task=task,
        defaults={'code': code, 'language': language, 'passed': passed, 'total': count, 'score': earned},
    )
    ExamEvent.objects.create(
    student=request.user, exam=exam, kind='submit_task',
    task_number=task_number(exam, task), passed=passed, total=count,
    score=earned, max_score=task_max,
    )
    return JsonResponse({'task_id': task.id, 'accepted': bool(count and passed == count), 'score': round(earned, 2), 'max': round(task_max, 2)})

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
    last = Violation.objects.filter(student=request.user, exam=exam).order_by('-created_at').first()
    if last is None or (timezone.now() - last.created_at).total_seconds() >= 1:
        Violation.objects.create(student=request.user, exam=exam, kind=kind)

    count = Violation.objects.filter(student=request.user, exam=exam).count()
    limit = getattr(exam, 'max_warnings', 3) or 3
    return JsonResponse({'count': count, 'max': limit, 'removed': count >= limit})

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
    warn_counts = {
        (st, ex): c
        for st, ex, c in Violation.objects.filter(exam__created_by=me)
        .values_list('student_id', 'exam_id').annotate(c=Count('id'))
    }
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
            'max': getattr(s.exam, 'max_warnings', 3) or 3,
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
        Exam,
        id=exam_id,
        exam_type='code',
        groups__students=request.user,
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
