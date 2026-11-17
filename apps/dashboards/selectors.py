"""SQL aggregation selectors for Department Progress, Supervisor Load, Variance, and Outcomes."""

from decimal import Decimal

from django.db.models import Avg, Case, Count, IntegerField, Max, Min, Q, StdDev, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.accounts.roles import ROLE_SUPERVISOR
from apps.allocations.models import ProjectAllocation
from apps.archive.models import ArchiveEntry
from apps.evaluations.models import Evaluation
from apps.milestones.models import Milestone
from apps.similarity.models import SimilarityReport
from apps.sponsors.models import PaymentMilestone, Sponsor
from apps.supervision.models import MeetingLog


def get_department_progress_metrics(*, institution_id) -> dict:
    dept_rows = list(
        ProjectAllocation.objects.for_institution(institution_id)
        .values("problem_statement__department")
        .annotate(
            project_count=Count("id", distinct=True),
        )
        .order_by("problem_statement__department")
    )
    milestone_stats = Milestone.objects.for_institution(institution_id).aggregate(
        total=Count("id"),
        completed=Sum(
            Case(When(status=Milestone.Status.APPROVED, then=1), default=0),
            output_field=IntegerField(),
        ),
        overdue=Sum(
            Case(When(status=Milestone.Status.OVERDUE, then=1), default=0),
            output_field=IntegerField(),
        ),
    )
    total_ms = milestone_stats["total"] or 0
    completed_ms = milestone_stats["completed"] or 0
    overdue_ms = milestone_stats["overdue"] or 0
    completion_rate = round((completed_ms / total_ms) * 100.0, 2) if total_ms else 0.0

    per_dept_ms = {
        row["allocation__problem_statement__department"]: row
        for row in Milestone.objects.for_institution(institution_id)
        .values("allocation__problem_statement__department")
        .annotate(
            total_ms=Count("id"),
            completed_ms=Sum(
                Case(When(status=Milestone.Status.APPROVED, then=1), default=0),
                output_field=IntegerField(),
            ),
            overdue_ms=Sum(
                Case(When(status=Milestone.Status.OVERDUE, then=1), default=0),
                output_field=IntegerField(),
            ),
        )
    }

    departments = []
    for r in dept_rows:
        dept_name = r["problem_statement__department"] or "Unassigned"
        ms_info = per_dept_ms.get(r["problem_statement__department"], {})
        d_total = ms_info.get("total_ms") or 0
        d_done = ms_info.get("completed_ms") or 0
        departments.append(
            {
                "department": dept_name,
                "project_count": r["project_count"],
                "total_milestones": d_total,
                "completed_milestones": d_done,
                "overdue_milestones": ms_info.get("overdue_ms") or 0,
                "completion_rate_pct": round((d_done / d_total) * 100.0, 2) if d_total else 0.0,
            }
        )

    return {
        "total_projects": sum(d["project_count"] for d in departments),
        "total_milestones": total_ms,
        "completed_milestones": completed_ms,
        "overdue_milestones": overdue_ms,
        "completion_rate_pct": completion_rate,
        "departments": departments,
    }


def get_supervisor_load_metrics(*, institution_id) -> list[dict]:
    sup_rows = list(
        CustomUser.objects.filter(
            institution_id=institution_id,
            is_active=True,
            groups__name=ROLE_SUPERVISOR,
        )
        .annotate(
            active_projects=Count(
                "supervised_allocations",
                filter=Q(
                    supervised_allocations__institution_id=institution_id,
                    supervised_allocations__status=ProjectAllocation.Status.ACTIVE,
                ),
                distinct=True,
            ),
        )
        .order_by("username")
    )
    meeting_counts = {
        row["allocation__supervisor_id"]: row["meeting_count"]
        for row in MeetingLog.objects.for_institution(institution_id)
        .values("allocation__supervisor_id")
        .annotate(meeting_count=Count("id"))
    }
    return [
        {
            "supervisor_id": str(sup.id),
            "username": sup.username,
            "full_name": sup.get_full_name() or sup.username,
            "department": sup.department,
            "active_projects": sup.active_projects,
            "max_slots": sup.max_supervision_slots,
            "meeting_count": meeting_counts.get(sup.id, 0),
        }
        for sup in sup_rows
    ]


