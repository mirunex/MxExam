from django.contrib import admin
from django.urls import path
from django.contrib.auth import views as auth_views
from core import views

urlpatterns = [
    path('student', views.student_login_view, name='student_login'),
    path('teacher', views.teacher_login_view, name='teacher_login'),
    path('admin', views.admin_login_view, name='admin_login'),
    path('superadmin', views.superadmin_login_view, name='superadmin_login'),
    path('admin/', admin.site.urls),
    
    # Giriş ve Çıxış
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    
    # Paneller
    path('', views.dashboard_view, name='dashboard'),
    path('home/', views.dashboard_view, name='home'),
    path('teacher/', views.teacher_dashboard, name='teacher_dashboard'),
    path('student/', views.student_dashboard, name='student_dashboard'),
    path('student/exams/', views.student_dashboard, name='student_exams'),
    path('student/results/', views.student_dashboard, name='student_results'),
    path('student/profile/', views.student_dashboard, name='student_profile'),
    path('superadmin/', views.superadmin_dashboard, name='superadmin_dashboard'),
    path('superadmin/institutions/new/', views.institution_create_view, name='institution_create'),
    path('superadmin/institutions/<int:institution_id>/add-admin/', views.institution_admin_create_view, name='institution_admin_create'),
    path('admin-panel/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-panel/teachers/new/', views.teacher_create_view, name='teacher_create'),
    path('admin-panel/groups/', views.admin_groups_view, name='admin_groups'),
    path('admin-panel/students/new/', views.student_create_view, name='student_create'),
    path('admin-panel/students/import/', views.student_import_view, name='student_import'),
    path('admin-panel/students/import/confirm/', views.student_import_confirm_view, name='student_import_confirm'),
    path('admin-panel/groups/<int:group_id>/', views.admin_group_detail_view, name='admin_group_detail'),
    path('admin-panel/users/', views.admin_users_view, name='admin_users'),
    path('admin-panel/teachers/<int:teacher_id>/assign-groups/', views.admin_assign_teacher_groups_view, name='admin_assign_teacher_groups'),
    path(
    'admin-panel/groups/<int:group_id>/transfer/',
    views.admin_transfer_group_view,
    name='admin_transfer_group',
),
    path(
    'admin-panel/groups/<int:group_id>/remove-teacher/',
    views.admin_remove_group_teacher_view,
    name='admin_remove_group_teacher',
),
path(
    'admin-panel/teachers/<int:teacher_id>/change-password/',
    views.admin_change_teacher_password_view,
    name='admin_change_teacher_password',
),
    # İmtahan əməliyyatları  
    path('teacher/exam/delete/<int:exam_id>/', views.delete_exam_view, name='delete_exam'),
    path('teacher/exams/<int:exam_id>/source/download/', views.download_exam_source_view, name='download_exam_source'),
    path('teacher/exams/<int:exam_id>/source/replace/', views.replace_exam_source_view, name='replace_exam_source'),
    path('teacher/exams/<int:exam_id>/settings/edit/', views.edit_exam_settings_view, name='edit_exam_settings'),
    path('teacher/exams/<int:exam_id>/start-now/', views.start_exam_now_view, name='start_exam_now'),
    path('teacher/exams/<int:exam_id>/end-now/', views.end_exam_now_view, name='end_exam_now'),
    path('teacher/exam/<int:exam_id>/add-question/', views.add_question_view, name='add_question'),
    path('teacher/groups/', views.teacher_groups, name='teacher_groups'),
    path('teacher/groups/<int:group_id>/', views.teacher_group_detail, name='teacher_group_detail'),
    path('teacher/exam/<int:exam_id>/upload-pdf/', views.upload_exam_pdf, name='upload_exam_pdf'),
    path('student/exam/<int:exam_id>/', views.start_exam_view, name='start_exam'),
    path('student/exam/<int:exam_id>/save-answer/', views.save_exam_answer_view, name='save_exam_answer'),
    path('teacher/exams/new/', views.create_exam_view, name='create_exam'),
    path('teacher/exams/task-template.xlsx', views.download_code_task_template_view, name='download_code_task_template'),
    path('teacher/groups/exam-students/', views.exam_group_students_view, name='exam_group_students'),
    path('teacher/exams/analyze-upload/', views.analyze_exam_upload_view, name='analyze_exam_upload'),
    path('teacher/exams/<int:exam_id>/results/', views.exam_results_view, name='exam_results'),
    path('teacher/exams/<int:exam_id>/results/export/', views.export_exam_results_view, name='export_exam_results'),
    path('teacher/exams/<int:exam_id>/students/<int:student_id>/', views.teacher_student_detail_view, name='teacher_student_detail'),
    path('teacher/exams/<int:exam_id>/grade/<int:student_id>/', views.grade_written_view, name='grade_written'),
    path('student/exam/<int:exam_id>/run/', views.run_code_view, name='run_code'),
    path('student/exam/<int:exam_id>/submit-task/', views.submit_task_view, name='submit_task'),
    path('student/exam/<int:exam_id>/reset-problem-list/', views.reset_problem_list_view, name='reset_problem_list'),
    path(
    'student/exam/<int:exam_id>/language/',
    views.select_code_language_view,
    name='select_code_language',
),

    path('teacher/exams/<int:exam_id>/students/<int:student_id>/reset-warnings/', views.reset_student_warnings_view, name='reset_student_warnings'),
    path('teacher/exams/<int:exam_id>/students/<int:student_id>/reset-problem-resets/', views.reset_student_problem_resets_view, name='reset_student_problem_resets'),
    path('teacher/exams/<int:exam_id>/reset/<int:student_id>/', views.reset_result_view, name='reset_result'),
    path('student/exam/<int:exam_id>/violation/', views.exam_violation_view, name='exam_violation'),
    path('student/exam/<int:exam_id>/presence/', views.exam_presence_view, name='exam_presence'),
    path('student/exam/<int:exam_id>/exit/', views.exam_exit_view, name='exam_exit'),
    path('teacher/live/', views.teacher_live_view, name='teacher_live'),
    path('teacher/live/feed/', views.teacher_live_feed_view, name='teacher_live_feed'),
]
