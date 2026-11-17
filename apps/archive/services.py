"""Business logic for Institutional Project Archival & Public Showcase Publication."""

import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.allocations.models import ProjectAllocation
from apps.archive.cache import invalidate_showcase_cache
from apps.archive.models import ArchiveEntry, ShowcasePermission
from apps.archive.permissions import (
    ARCHIVE_GOVERNANCE_ROLES,
    can_archive_allocation,
    is_external_sponsor,
)
from apps.common.permissions import user_has_any_role
from apps.common.services import create_audit_log
from apps.common.storage import generate_presigned_download_url, validate_uploaded_file

ARCHIVE_REPORT_ALLOWED_MIMES = ("application/pdf",)
ARCHIVE_REPORT_MAX_BYTES = 25 * 1024 * 1024
ALLOWED_OUTCOME_TYPES = {"publication", "patent", "product", "startup"}
ALLOWED_RESTRICTED_FIELDS = {"sponsor_name", "repository_url", "final_report", "outcomes"}


def _normalize_keywords(keywords) -> list[str]:
    if not keywords:
        return []
    if isinstance(keywords, str):
        items = [k.strip() for k in keywords.split(",")]
    elif isinstance(keywords, list):
        items = [str(k).strip() for k in keywords]
    else:
        raise ValidationError("Keywords must be a list of strings or comma-separated text.")
    deduped: list[str] = []
    for kw in items:
        if kw and kw not in deduped:
            deduped.append(kw[:60])
    return deduped[:25]


def _normalize_outcomes(outcomes) -> list[dict]:
    if not outcomes:
        return []
    if not isinstance(outcomes, list):
        raise ValidationError("Outcomes must be a JSON list of outcome objects.")
    cleaned: list[dict] = []
    for idx, entry in enumerate(outcomes):
        if not isinstance(entry, dict):
            raise ValidationError(f"Outcome #{idx + 1} must be an object.")
        otype = str(entry.get("type", "")).strip().lower()
        title = str(entry.get("title", "")).strip()
        url = str(entry.get("url", "")).strip()
        year = entry.get("year")
        if otype not in ALLOWED_OUTCOME_TYPES:
            raise ValidationError(
                f"Invalid outcome type '{otype}'. Allowed: {sorted(ALLOWED_OUTCOME_TYPES)}."
            )
        if not title:
            raise ValidationError(f"Outcome #{idx + 1} requires a non-empty title.")
        cleaned.append({"type": otype, "title": title, "url": url, "year": year})
    return cleaned


def _build_search_blob(
    allocation: ProjectAllocation, keywords: list[str], outcomes: list[dict]
) -> str:
    parts = [
        allocation.problem_statement.title,
        allocation.problem_statement.department,
        allocation.team.name,
        allocation.academic_year,
        *keywords,
        *(o.get("title", "") for o in outcomes),
        *(o.get("type", "") for o in outcomes),
    ]
    return " ".join(p for p in parts if p)


@transaction.atomic
def archive_project(
    *,
    allocation_id: uuid.UUID,
    actor: CustomUser,
    abstract: str,
    keywords=None,
    outcomes=None,
    final_report=None,
    repository_url: str = "",
    ip_address: str | None = None,
) -> ArchiveEntry:
    if not can_archive_allocation(actor, allocation_id):
        raise PermissionDenied("You are not authorized to archive this project.")

    allocation = (
        ProjectAllocation.objects.for_institution(actor.institution_id)
        .select_related("team", "problem_statement")
        .filter(id=allocation_id)
        .first()
    )
    if allocation is None:
        raise ValidationError("Project allocation not found in your institution.")

    clean_abstract = abstract.strip()
    if len(clean_abstract) < 20:
        raise ValidationError("Archive abstract must be at least 20 characters.")

    clean_keywords = _normalize_keywords(keywords)
    clean_outcomes = _normalize_outcomes(outcomes)

    if final_report is not None:
        validate_uploaded_file(
            final_report,
            allowed_mimes=ARCHIVE_REPORT_ALLOWED_MIMES,
            max_bytes=ARCHIVE_REPORT_MAX_BYTES,
        )

    search_blob = _build_search_blob(allocation, clean_keywords, clean_outcomes)

    entry, created = ArchiveEntry.objects.get_or_create(
        institution_id=actor.institution_id,
        allocation=allocation,
        defaults={
            "abstract": clean_abstract,
            "keywords": clean_keywords,
            "outcomes": clean_outcomes,
            "repository_url": repository_url.strip(),
            "search_blob": search_blob,
        },
    )
    if not created:
        entry.abstract = clean_abstract
        entry.keywords = clean_keywords
        entry.outcomes = clean_outcomes
        entry.repository_url = repository_url.strip()
        entry.search_blob = search_blob

    if final_report is not None:
        entry.final_report = final_report

    entry.save()

    ShowcasePermission.objects.get_or_create(
        institution_id=actor.institution_id,
        archive_entry=entry,
        defaults={"is_public": False, "restricted_fields": []},
    )

    create_audit_log(
        institution=actor.institution,
        actor=actor,
        action="project_archived" if created else "project_archive_updated",
        target=entry,
        after={
            "allocation_id": str(allocation.id),
            "keywords": clean_keywords,
            "outcome_count": len(clean_outcomes),
        },
        ip_address=ip_address,
    )
    invalidate_showcase_cache()
    return entry


