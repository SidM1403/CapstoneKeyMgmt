"""Read queries and PostgreSQL full-text / trigram faceted search selectors."""

from django.db import connection
from django.db.models import Q, QuerySet

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR
from apps.common.permissions import user_has_any_role
from apps.problems.models import ProblemStatement


def get_visible_problems_for_user(user) -> QuerySet[ProblemStatement]:
    """Returns problems visible to the user within their institution."""
    if not user or not user.is_authenticated or not getattr(user, "institution_id", None):
        return ProblemStatement.objects.none()

    qs = ProblemStatement.objects.for_institution(user.institution_id).select_related(
        "submitted_by", "sponsor"
    )
    if user_has_any_role(user, (ROLE_COORDINATOR, ROLE_ADMIN)):
        return qs

    return qs.filter(
        Q(status__in=[ProblemStatement.Status.PUBLISHED, ProblemStatement.Status.ALLOCATED])
        | Q(submitted_by=user)
    )


def search_published_problems(
    *,
    institution,
    q: str = "",
    department: str = "",
    skill: str = "",
    is_sponsored: bool | None = None,
    academic_year: str = "",
    include_non_published: bool = False,
) -> QuerySet[ProblemStatement]:
    """Faceted marketplace search using PostgreSQL FTS + trigram ranking when available."""
    qs = ProblemStatement.objects.for_institution(institution).select_related(
        "submitted_by", "sponsor"
    )
    if not include_non_published:
        qs = qs.filter(status=ProblemStatement.Status.PUBLISHED)

    if department:
        qs = qs.filter(department__iexact=department.strip())
    if academic_year:
        qs = qs.filter(academic_year=academic_year.strip())
    if is_sponsored is not None:
        qs = qs.filter(is_sponsored=is_sponsored)

    cleaned_skill = skill.strip()
    if cleaned_skill:
        if connection.vendor == "postgresql":
            qs = qs.filter(
                Q(required_skills__contains=[cleaned_skill]) | Q(tags__contains=[cleaned_skill])
            )
        else:
            matching_ids = [
                p.id
                for p in qs
                if any(
                    cleaned_skill.lower() == s.lower()
                    for s in (p.required_skills or []) + (p.tags or [])
                )
            ]
            qs = qs.filter(id__in=matching_ids)

    query_text = q.strip()
    if query_text:
        if connection.vendor == "postgresql":
            from django.contrib.postgres.search import (
                SearchQuery,
                SearchRank,
                SearchVector,
                TrigramSimilarity,
            )

            vector = SearchVector("title", "description", "department", config="english")
            search_query = SearchQuery(query_text, config="english")
            qs = (
                qs.annotate(
                    rank=SearchRank(vector, search_query),
                    similarity=TrigramSimilarity("title", query_text),
                )
                .filter(Q(rank__gte=0.05) | Q(similarity__gt=0.15))
                .order_by("-rank", "-similarity", "-published_at")
            )
        else:
            terms = [term for term in query_text.split() if term]
            for term in terms:
                qs = qs.filter(
                    Q(title__icontains=term)
                    | Q(description__icontains=term)
                    | Q(department__icontains=term)
                )

    return qs
