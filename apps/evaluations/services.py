"""Business logic for Rubrics, Viva Scheduling, Multi-Examiner Evaluations, and Moderation."""

import uuid
from datetime import UTC, timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.accounts.roles import ROLE_EXAMINER, ROLE_HOD, ROLE_STUDENT, ROLE_SUPERVISOR
from apps.accounts.services import get_institution_coordinators, get_user_in_institution
from apps.allocations.services import (
    get_allocation_dto,
    get_allocation_notification_targets,
    is_user_allocated_supervisor,
    is_user_in_allocated_team,
)
from apps.common.permissions import user_has_any_role
from apps.common.services import create_audit_log, send_notification
from apps.evaluations.models import Evaluation, Moderation, Rubric, VivaSchedule
from apps.evaluations.permissions import (
    COORDINATOR_ADMIN_ROLES,
    EVALUATION_STAFF_ROLES,
    MODERATION_STAFF_ROLES,
    is_examiner_assigned_to_allocation,
    is_external_sponsor,
)


def _to_decimal(value, *, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise ValidationError(f"Invalid numeric value for {field_name}.")
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValidationError(f"Invalid decimal value for {field_name}.") from exc
    if not dec.is_finite():
        raise ValidationError(f"Non-finite decimal value for {field_name}.")
    return dec


def _normalize_criteria(criteria: list[dict]) -> tuple[list[dict], Decimal]:
    if not isinstance(criteria, list) or not criteria:
        raise ValidationError("Rubric must define at least one criterion.")

    seen_keys: set[str] = set()
    normalized: list[dict] = []
    total_max = Decimal("0.00")

    for idx, item in enumerate(criteria):
        if not isinstance(item, dict):
            raise ValidationError(f"Criterion #{idx + 1} must be an object.")
        key = str(item.get("key", "")).strip()
        name = str(item.get("name", "")).strip()
        description = str(item.get("description", "")).strip()
        if not key or not name:
            raise ValidationError(f"Criterion #{idx + 1} requires both 'key' and 'name'.")
        if key in seen_keys:
            raise ValidationError(f"Duplicate criterion key '{key}'.")
        seen_keys.add(key)

        max_score = _to_decimal(item.get("max_score"), field_name=f"{key}.max_score")
        if max_score <= Decimal("0.00"):
            raise ValidationError(f"Criterion '{key}' max_score must be greater than zero.")

        raw_weight = item.get("weight", "1.00")
        weight = _to_decimal(raw_weight, field_name=f"{key}.weight")
        if weight < Decimal("0.00"):
            raise ValidationError(f"Criterion '{key}' weight cannot be negative.")

        total_max += max_score
        normalized.append(
            {
                "key": key,
                "name": name,
                "description": description,
                "max_score": f"{max_score:.2f}",
                "weight": f"{weight:.2f}",
            }
        )

    return normalized, total_max.quantize(Decimal("0.01"))


@transaction.atomic
def create_rubric(
    *,
    actor: CustomUser,
    name: str,
    programme: str,
    criteria: list[dict],
    divergence_threshold_pct: Decimal | str = Decimal("15.00"),
    is_active: bool = True,
    ip_address: str | None = None,
) -> Rubric:
    if is_external_sponsor(actor) or not user_has_any_role(actor, COORDINATOR_ADMIN_ROLES):
        raise PermissionDenied("Only coordinators or administrators may create rubrics.")
    if not actor.institution_id:
        raise ValidationError("Actor must belong to an institution.")

    threshold = _to_decimal(divergence_threshold_pct, field_name="divergence_threshold_pct")
    if threshold <= Decimal("0.00") or threshold > Decimal("100.00"):
        raise ValidationError("Divergence threshold must be between 0.01% and 100.00%.")

    normalized_criteria, total_max = _normalize_criteria(criteria)
    rubric = Rubric.objects.create(
        institution_id=actor.institution_id,
        name=name.strip(),
        programme=programme.strip(),
        criteria=normalized_criteria,
        total_max_score=total_max,
        divergence_threshold_pct=threshold.quantize(Decimal("0.01")),
        is_active=is_active,
    )
    create_audit_log(
        institution=actor.institution,
        actor=actor,
        action="rubric_created",
        target=rubric,
        after={
            "name": rubric.name,
            "programme": rubric.programme,
            "total_max_score": str(rubric.total_max_score),
            "divergence_threshold_pct": str(rubric.divergence_threshold_pct),
        },
        ip_address=ip_address,
    )
    return rubric


@transaction.atomic
def schedule_viva(
    *,
    actor: CustomUser,
    allocation_id: uuid.UUID,
    scheduled_at,
    venue: str,
    examiner_ids: list[uuid.UUID],
    allow_supervisor_coi: bool = False,
    notes: str = "",
    ip_address: str | None = None,
) -> VivaSchedule:
    if is_external_sponsor(actor) or not user_has_any_role(actor, COORDINATOR_ADMIN_ROLES):
        raise PermissionDenied("Only coordinators or administrators may schedule viva sessions.")
    if not actor.institution_id:
        raise ValidationError("Actor must belong to an institution.")

    allocation_dto = get_allocation_dto(
        allocation_id=allocation_id,
        institution_id=actor.institution_id,
    )
    if allocation_dto is None:
        raise ValidationError("Project allocation not found in your institution.")

    if not examiner_ids:
        raise ValidationError("At least one examiner must be assigned to a viva.")

    examiners: list[CustomUser] = []
    for ex_id in examiner_ids:
        examiner = get_user_in_institution(user_id=ex_id, institution_id=actor.institution_id)
        if (
            examiner is None
            or is_external_sponsor(examiner)
            or not examiner.has_role(ROLE_EXAMINER)
        ):
            raise ValidationError(f"User {ex_id} is not an eligible institutional Examiner.")
        if (
            not allow_supervisor_coi
            and allocation_dto.supervisor_id is not None
            and examiner.id == allocation_dto.supervisor_id
        ):
            raise ValidationError(
                "Project supervisor cannot be assigned as an examiner (conflict of interest)."
            )
        if examiner not in examiners:
            examiners.append(examiner)

    viva = VivaSchedule.objects.create(
        institution_id=actor.institution_id,
        allocation_id=allocation_dto.id,
        scheduled_at=scheduled_at,
        venue=venue.strip(),
        notes=notes.strip(),
    )
    viva.examiners.set(examiners)

    create_audit_log(
        institution=actor.institution,
        actor=actor,
        action="viva_scheduled",
        target=viva,
        after={
            "allocation_id": str(allocation_dto.id),
            "scheduled_at": viva.scheduled_at.isoformat(),
            "venue": viva.venue,
            "examiners": [str(u.id) for u in examiners],
        },
        ip_address=ip_address,
    )

    members, supervisor = get_allocation_notification_targets(
        allocation_id=allocation_dto.id,
        institution_id=actor.institution_id,
    )
    recipients = [*examiners, *members]
    if supervisor is not None:
        recipients.append(supervisor)
    send_notification(
        event="viva_scheduled",
        recipients=recipients,
        title=f"Viva Scheduled: {viva.venue}",
        message=(
            f"Viva examination scheduled for {viva.scheduled_at:%Y-%m-%d %H:%M} at {viva.venue}."
        ),
        context={"viva_id": str(viva.id), "allocation_id": str(allocation_dto.id)},
    )
    return viva


def _ics_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def generate_viva_ics(*, viva_id: uuid.UUID, user: CustomUser) -> tuple[str, bytes]:
    if is_external_sponsor(user) or not user.institution_id:
        raise PermissionDenied("External sponsors cannot access viva schedules.")

    viva = (
        VivaSchedule.objects.for_institution(user.institution_id)
        .select_related("allocation", "allocation__team", "allocation__problem_statement")
        .filter(id=viva_id)
        .first()
    )
    if viva is None:
        raise ValidationError("Viva schedule not found in your institution.")

    is_authorized = (
        user_has_any_role(user, MODERATION_STAFF_ROLES)
        or viva.examiners.filter(id=user.id).exists()
        or is_user_allocated_supervisor(allocation_id=viva.allocation_id, user=user)
        or is_user_in_allocated_team(allocation_id=viva.allocation_id, user=user)
    )
    if not is_authorized:
        raise PermissionDenied("You are not authorized to export this viva schedule.")

    start_utc = viva.scheduled_at.astimezone(UTC)
    end_utc = start_utc + timedelta(minutes=45)
    dtstamp = timezone.now().astimezone(UTC)
    team_name = viva.allocation.team.name
    problem_title = viva.allocation.problem_statement.title

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//CapStoneMgmt//VivaScheduler//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:viva-{viva.id}@capstonemgmt.local",
        f"DTSTAMP:{dtstamp:%Y%m%dT%H%M%SZ}",
        f"DTSTART:{start_utc:%Y%m%dT%H%M%SZ}",
        f"DTEND:{end_utc:%Y%m%dT%H%M%SZ}",
        f"SUMMARY:{_ics_escape(f'Capstone Viva: {team_name}')}",
        f"LOCATION:{_ics_escape(viva.venue)}",
        f"DESCRIPTION:{_ics_escape(f'Project: {problem_title}')}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    payload = ("\r\n".join(lines) + "\r\n").encode("utf-8")
    return f"viva-{viva.id}.ics", payload


@transaction.atomic
def check_and_trigger_moderation(
    *,
    allocation_id: uuid.UUID,
    rubric: Rubric,
    institution_id: uuid.UUID,
) -> Moderation | None:
    """Computes divergence across finalized evaluations; triggers Moderation if > threshold."""
    finals = list(
        Evaluation.objects.for_institution(institution_id).filter(
            allocation_id=allocation_id,
            rubric_id=rubric.id,
            is_final=True,
        )
    )
    if len(finals) < 2 or rubric.total_max_score <= Decimal("0.00"):
        return None

    totals = [ev.total_score for ev in finals]
    spread = max(totals) - min(totals)
    divergence_pct = ((spread / rubric.total_max_score) * Decimal("100.00")).quantize(
        Decimal("0.01")
    )

    if divergence_pct <= rubric.divergence_threshold_pct:
        return None

    rule_label = f"divergence_gt_{rubric.divergence_threshold_pct}pct"
    existing = (
        Moderation.objects.select_for_update()
        .filter(
            institution_id=institution_id,
            allocation_id=allocation_id,
            rubric_id=rubric.id,
        )
        .first()
    )
    if existing is None:
        moderation = Moderation.objects.create(
            institution_id=institution_id,
            allocation_id=allocation_id,
            rubric=rubric,
            triggered_by_rule=rule_label,
            divergence_percentage=divergence_pct,
            status=Moderation.Status.PENDING,
        )
    else:
        existing.triggered_by_rule = rule_label
        existing.divergence_percentage = divergence_pct
        if existing.status == Moderation.Status.RESOLVED:
            existing.status = Moderation.Status.PENDING
            existing.resolved_at = None
        existing.save(
            update_fields=[
                "triggered_by_rule",
                "divergence_percentage",
                "status",
                "resolved_at",
                "updated_at",
            ]
        )
        moderation = existing

    coordinators = get_institution_coordinators(institution_id=institution_id)
    send_notification(
        event="moderation_triggered",
        recipients=coordinators,
        title=f"Moderation Required ({divergence_pct}% divergence)",
        message=(
            f"Final examiner scores for allocation {allocation_id} diverged by "
            f"{divergence_pct}% (> {rubric.divergence_threshold_pct}% threshold)."
        ),
        context={"moderation_id": str(moderation.id), "allocation_id": str(allocation_id)},
    )
    return moderation


@transaction.atomic
def submit_evaluation(
    *,
    allocation_id: uuid.UUID,
    examiner: CustomUser,
    rubric_id: uuid.UUID,
    scores_dict: dict,
    comments: str = "",
    is_final: bool = True,
    ip_address: str | None = None,
) -> Evaluation:
    if is_external_sponsor(examiner) or not examiner.has_role(ROLE_EXAMINER):
        raise PermissionDenied("Only assigned Examiners may submit project evaluations.")
    if not examiner.institution_id:
        raise ValidationError("Examiner must belong to an institution.")
    if not is_examiner_assigned_to_allocation(examiner, allocation_id):
        raise PermissionDenied("You are not assigned to examine this project.")

    rubric = Rubric.objects.for_institution(examiner.institution_id).filter(id=rubric_id).first()
    if rubric is None:
        raise ValidationError("Rubric not found in your institution.")

    existing = (
        Evaluation.objects.select_for_update()
        .filter(
            institution_id=examiner.institution_id,
            allocation_id=allocation_id,
            examiner=examiner,
            rubric=rubric,
        )
        .first()
    )
    if existing is not None and existing.is_final:
        raise ValidationError("Finalized evaluation is locked and cannot be modified.")
    if existing is None and not rubric.is_active:
        raise ValidationError("Cannot submit a new evaluation against an inactive rubric.")

    if not isinstance(scores_dict, dict):
        raise ValidationError("Scores payload must be a JSON object mapping criterion keys.")

    expected_keys = {c["key"]: Decimal(str(c["max_score"])) for c in rubric.criteria}
    extra_keys = set(scores_dict.keys()) - set(expected_keys.keys())
    if extra_keys:
        raise ValidationError(f"Unknown rubric criterion keys: {', '.join(sorted(extra_keys))}.")

    parsed_scores: dict[str, str] = {}
    total_score = Decimal("0.00")
    for key, max_score in expected_keys.items():
        if key not in scores_dict:
            raise ValidationError(f"Missing score for rubric criterion '{key}'.")
        val = _to_decimal(scores_dict[key], field_name=key)
        if val < Decimal("0.00") or val > max_score:
            raise ValidationError(
                f"Score for '{key}' ({val}) must be between 0.00 and {max_score}."
            )
        parsed_scores[key] = f"{val.quantize(Decimal('0.01')):.2f}"
        total_score += val

    total_score = total_score.quantize(Decimal("0.01"))
    if existing is None:
        evaluation = Evaluation.objects.create(
            institution_id=examiner.institution_id,
            allocation_id=allocation_id,
            examiner=examiner,
            rubric=rubric,
            scores=parsed_scores,
            total_score=total_score,
            comments=comments.strip(),
            is_final=bool(is_final),
        )
    else:
        existing.scores = parsed_scores
        existing.total_score = total_score
        existing.comments = comments.strip()
        existing.is_final = bool(is_final)
        existing.save(update_fields=["scores", "total_score", "comments", "is_final", "updated_at"])
        evaluation = existing

    create_audit_log(
        institution=examiner.institution,
        actor=examiner,
        action="evaluation_submitted" if evaluation.is_final else "evaluation_draft_saved",
        target=evaluation,
        after={
            "allocation_id": str(allocation_id),
            "rubric_id": str(rubric.id),
            "total_score": str(evaluation.total_score),
            "is_final": evaluation.is_final,
        },
        ip_address=ip_address,
    )

    if evaluation.is_final:
        check_and_trigger_moderation(
            allocation_id=allocation_id,
            rubric=rubric,
            institution_id=examiner.institution_id,
        )

    return evaluation


@transaction.atomic
def resolve_moderation(
    *,
    moderation_id: uuid.UUID,
    moderator: CustomUser,
    moderated_score: Decimal | str,
    resolution: str,
    ip_address: str | None = None,
) -> Moderation:
    if is_external_sponsor(moderator) or not user_has_any_role(moderator, COORDINATOR_ADMIN_ROLES):
        raise PermissionDenied(
            "Only coordinators or administrators may resolve moderation tickets."
        )
    if not moderator.institution_id:
        raise ValidationError("Moderator must belong to an institution.")

    moderation = (
        Moderation.objects.select_for_update()
        .select_related("rubric")
        .filter(id=moderation_id, institution_id=moderator.institution_id)
        .first()
    )
    if moderation is None:
        raise ValidationError("Moderation ticket not found in your institution.")

    score_dec = _to_decimal(moderated_score, field_name="moderated_score")
    if score_dec < Decimal("0.00") or score_dec > moderation.rubric.total_max_score:
        raise ValidationError(
            f"Moderated score must be between 0.00 and {moderation.rubric.total_max_score}."
        )
    clean_resolution = resolution.strip()
    if not clean_resolution:
        raise ValidationError("Resolution justification notes are required.")

    before = {
        "status": moderation.status,
        "moderated_score": str(moderation.moderated_score) if moderation.moderated_score else None,
        "resolution": moderation.resolution,
    }

    moderation.moderator = moderator
    moderation.moderated_score = score_dec.quantize(Decimal("0.01"))
    moderation.resolution = clean_resolution
    moderation.resolved_at = timezone.now()
    moderation.status = Moderation.Status.RESOLVED
    moderation.save(
        update_fields=[
            "moderator",
            "moderated_score",
            "resolution",
            "resolved_at",
            "status",
            "updated_at",
        ]
    )

    create_audit_log(
        institution=moderator.institution,
        actor=moderator,
        action="moderation_resolved",
        target=moderation,
        before=before,
        after={
            "status": moderation.status,
            "moderated_score": str(moderation.moderated_score),
            "resolution": moderation.resolution,
        },
        ip_address=ip_address,
    )
    return moderation


def get_aggregated_evaluation_summary(
    *,
    allocation_id: uuid.UUID,
    institution_id: uuid.UUID,
    user: CustomUser,
) -> dict:
    """Returns evaluation summary strictly gated by the Grading Firewall."""
    if (
        is_external_sponsor(user)
        or not user.institution_id
        or user.institution_id != institution_id
    ):
        raise PermissionDenied("External sponsors cannot access evaluation summaries.")

    if not user_has_any_role(user, (*EVALUATION_STAFF_ROLES, ROLE_SUPERVISOR, ROLE_STUDENT)):
        raise PermissionDenied("Insufficient role to view evaluation summary.")

    is_student = user.has_role(ROLE_STUDENT) and not user_has_any_role(user, EVALUATION_STAFF_ROLES)
    if is_student and not is_user_in_allocated_team(allocation_id=allocation_id, user=user):
        raise PermissionDenied("Students may only view their own team's finalized summary.")
    if (
        user.has_role(ROLE_SUPERVISOR)
        and not user_has_any_role(user, MODERATION_STAFF_ROLES)
        and not is_user_allocated_supervisor(allocation_id=allocation_id, user=user)
    ):
        raise PermissionDenied("Supervisors may only view summaries for allocated projects.")

    finals = list(
        Evaluation.objects.for_institution(institution_id)
        .select_related("rubric", "examiner")
        .filter(allocation_id=allocation_id, is_final=True)
        .order_by("evaluated_at")
    )
    open_moderation = (
        Moderation.objects.for_institution(institution_id)
        .filter(allocation_id=allocation_id)
        .exclude(status=Moderation.Status.RESOLVED)
        .first()
    )
    resolved_moderation = (
        Moderation.objects.for_institution(institution_id)
        .filter(allocation_id=allocation_id, status=Moderation.Status.RESOLVED)
        .order_by("-resolved_at")
        .first()
    )

    if open_moderation is not None:
        return {
            "allocation_id": str(allocation_id),
            "status": "awaiting_moderation",
            "final_score": None,
            "examiner_count": len(finals) if not is_student else None,
            "moderated": False,
        }

    if not finals:
        return {
            "allocation_id": str(allocation_id),
            "status": "pending_examiners",
            "final_score": None,
            "examiner_count": 0 if not is_student else None,
            "moderated": False,
        }

    if resolved_moderation is not None and resolved_moderation.moderated_score is not None:
        final_score = resolved_moderation.moderated_score
        moderated = True
    else:
        mean = sum((ev.total_score for ev in finals), Decimal("0.00")) / Decimal(len(finals))
        final_score = mean.quantize(Decimal("0.01"))
        moderated = False

    summary: dict = {
        "allocation_id": str(allocation_id),
        "status": "finalized",
        "final_score": f"{final_score:.2f}",
        "rubric_name": finals[0].rubric.name,
        "max_score": f"{finals[0].rubric.total_max_score:.2f}",
        "moderated": moderated,
    }
    if not is_student and user_has_any_role(user, (*MODERATION_STAFF_ROLES, ROLE_HOD)):
        summary["examiner_count"] = len(finals)
        summary["individual_scores"] = [
            {
                "evaluation_id": str(ev.id),
                "examiner_id": str(ev.examiner_id),
                "examiner_name": ev.examiner.get_full_name() or ev.examiner.username,
                "total_score": f"{ev.total_score:.2f}",
                "comments": ev.comments,
            }
            for ev in finals
        ]
    return summary
