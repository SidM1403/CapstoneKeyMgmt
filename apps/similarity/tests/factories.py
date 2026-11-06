"""Factories for Originality & Similarity testing."""

from decimal import Decimal

import factory

from apps.similarity.models import SimilarityReport


class SimilarityReportFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = SimilarityReport

    institution = factory.LazyAttribute(lambda obj: obj.deliverable_version.institution)
    tool_used = SimilarityReport.ToolUsed.BUILTIN_TEXT
    status = SimilarityReport.Status.QUEUED
    threshold_used = Decimal("25.00")
    review_status = SimilarityReport.ReviewStatus.PENDING
