"""Factories for Team Formation tests."""

import factory

from apps.accounts.roles import ROLE_STUDENT
from apps.accounts.tests.factories import InstitutionFactory, UserFactory
from apps.teams.models import Team, TeamMember


class TeamFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Team

    institution = factory.SubFactory(InstitutionFactory)
    name = factory.Sequence(lambda n: f"Capstone Team {n}")
    academic_year = "2026-2027"
    leader = factory.SubFactory(
        UserFactory,
        institution=factory.SelfAttribute("..institution"),
        role=ROLE_STUDENT,
        department="CSE",
    )
    status = Team.Status.FORMING
    is_cross_department = False

    @factory.post_generation
    def add_leader_membership(self, create, extracted, **kwargs):
        if create:
            TeamMember.objects.get_or_create(
                institution=self.institution,
                team=self,
                student=self.leader,
                defaults={
                    "role_in_team": TeamMember.RoleInTeam.LEADER,
                    "academic_year": self.academic_year,
                    "is_active": True,
                },
            )
