"""Business logic for queuing, executing, and reviewing Originality & Similarity checks."""

import logging
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.accounts.services import get_institution_coordinators
from apps.allocations.services import get_allocation_notification_targets
from apps.common.services import create_audit_log, send_notification
from apps.common.storage import generate_presigned_download_url
from apps.milestones.services import (
    get_deliverable_version_dto,
    list_corpus_version_dtos,
    open_deliverable_version_bytes,
)
from apps.similarity.models import SimilarityReport
from apps.similarity.permissions import can_review_similarity_report, can_view_similarity_report
from apps.similarity.runners import (
    CorpusItem,
    RunnerExecutionError,
    UnsafeArchiveError,
    get_similarity_runner,
)

logger = logging.getLogger(__name__)


def _default_tool_for_dto(dto) -> str:
    provider = getattr(settings, "SIMILARITY_PROVIDER", "builtin").strip().lower()
    if provider == "jplag":
        return SimilarityReport.ToolUsed.JPLAG
    if provider == "moss":
        return SimilarityReport.ToolUsed.MOSS
    is_code = dto.deliverable_type == "code" or dto.original_filename.lower().endswith(".zip")
    return (
        SimilarityReport.ToolUsed.BUILTIN_CODE
        if is_code
        else SimilarityReport.ToolUsed.BUILTIN_TEXT
    )


@transaction.atomic
def queue_similarity_check(
    *,
    deliverable_version_id: uuid.UUID,
    institution_id: uuid.UUID | None = None,
    actor: CustomUser | None = None,
    threshold: Decimal | None = None,
    ip_address: str | None = None,
) -> SimilarityReport:
    """Creates a queued SimilarityReport and dispatches Celery task post-commit."""
    from apps.similarity.tasks import run_similarity_check_task

    resolved_inst_id = institution_id or (actor.institution_id if actor else None)
    if resolved_inst_id is None:
        raise ValidationError("Institution context is required to queue similarity checks.")

    dto = get_deliverable_version_dto(
        version_id=deliverable_version_id,
        institution_id=resolved_inst_id,
    )
    if dto is None:
        raise ValidationError("Deliverable version not found in your institution.")

    configured_threshold = Decimal(str(getattr(settings, "SIMILARITY_DEFAULT_THRESHOLD", "25.00")))
    resolved_threshold = Decimal(str(threshold)) if threshold is not None else configured_threshold
    report = SimilarityReport.objects.create(
        institution_id=resolved_inst_id,
        deliverable_version_id=dto.id,
        tool_used=_default_tool_for_dto(dto),
        status=SimilarityReport.Status.QUEUED,
        threshold_used=resolved_threshold,
    )

    if actor is not None:
        create_audit_log(
            institution=actor.institution,
            actor=actor,
            action="similarity_check_queued",
            target=report,
            after={"deliverable_version_id": str(dto.id), "tool_used": report.tool_used},
            ip_address=ip_address,
        )

    report_id_str = str(report.id)
    transaction.on_commit(lambda: run_similarity_check_task.delay(report_id_str))
    return report


