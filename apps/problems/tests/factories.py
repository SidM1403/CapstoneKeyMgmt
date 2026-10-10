"""Factories for ProblemStatement marketplace tests."""

import factory

from apps.accounts.roles import ROLE_SUPERVISOR
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.problems.models import ProblemStatement


class ProblemStatementFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProblemStatement

    institution = factory.SubFactory(InstitutionFactory)
    title = factory.Sequence(lambda n: f"Intelligent Capstone Project {n}")
    description = "Design and evaluate a scalable software solution with real telemetry."
    submitted_by = factory.SubFactory(
        UserFactory,
        institution=factory.SelfAttribute("..institution"),
        role=ROLE_SUPERVISOR,
    )
    department = "CSE"
    tags = factory.LazyFunction(lambda: ["AI", "Cloud"])
    required_skills = factory.LazyFunction(lambda: ["Python", "Django"])
    min_team_size = 2
    max_team_size = 4
    academic_year = "2026-2027"
    is_sponsored = False
    status = ProblemStatement.Status.DRAFT
