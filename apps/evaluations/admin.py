from django.contrib import admin

from apps.evaluations.models import Evaluation, Moderation, Rubric, VivaSchedule


@admin.register(Rubric)
class RubricAdmin(admin.ModelAdmin):
    list_display = ("name", "programme", "total_max_score", "divergence_threshold_pct", "is_active")
    list_filter = ("programme", "is_active", "institution")


@admin.register(VivaSchedule)
class VivaScheduleAdmin(admin.ModelAdmin):
    list_display = ("allocation", "scheduled_at", "venue", "status")
    list_filter = ("status", "institution")


@admin.register(Evaluation)
class EvaluationAdmin(admin.ModelAdmin):
    list_display = ("allocation", "examiner", "rubric", "total_score", "is_final", "evaluated_at")
    list_filter = ("is_final", "institution")


@admin.register(Moderation)
class ModerationAdmin(admin.ModelAdmin):
    list_display = ("allocation", "rubric", "divergence_percentage", "status", "moderated_score")
    list_filter = ("status", "institution")
