"""Async Celery tasks for heavy institution-wide report exports."""

import uuid

from celery import shared_task

from apps.accounts.services import get_user_in_institution
from apps.common.services import send_notification
from apps.dashboards.exports import (
    generate_evaluation_summary_pdf,
    generate_institution_excel_workbook,
    generate_sponsor_progress_digest_pdf,
)


@shared_task(name="apps.dashboards.tasks.export_institution_report_task")
def export_institution_report_task(
    *, institution_id: str, user_id: str, report_format: str = "excel"
) -> dict:
    inst_uuid = uuid.UUID(institution_id)
    user = get_user_in_institution(user_id=uuid.UUID(user_id), institution_id=inst_uuid)
    if user is None:
        return {"status": "skipped"}

    if report_format == "evaluation_pdf":
        payload = generate_evaluation_summary_pdf(institution_id=inst_uuid, user=user)
    elif report_format == "sponsor_pdf":
        payload = generate_sponsor_progress_digest_pdf(institution_id=inst_uuid, user=user)
    else:
        payload = generate_institution_excel_workbook(institution_id=inst_uuid, user=user)

    send_notification(
        event="report_export_ready",
        recipients=[user],
        title="Institutional Report Export Ready",
        message=f"Generated {report_format} export ({len(payload)} bytes).",
        context={"report_format": report_format, "byte_size": len(payload)},
    )
    return {"status": "completed", "byte_size": len(payload)}
