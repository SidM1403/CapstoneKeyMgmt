"""Celery tasks for executing asynchronous originality & similarity checks."""

import uuid

from celery import shared_task

from apps.similarity.services import execute_similarity_check


@shared_task(name="apps.similarity.tasks.run_similarity_check_task")
def run_similarity_check_task(report_id: str) -> str:
    """Executes similarity analysis asynchronously outside HTTP request/response."""
    report = execute_similarity_check(report_id=uuid.UUID(report_id))
    return report.status if report is not None else "missing"
