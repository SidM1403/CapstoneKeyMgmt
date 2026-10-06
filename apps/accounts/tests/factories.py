"""Factories for accounts and common models."""

import factory

from apps.accounts.models import CustomUser
from apps.accounts.services import assign_role
from apps.common.models import Institution


class InstitutionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Institution

    name = factory.Sequence(lambda n: f"University {n}")
    slug = factory.Sequence(lambda n: f"university-{n}")
    domain = factory.Sequence(lambda n: f"uni{n}.local")
    is_active = True


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CustomUser
        skip_postgeneration_save = True

    institution = factory.SubFactory(InstitutionFactory)
    username = factory.Sequence(lambda n: f"user_{n}")
    email = factory.LazyAttribute(lambda obj: f"{obj.username}@capstone.local")
    department = "CSE"

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        raw = extracted or "StrongTestPass#123"
        self.set_password(raw)
        if create:
            self.save()

    @factory.post_generation
    def role(self, create, extracted, **kwargs):
        if create and extracted:
            assign_role(user=self, role_name=extracted)
