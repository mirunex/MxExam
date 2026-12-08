from django.conf import settings
from django.db import models


class ExamSession(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="exam_sessions",
        verbose_name="Student",
    )
    exam = models.ForeignKey(
        "core.Exam",
        on_delete=models.CASCADE,
        related_name="sessions",
        verbose_name="Exam",
    )
    questions = models.ManyToManyField(
        "core.Question",
        related_name="sessions",
        verbose_name="Assigned questions",
    )
    assigned_code_tasks = models.ManyToManyField(
        "core.CodeTask",
        related_name="assigned_sessions",
        blank=True,
        verbose_name="Assigned code tasks",
    )
    selected_language = models.CharField(
        max_length=10,
        default="python",
        verbose_name="Selected coding language",
    )
    content_version = models.PositiveIntegerField(default=1, verbose_name="Assigned content version")
    warning_reset_at = models.DateTimeField(null=True, blank=True, verbose_name="Warnings reset at")
    problem_reset_count = models.PositiveIntegerField(default=0, verbose_name="Problem-list resets used")
    problem_round = models.PositiveIntegerField(default=0, verbose_name="Current problem-list round")
    seen_code_task_ids = models.JSONField(default=list, blank=True, verbose_name="Previously assigned code problems")
    started_at = models.DateTimeField(auto_now_add=True, verbose_name="Start time")
    last_seen_at = models.DateTimeField(null=True, blank=True, verbose_name="Last activity")

    class Meta:
        unique_together = ("student", "exam")
        verbose_name = "Exam session"
        verbose_name_plural = "Exam sessions"

    def __str__(self):
        return f"{self.student.username} - {self.exam.title} session"
