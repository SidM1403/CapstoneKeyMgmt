"""Factories for Institutional Archive & Public Showcase testing."""

import factory

from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.archive.models import ArchiveEntry, ShowcasePermission


class ArchiveEntryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ArchiveEntry

    institution = factory.LazyAttribute(lambda obj: obj.allocation.institution)
    allocation = factory.SubFactory(ProjectAllocationFactory)
    abstract = "Automated capstone edge-inference benchmark platform built in Django and PyTorch."
    keywords = factory.LazyFunction(lambda: ["ai", "edge", "django"])
    outcomes = factory.LazyFunction(
        lambda: [{"type": "publication", "title": "IEEE Edge Benchmark", "url": "", "year": 2026}]
    )


class ShowcasePermissionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ShowcasePermission

    institution = factory.LazyAttribute(lambda obj: obj.archive_entry.institution)
    archive_entry = factory.SubFactory(ArchiveEntryFactory)
    is_public = False
    restricted_fields = factory.LazyFunction(list)
