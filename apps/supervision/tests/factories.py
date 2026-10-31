"""Factories for Supervision Meeting Logs and Repository Links."""

from datetime import timedelta

import factory
from django.utils import timezone

from apps.accounts.roles import ROLE_STUDENT
from apps.accounts.tests.factories import UserFactory
from apps.allocations.tests.factories import ProjectAllocationFactory
from apps.supervision.models import MeetingLog, ProjectRepositoryLink


class MeetingLogFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MeetingLog

    institution = factory.LazyAttribute(lambda obj: obj.allocation.institution)
    allocation = factory.SubFactory(ProjectAllocationFactory)
    created_by = factory.SubFactory(
        UserFactory,
        institution=factory.SelfAttribute("..institution"),
        role=ROLE_STUDENT,
    )
    scheduled_at = factory.LazyFunction(lambda: timezone.now() + timedelta(days=2))
    agenda = "Sprint 1 Architecture Check-In"
    status = MeetingLog.Status.SCHEDULED


class ProjectRepositoryLinkFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProjectRepositoryLink

    institution = factory.LazyAttribute(lambda obj: obj.allocation.institution)
    allocation = factory.SubFactory(ProjectAllocationFactory)
    provider = ProjectRepositoryLink.Provider.GITHUB
    repo_url = "https://github.com/capstone-org/team-repo"
