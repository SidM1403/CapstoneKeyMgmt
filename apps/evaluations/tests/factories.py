"""Factories for Evaluation, Rubric, Viva, and Moderation testing."""

from datetime import timedelta
from decimal import Decimal

import factory
from django.utils import timezone

from apps.accounts.tests.factories import InstitutionFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.evaluations.models import Rubric, VivaSchedule


class RubricFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Rubric

    institution = factory.SubFactory(InstitutionFactory)
    name = factory.Sequence(lambda n: f"Capstone Rubric {n}")
    programme = "B.Tech CSE"
    criteria = factory.LazyFunction(
        lambda: [
            {
                "key": "design",
                "name": "Architecture & Design",
                "description": "System modularity",
                "max_score": "40.00",
                "weight": "0.40",
            },
            {
                "key": "impl",
                "name": "Implementation & Tests",
                "description": "Working code & tests",
                "max_score": "60.00",
                "weight": "0.60",
            },
        ]
    )
    total_max_score = Decimal("100.00")
    divergence_threshold_pct = Decimal("15.00")
    is_active = True


class VivaScheduleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = VivaSchedule
        skip_postgeneration_save = True

    institution = factory.LazyAttribute(lambda obj: obj.allocation.institution)
    allocation = factory.SubFactory(ProjectAllocationFactory)
    scheduled_at = factory.LazyFunction(lambda: timezone.now() + timedelta(days=3))
    venue = "Engineering Hall 204"
    status = VivaSchedule.Status.SCHEDULED

    @factory.post_generation
    def examiners(self, create, extracted, **kwargs):
        if create and extracted:
            self.examiners.set(extracted)