@transaction.atomic
def set_showcase_permission(
    *,
    archive_entry_id: uuid.UUID,
    coordinator: CustomUser,
    is_public: bool,
    restricted_fields: list[str] | None = None,
    ip_address: str | None = None,
) -> ShowcasePermission:
    if is_external_sponsor(coordinator) or not user_has_any_role(
        coordinator, ARCHIVE_GOVERNANCE_ROLES
    ):
        raise PermissionDenied("Only coordinators or administrators may manage showcase access.")

    entry = (
        ArchiveEntry.objects.for_institution(coordinator.institution_id)
        .filter(id=archive_entry_id)
        .first()
    )
    if entry is None:
        raise ValidationError("Archive entry not found in your institution.")

    cleaned_restricted: list[str] = []
    for field_name in restricted_fields or []:
        norm = str(field_name).strip()
        if norm not in ALLOWED_RESTRICTED_FIELDS:
            allowed = sorted(ALLOWED_RESTRICTED_FIELDS)
            raise ValidationError(f"Unsupported restricted field '{norm}'. Allowed: {allowed}.")
        if norm not in cleaned_restricted:
            cleaned_restricted.append(norm)

    perm, _ = ShowcasePermission.objects.select_for_update().get_or_create(
        institution_id=coordinator.institution_id,
        archive_entry=entry,
        defaults={"is_public": False, "restricted_fields": []},
    )
    before = {
        "is_public": perm.is_public,
        "restricted_fields": list(perm.restricted_fields or []),
    }

    perm.is_public = bool(is_public)
    perm.restricted_fields = cleaned_restricted
    perm.approved_by = coordinator if perm.is_public else None
    perm.approved_at = timezone.now() if perm.is_public else None
    perm.save(
        update_fields=[
            "is_public",
            "restricted_fields",
            "approved_by",
            "approved_at",
            "updated_at",
        ]
    )

    create_audit_log(
        institution=coordinator.institution,
        actor=coordinator,
        action="showcase_permission_updated",
        target=perm,
        before=before,
        after={
            "is_public": perm.is_public,
            "restricted_fields": perm.restricted_fields,
        },
        ip_address=ip_address,
    )
    invalidate_showcase_cache()
    return perm


def serialize_public_showcase_entry(entry: ArchiveEntry) -> dict:
    """Renders public showcase payload strictly masking restricted_fields and zero grades."""
    perm = getattr(entry, "showcase_permission", None)
    restricted = set(perm.restricted_fields or []) if perm else set()

    sponsor = entry.allocation.problem_statement.sponsor
    raw_sponsor_name = sponsor.company_name if sponsor is not None else None
    report_url = (
        generate_presigned_download_url(entry.final_report)
        if entry.final_report and "final_report" not in restricted
        else None
    )
    return {
        "id": str(entry.id),
        "problem_title": entry.allocation.problem_statement.title,
        "team_name": entry.allocation.team.name,
        "department": entry.allocation.problem_statement.department,
        "academic_year": entry.allocation.academic_year,
        "abstract": entry.abstract,
        "keywords": list(entry.keywords or []),
        "sponsor_name": None if "sponsor_name" in restricted else raw_sponsor_name,
        "repository_url": "" if "repository_url" in restricted else entry.repository_url,
        "final_report_url": report_url,
        "final_report_available": bool(entry.final_report) and "final_report" not in restricted,
        "outcomes": [] if "outcomes" in restricted else list(entry.outcomes or []),
        "archived_at": entry.archived_at.isoformat() if entry.archived_at else None,
    }
