"""Search & showcase query selectors with PostgreSQL full-text search & SQLite fallback."""

from django.db import connection
from django.db.models import Q, QuerySet

from apps.archive.models import ArchiveEntry


def _apply_search_filter(qs: QuerySet[ArchiveEntry], query: str) -> QuerySet[ArchiveEntry]:
    cleaned = query.strip()
    if not cleaned:
        return qs

    if connection.vendor == "postgresql":
        from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector

        vector = SearchVector("abstract", weight="A") + SearchVector("search_blob", weight="B")
        sq = SearchQuery(cleaned)
        return (
            qs.annotate(search=vector, rank=SearchRank(vector, sq))
            .filter(search=sq)
            .order_by("-rank", "-archived_at")
        )

    for token in cleaned.split():
        qs = qs.filter(Q(abstract__icontains=token) | Q(search_blob__icontains=token))
    return qs.order_by("-archived_at")


def get_institutional_archive_queryset(
    *, institution_id, query: str = "", department: str = ""
) -> QuerySet[ArchiveEntry]:
    qs = (
        ArchiveEntry.objects.for_institution(institution_id)
        .select_related(
            "allocation",
            "allocation__team",
            "allocation__problem_statement",
            "allocation__problem_statement__sponsor",
            "showcase_permission",
        )
        .order_by("-archived_at")
    )
    if department:
        qs = qs.filter(allocation__problem_statement__department__iexact=department.strip())
    return _apply_search_filter(qs, query)


def get_public_showcase_queryset(
    *, query: str = "", department: str = ""
) -> QuerySet[ArchiveEntry]:
    """Strictly serves ONLY ShowcasePermission.is_public=True entries across institutions."""
    qs = (
        ArchiveEntry.objects.select_related(
            "allocation",
            "allocation__team",
            "allocation__problem_statement",
            "allocation__problem_statement__sponsor",
            "showcase_permission",
        )
        .filter(showcase_permission__is_public=True)
        .order_by("-archived_at")
    )
    if department:
        qs = qs.filter(allocation__problem_statement__department__iexact=department.strip())
    return _apply_search_filter(qs, query)
