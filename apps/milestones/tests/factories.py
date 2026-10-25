"""Factories for Milestones and Deliverable tests."""

from datetime import timedelta

import factory
from django.utils import timezone

from apps.accounts.tests.factories import InstitutionFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.milestones.models import Deliverable, Milestone, MilestoneTemplate


class MilestoneTemplateFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MilestoneTemplate

    institution = factory.SubFactory(InstitutionFactory)
    name = factory.Sequence(lambda n: f"Template {n}")
    programme = "B.Tech CSE"
    milestones_json = factory.LazyFunction(
        lambda: [
            {
                "title": "Design Review",
                "description": "Architecture & SRS",
                "offset_days": 14,
                "deliverables": [{"title": "Design PDF", "deliverable_type": "document"}],
            }
        ]
    )
    is_active = True


class MilestoneFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Milestone

    institution = factory.LazyAttribute(lambda obj: obj.allocation.institution)
    allocation = factory.SubFactory(ProjectAllocationFactory)
    title = factory.Sequence(lambda n: f"Milestone {n}")
    description = "Review deliverable progress"
    due_date = factory.LazyFunction(lambda: timezone.localdate() + timedelta(days=14))
    status = Milestone.Status.PENDING


class DeliverableFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Deliverable

    institution = factory.LazyAttribute(lambda obj: obj.milestone.institution)
    milestone = factory.SubFactory(MilestoneFactory)
    title = factory.Sequence(lambda n: f"Deliverable {n}")
    deliverable_type = Deliverable.DeliverableType.DOCUMENT
