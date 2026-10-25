"""Celery background and scheduled tasks for Milestones."""

from celery import shared_task

from apps.milestones.services import mark_overdue_milestones_service


@shared_task(name="apps.milestones.tasks.mark_overdue_milestones")
def mark_overdue_milestones() -> int:
    """Daily Beat task marking past-due pending milestones as overdue."""
    return mark_overdue_milestones_service()