def get_examiner_variance_metrics(*, institution_id) -> dict:
    """Strictly access-restricted SQL variance analytics across finalized evaluations."""
    base_qs = Evaluation.objects.for_institution(institution_id).filter(is_final=True)
    overall = base_qs.aggregate(
        total_evals=Count("id"),
        overall_mean=Avg("total_score"),
        overall_stddev=StdDev("total_score"),
    )
    overall_mean = (
        Decimal(str(overall["overall_mean"])).quantize(Decimal("0.01"))
        if overall["overall_mean"] is not None
        else Decimal("0.00")
    )
    overall_stddev = (
        Decimal(str(overall["overall_stddev"])).quantize(Decimal("0.01"))
        if overall["overall_stddev"] is not None
        else Decimal("0.00")
    )

    per_examiner_rows = list(
        base_qs.values(
            "examiner_id", "examiner__username", "examiner__first_name", "examiner__last_name"
        )
        .annotate(
            evaluation_count=Count("id"),
            mean_score=Avg("total_score"),
            min_score=Min("total_score"),
            max_score=Max("total_score"),
            score_stddev=StdDev("total_score"),
        )
        .order_by("examiner__username")
    )

    examiners = []
    for row in per_examiner_rows:
        mean_dec = Decimal(str(row["mean_score"])).quantize(Decimal("0.01"))
        stddev_dec = (
            Decimal(str(row["score_stddev"])).quantize(Decimal("0.01"))
            if row["score_stddev"] is not None
            else Decimal("0.00")
        )
        full = f"{row['examiner__first_name']} {row['examiner__last_name']}".strip()
        examiners.append(
            {
                "examiner_id": str(row["examiner_id"]),
                "examiner_name": full or row["examiner__username"],
                "evaluation_count": row["evaluation_count"],
                "mean_score": f"{mean_dec:.2f}",
                "min_score": f"{Decimal(str(row['min_score'])):.2f}",
                "max_score": f"{Decimal(str(row['max_score'])):.2f}",
                "stddev": f"{stddev_dec:.2f}",
                "deviation_from_overall_mean": f"{(mean_dec - overall_mean):.2f}",
            }
        )

    return {
        "total_final_evaluations": overall["total_evals"] or 0,
        "overall_mean_score": f"{overall_mean:.2f}",
        "overall_stddev": f"{overall_stddev:.2f}",
        "examiners": examiners,
    }


def get_similarity_metrics(*, institution_id) -> dict:
    agg = SimilarityReport.objects.for_institution(institution_id).aggregate(
        total=Count("id"),
        completed=Sum(
            Case(When(status=SimilarityReport.Status.COMPLETED, then=1), default=0),
            output_field=IntegerField(),
        ),
        flagged=Sum(
            Case(When(is_flagged=True, then=1), default=0),
            output_field=IntegerField(),
        ),
        failed=Sum(
            Case(When(status=SimilarityReport.Status.FAILED, then=1), default=0),
            output_field=IntegerField(),
        ),
        confirmed=Sum(
            Case(
                When(review_status=SimilarityReport.ReviewStatus.CONFIRMED_PLAGIARISM, then=1),
                default=0,
            ),
            output_field=IntegerField(),
        ),
    )
    total = agg["total"] or 0
    flagged = agg["flagged"] or 0
    return {
        "total_reports": total,
        "completed_reports": agg["completed"] or 0,
        "flagged_reports": flagged,
        "failed_reports": agg["failed"] or 0,
        "confirmed_plagiarism": agg["confirmed"] or 0,
        "flagged_rate_pct": round((flagged / total) * 100.0, 2) if total else 0.0,
    }


def get_sponsor_financial_metrics(*, institution_id, sponsor_id=None) -> dict:
    """Sponsorship participation & Decimal payment status (never joins evaluation tables)."""
    sponsor_qs = Sponsor.objects.for_institution(institution_id)
    if sponsor_id is not None:
        sponsor_qs = sponsor_qs.filter(id=sponsor_id)

    sponsor_counts = sponsor_qs.annotate(problem_count=Count("problem_statements")).aggregate(
        total_sponsors=Count("id"),
        verified_sponsors=Sum(
            Case(When(is_verified=True, then=1), default=0),
            output_field=IntegerField(),
        ),
        repeat_sponsors=Sum(
            Case(When(problem_count__gte=2, then=1), default=0),
            output_field=IntegerField(),
        ),
    )

    pm_qs = PaymentMilestone.objects.for_institution(institution_id)
    if sponsor_id is not None:
        pm_qs = pm_qs.filter(agreement__sponsor_id=sponsor_id)

    today = timezone.localdate()
    pm_agg = pm_qs.aggregate(
        total_amount=Coalesce(Sum("amount"), Value(Decimal("0.00"))),
        paid_amount=Coalesce(
            Sum("amount", filter=Q(paid_at__isnull=False)),
            Value(Decimal("0.00")),
        ),
        pending_amount=Coalesce(
            Sum("amount", filter=Q(paid_at__isnull=True, due_date__gte=today)),
            Value(Decimal("0.00")),
        ),
        overdue_amount=Coalesce(
            Sum("amount", filter=Q(paid_at__isnull=True, due_date__lt=today)),
            Value(Decimal("0.00")),
        ),
    )
    return {
        "total_sponsors": sponsor_counts["total_sponsors"] or 0,
        "verified_sponsors": sponsor_counts["verified_sponsors"] or 0,
        "repeat_sponsors": sponsor_counts["repeat_sponsors"] or 0,
        "total_committed_amount": f"{pm_agg['total_amount']:.2f}",
        "paid_amount": f"{pm_agg['paid_amount']:.2f}",
        "pending_amount": f"{pm_agg['pending_amount']:.2f}",
        "overdue_amount": f"{pm_agg['overdue_amount']:.2f}",
    }


def get_project_outcomes_metrics(*, institution_id) -> dict:
    entries = ArchiveEntry.objects.for_institution(institution_id).select_related(
        "showcase_permission"
    )
    counts = {"publication": 0, "patent": 0, "product": 0, "startup": 0}
    total_archived = 0
    public_count = 0
    for entry in entries:
        total_archived += 1
        perm = getattr(entry, "showcase_permission", None)
        if perm and perm.is_public:
            public_count += 1
        for o in entry.outcomes or []:
            otype = str(o.get("type", "")).lower()
            if otype in counts:
                counts[otype] += 1
    return {
        "total_archived": total_archived,
        "public_showcase_count": public_count,
        "outcomes_by_type": counts,
    }
