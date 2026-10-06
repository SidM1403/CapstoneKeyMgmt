"""Public landing view for the Capstone & Sponsored Project Management Platform."""

from decimal import Decimal

from django.db.models import Sum
from django.views.generic import TemplateView

from apps.archive.models import ShowcasePermission
from apps.archive.selectors import get_public_showcase_queryset
from apps.archive.services import serialize_public_showcase_entry
from apps.problems.models import ProblemStatement
from apps.sponsors.models import Sponsor, SponsorshipAgreement
from apps.teams.models import Team


def _format_inr(amount: Decimal) -> str:
    """Format a Decimal amount with Indian comma grouping (e.g. 2,50,000)."""
    whole = int(amount)
    s = str(whole)
    if len(s) <= 3:
        return s
    last_three = s[-3:]
    rest = s[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    return ",".join(reversed(groups)) + "," + last_three


def build_home_context(institution) -> dict:
    """Gather institution-scoped, redacted showcase and marketplace metrics for home."""
    if institution is None:
        return {
            "institution": None,
            "metrics": {
                "open_problems": 0,
                "active_teams": 0,
                "verified_sponsors": 0,
                "showcase_projects": 0,
                "funding_display": "0",
            },
            "open_problems": [],
            "featured_showcase": [],
            "verified_sponsors": [],
        }

    inst_id = institution.id
    open_qs = (
        ProblemStatement.objects.for_institution(inst_id)
        .filter(status=ProblemStatement.Status.PUBLISHED)
        .select_related("sponsor")
        .order_by("-published_at", "-created_at")
    )
    funding_total = SponsorshipAgreement.objects.for_institution(inst_id).filter(
        status__in=[
            SponsorshipAgreement.Status.ACTIVE,
            SponsorshipAgreement.Status.COMPLETED,
        ]
    ).aggregate(total=Sum("total_amount"))["total"] or Decimal("0.00")

    verified_sponsors_qs = (
        Sponsor.objects.for_institution(inst_id).filter(is_verified=True).order_by("company_name")
    )
    showcase_qs = get_public_showcase_queryset().filter(institution_id=inst_id)

    return {
        "institution": institution,
        "metrics": {
            "open_problems": open_qs.count(),
            "active_teams": Team.objects.for_institution(inst_id).count(),
            "verified_sponsors": verified_sponsors_qs.count(),
            "showcase_projects": (
                ShowcasePermission.objects.for_institution(inst_id).filter(is_public=True).count()
            ),
            "funding_display": _format_inr(funding_total),
        },
        "open_problems": list(open_qs[:4]),
        "featured_showcase": [serialize_public_showcase_entry(entry) for entry in showcase_qs[:2]],
        "verified_sponsors": list(verified_sponsors_qs[:6]),
    }


class HomeView(TemplateView):
    """Editorial, data-backed institutional home page."""

    template_name = "home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(build_home_context(getattr(self.request, "institution", None)))
        return context
