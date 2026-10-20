"""Factories for Fair Allocation Engine tests."""

import factory

from apps.accounts.roles import ROLE_SUPERVISOR
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.allocations.models import ProjectAllocation, TeamPreference
from apps.problems.models import ProblemStatement
from apps.problems.tests.factories import ProblemStatementFactory
from apps.teams.tests.factories import TeamFactory


class TeamPreferenceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TeamPreference

    institution = factory.SubFactory(InstitutionFactory)
    team = factory.SubFactory(TeamFactory, institution=factory.SelfAttribute("..institution"))
    problem_statement = factory.SubFactory(
        ProblemStatementFactory,
        institution=factory.SelfAttribute("..institution"),
        status=ProblemStatement.Status.PUBLISHED,
    )
    rank = factory.Sequence(lambda n: n + 1)


class ProjectAllocationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProjectAllocation

    institution = factory.SubFactory(InstitutionFactory)
    team = factory.SubFactory(TeamFactory, institution=factory.SelfAttribute("..institution"))
    problem_statement = factory.SubFactory(
        ProblemStatementFactory,
        institution=factory.SelfAttribute("..institution"),
        status=ProblemStatement.Status.ALLOCATED,
    )
    supervisor = factory.SubFactory(
        UserFactory,
        institution=factory.SelfAttribute("..institution"),
        role=ROLE_SUPERVISOR,
    )
    academic_year = "2026-2027"
    match_score = 1050.0
    status = ProjectAllocation.Status.ACTIVE