def execute_similarity_check(*, report_id: uuid.UUID) -> SimilarityReport | None:
    """Executes the configured similarity runner and stores report artifacts & flags."""
    report = SimilarityReport.objects.filter(id=report_id).first()
    if report is None:
        return None

    report.status = SimilarityReport.Status.RUNNING
    report.error_message = ""
    report.save(update_fields=["status", "error_message", "updated_at"])

    try:
        dto = get_deliverable_version_dto(
            version_id=report.deliverable_version_id,
            institution_id=report.institution_id,
        )
        if dto is None:
            raise RunnerExecutionError("Target deliverable version no longer exists.")

        target_bytes = open_deliverable_version_bytes(
            version_id=dto.id,
            institution_id=report.institution_id,
        )
        target_item = CorpusItem(
            version_id=str(dto.id),
            label=f"{dto.original_filename} (v{dto.version_number})",
            content=target_bytes,
            mime_type=dto.mime_type,
            deliverable_type=dto.deliverable_type,
        )

        corpus_dtos = list_corpus_version_dtos(
            institution_id=report.institution_id,
            exclude_version_id=dto.id,
            exclude_allocation_id=dto.allocation_id,
            limit=100,
        )
        corpus_items: list[CorpusItem] = []
        for item_dto in corpus_dtos:
            try:
                raw = open_deliverable_version_bytes(
                    version_id=item_dto.id,
                    institution_id=report.institution_id,
                )
            except Exception:  # noqa: BLE001
                continue
            corpus_items.append(
                CorpusItem(
                    version_id=str(item_dto.id),
                    label=f"{item_dto.original_filename} (v{item_dto.version_number})",
                    content=raw,
                    mime_type=item_dto.mime_type,
                    deliverable_type=item_dto.deliverable_type,
                )
            )

        runner = get_similarity_runner()
        result = runner.run(target_item, corpus_items)

        report.tool_used = result.tool_used
        report.similarity_score = result.score
        report.matched_sources = result.matched_sources
        report.is_flagged = result.score >= report.threshold_used
        report.status = SimilarityReport.Status.COMPLETED
        report.checked_at = timezone.now()
        report.report_file.save(
            f"similarity_{report.id}.html",
            ContentFile(result.report_bytes),
            save=False,
        )
        report.save()

        if report.is_flagged:
            coordinators = get_institution_coordinators(institution_id=report.institution_id)
            _, supervisor = get_allocation_notification_targets(
                allocation_id=dto.allocation_id,
                institution_id=report.institution_id,
            )
            recipients = list(coordinators)
            if supervisor is not None and supervisor not in recipients:
                recipients.append(supervisor)
            send_notification(
                event="similarity_flagged",
                recipients=recipients,
                title=f"Similarity Alert ({result.score}%): {dto.original_filename}",
                message=(
                    f"Submission '{dto.original_filename}' (v{dto.version_number}) scored "
                    f"{result.score}% (>= {report.threshold_used}% threshold) and requires review."
                ),
                context={"report_id": str(report.id), "version_id": str(dto.id)},
            )
        return report

    except UnsafeArchiveError as exc:
        logger.warning("Unsafe archive detected for similarity report %s: %s", report.id, exc)
        report.status = SimilarityReport.Status.FAILED
        report.error_message = str(exc)
        report.checked_at = timezone.now()
        report.save(update_fields=["status", "error_message", "checked_at", "updated_at"])
        return report

    except RunnerExecutionError as exc:
        logger.warning("Similarity runner failure for report %s: %s", report.id, exc)
        report.status = SimilarityReport.Status.FAILED
        report.error_message = str(exc)
        report.checked_at = timezone.now()
        report.save(update_fields=["status", "error_message", "checked_at", "updated_at"])
        return report

    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected similarity pipeline error for %s: %s", report.id, exc)
        report.status = SimilarityReport.Status.FAILED
        report.error_message = "Similarity analyzer encountered an internal error; please retry."
        report.checked_at = timezone.now()
        report.save(update_fields=["status", "error_message", "checked_at", "updated_at"])
        return report


@transaction.atomic
def review_similarity_report(
    *,
    report_id: uuid.UUID,
    reviewer: CustomUser,
    decision: str,
    notes: str = "",
    ip_address: str | None = None,
) -> SimilarityReport:
    """Coordinator/Admin/Supervisor resolution of a similarity report with AuditLog."""
    if not reviewer.institution_id:
        raise PermissionDenied("Institution context is required.")
    if decision not in (
        SimilarityReport.ReviewStatus.CLEARED,
        SimilarityReport.ReviewStatus.CONFIRMED_PLAGIARISM,
    ):
        raise ValidationError("Invalid review decision.")

    report = (
        SimilarityReport.objects.select_for_update()
        .select_related("institution")
        .filter(id=report_id, institution_id=reviewer.institution_id)
        .first()
    )
    if report is None:
        raise ValidationError("Similarity report not found.")
    if not can_review_similarity_report(reviewer, report):
        raise PermissionDenied("You are not authorized to review this similarity report.")

    before = {
        "review_status": report.review_status,
        "review_notes": report.review_notes,
    }
    report.review_status = decision
    report.reviewed_by = reviewer
    report.review_notes = notes.strip()
    report.save(update_fields=["review_status", "reviewed_by", "review_notes", "updated_at"])

    create_audit_log(
        institution=report.institution,
        actor=reviewer,
        action="similarity_report_reviewed",
        target=report,
        before=before,
        after={"review_status": report.review_status, "review_notes": report.review_notes},
        ip_address=ip_address,
    )
    return report


def get_authorized_report_download(
    *, report_id: uuid.UUID, user: CustomUser
) -> tuple[SimilarityReport, str | None]:
    """Authorizes access and returns (SimilarityReport, presigned_url_or_None)."""
    if not user.institution_id:
        raise PermissionDenied("Institution context is required.")
    report = (
        SimilarityReport.objects.for_institution(user.institution_id).filter(id=report_id).first()
    )
    if report is None:
        raise ValidationError("Similarity report not found.")
    if not can_view_similarity_report(user, report):
        raise PermissionDenied("You are not authorized to download this similarity report.")
    if not report.report_file:
        raise ValidationError("Report artifact is not available for download yet.")
    return report, generate_presigned_download_url(report.report_file)
