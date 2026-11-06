"""Read queries for Similarity Review Queue with strict tenant and sponsor isolation."""

from django.db.models import QuerySet

from apps.accounts.models import CustomUser
from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_HOD,
    ROLE_SUPERVISOR,
)
from apps.common.permissions import user_has_any_role
from apps.similarity.models import SimilarityReport
from apps.similarity.permissions import is_external_sponsor


def get_visible_similarity_reports_for_user(
    user: CustomUser,
    *,
    filter_mode: str = "",
) -> QuerySet[SimilarityReport]:
    """Returns similarity reports visible to authorized academic reviewers (never sponsors)."""
    if is_external_sponsor(user) or not getattr(user, "institution_id", None):
        return SimilarityReport.objects.none()

    qs = SimilarityReport.objects.for_institution(user.institution_id).select_related(
        "deliverable_version",
        "deliverable_version__deliverable",
        "deliverable_version__deliverable__milestone",
        "deliverable_version__deliverable__milestone__allocation",
        "deliverable_version__deliverable__milestone__allocation__team",
        "reviewed_by",
    )

    if filter_mode == "flagged":
        qs = qs.filter(is_flagged=True)
    elif filter_mode == "pending":
        qs = qs.filter(is_flagged=True, review_status=SimilarityReport.ReviewStatus.PENDING)
    elif filter_mode == "failed":
        qs = qs.filter(status=SimilarityReport.Status.FAILED)

    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN, ROLE_HOD, ROLE_EXAMINER)):
        return qs
    if user_has_any_role(user, (ROLE_SUPERVISOR,)):
        return qs.filter(deliverable_version__deliverable__milestone__allocation__supervisor=user)
    return SimilarityReport.objects.none()
