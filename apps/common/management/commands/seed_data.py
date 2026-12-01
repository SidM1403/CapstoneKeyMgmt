"""Idempotent management command to seed default institution, roles, and dev users."""

import os
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import CustomUser
from apps.accounts.roles import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_EXAMINER,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.accounts.services import assign_role, ensure_canonical_roles
from apps.common.models import Institution
from apps.evaluations.models import Rubric
from apps.milestones.models import MilestoneTemplate

DEMO_ACCOUNTS = [
    ("student1", "Aarav", "Sharma", "student1@capstone.local", ROLE_STUDENT, "CSE", "2023CSE001"),
    (
        "supervisor1",
        "Dr. Priya",
        "Deshmukh",
        "supervisor1@capstone.local",
        ROLE_SUPERVISOR,
        "CSE",
        "",
    ),
    (
        "examiner1",
        "Prof. Vikramaditya",
        "Kulkarni",
        "examiner1@capstone.local",
        ROLE_EXAMINER,
        "CSE",
        "",
    ),
    (
        "coordinator1",
        "Dr. Meera",
        "Iyer",
        "coordinator1@capstone.local",
        ROLE_COORDINATOR,
        "CSE",
        "",
    ),
    ("hod1", "Prof. Rajeshwar", "Nair", "hod1@capstone.local", ROLE_HOD, "CSE", ""),
    ("sponsor1", "Ananya", "Krishnan", "sponsor1@industry.example", ROLE_SPONSOR, "", ""),
    (
        "admin1",
        "Siddharth",
        "Verma",
        "admin1@capstone.local",
        ROLE_ADMIN,
        "Administration",
        "",
    ),
]


class Command(BaseCommand):
    help = "Idempotently seeds default Institution, 7 canonical roles, and demo users."

    def add_arguments(self, parser):
        parser.add_argument(
            "--with-demo-users",
            action="store_true",
            default=True,
            help="Create sample user accounts for each of the 7 roles.",
        )
        parser.add_argument(
            "--with-full-demo",
            action="store_true",
            default=False,
            help="Populate rich Indian-named domain records across all workspace sections.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        institution, created = Institution.objects.get_or_create(
            slug="default-university",
            defaults={
                "name": "Default University",
                "domain": "localhost",
                "data_retention_years": 7,
                "is_active": True,
            },
        )
        groups = ensure_canonical_roles()

        self.stdout.write(
            self.style.SUCCESS(
                f"Institution '{institution.name}' ({'created' if created else 'exists'}); "
                f"{len(groups)} roles verified."
            )
        )

        demo_password = os.environ.get("SEED_DEMO_PASSWORD", "CapstoneDev#2026")
        if options["with_demo_users"]:
            created_count = 0
            for (
                username,
                first_name,
                last_name,
                email,
                role_name,
                dept,
                enrollment,
            ) in DEMO_ACCOUNTS:
                user, user_created = CustomUser.objects.get_or_create(
                    username=username,
                    defaults={
                        "first_name": first_name,
                        "last_name": last_name,
                        "email": email,
                        "institution": institution,
                        "department": dept,
                        "enrollment_number": enrollment,
                        "is_external": (role_name == ROLE_SPONSOR),
                        "is_staff": (role_name == ROLE_ADMIN),
                        "is_superuser": (role_name == ROLE_ADMIN),
                    },
                )
                if user_created:
                    user.set_password(demo_password)
                    user.save()
                    created_count += 1
                else:
                    changed_fields = []
                    if not user.first_name and not user.last_name:
                        user.first_name = first_name
                        user.last_name = last_name
                        changed_fields.extend(["first_name", "last_name"])
                    if role_name == ROLE_ADMIN and (not user.is_staff or not user.is_superuser):
                        user.is_staff = True
                        user.is_superuser = True
                        changed_fields.extend(["is_staff", "is_superuser"])
                    if changed_fields:
                        user.save(update_fields=changed_fields)
                if not user.has_role(role_name):
                    assign_role(user=user, role_name=role_name)

            self.stdout.write(
                self.style.SUCCESS(
                    f"Demo accounts verified ({len(DEMO_ACCOUNTS)} total, {created_count} created)."
                )
            )

        seeded_templates = [
            (
                "B.Tech CSE",
                "Standard 4-Phase Capstone Track",
                [
                    {
                        "title": "Synopsis & Architecture Design",
                        "description": "Problem scope, SRS, and system architecture diagram.",
                        "offset_days": 14,
                        "deliverables": [
                            {
                                "title": "Synopsis & SRS Document",
                                "deliverable_type": "document",
                            }
                        ],
                    },
                    {
                        "title": "Mid-Term Prototype & Demo",
                        "description": "Working core implementation and test coverage report.",
                        "offset_days": 45,
                        "deliverables": [
                            {"title": "Prototype Source Archive", "deliverable_type": "code"},
                            {"title": "Mid-Term Slides", "deliverable_type": "presentation"},
                        ],
                    },
                    {
                        "title": "Final Thesis & Release",
                        "description": "Complete report, codebase archive, and benchmark dataset.",
                        "offset_days": 90,
                        "deliverables": [
                            {"title": "Final Project Report", "deliverable_type": "document"},
                            {"title": "Final Release Code", "deliverable_type": "code"},
                        ],
                    },
                ],
            ),
            (
                "M.Tech AI",
                "Research & Experimental Validation Track",
                [
                    {
                        "title": "Literature Survey & Hypothesis",
                        "description": "Baseline reproduction plan and evaluation metrics.",
                        "offset_days": 21,
                        "deliverables": [
                            {"title": "Literature Survey PDF", "deliverable_type": "document"}
                        ],
                    },
                    {
                        "title": "Dataset & Ablation Study",
                        "description": "Curated dataset package and baseline comparison.",
                        "offset_days": 60,
                        "deliverables": [
                            {"title": "Curated Dataset", "deliverable_type": "dataset"},
                            {"title": "Experiment Notebooks", "deliverable_type": "code"},
                        ],
                    },
                ],
            ),
        ]
        for programme, tmpl_name, spec in seeded_templates:
            MilestoneTemplate.objects.get_or_create(
                institution=institution,
                programme=programme,
                name=tmpl_name,
                defaults={"milestones_json": spec, "is_active": True},
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Milestone templates verified ({len(seeded_templates)} programmes)."
            )
        )

        seeded_rubrics = [
            (
                "B.Tech CSE",
                "Standard B.Tech Capstone Rubric",
                [
                    {
                        "key": "problem_formulation",
                        "name": "Problem Formulation & SRS",
                        "description": "Problem clarity, SRS quality, and system design.",
                        "max_score": "25.00",
                        "weight": "0.25",
                    },
                    {
                        "key": "implementation",
                        "name": "Technical Implementation",
                        "description": "Code quality, testing coverage, and scalability.",
                        "max_score": "50.00",
                        "weight": "0.50",
                    },
                    {
                        "key": "viva_defense",
                        "name": "Viva & Documentation",
                        "description": "Presentation clarity and Q&A defense.",
                        "max_score": "25.00",
                        "weight": "0.25",
                    },
                ],
                Decimal("100.00"),
                Decimal("15.00"),
            ),
            (
                "M.Tech AI",
                "M.Tech Research & Experimental Rubric",
                [
                    {
                        "key": "literature_novelty",
                        "name": "Literature Gap & Novelty",
                        "description": "Depth of literature survey and problem novelty.",
                        "max_score": "30.00",
                        "weight": "0.30",
                    },
                    {
                        "key": "methodology_ablation",
                        "name": "Methodology & Ablations",
                        "description": "Experimental rigor, baselines, and reproducibility.",
                        "max_score": "45.00",
                        "weight": "0.45",
                    },
                    {
                        "key": "thesis_defense",
                        "name": "Thesis & Viva Defense",
                        "description": "Publication readiness and oral defense.",
                        "max_score": "25.00",
                        "weight": "0.25",
                    },
                ],
                Decimal("100.00"),
                Decimal("15.00"),
            ),
        ]
        for programme, rubric_name, criteria, total_max, div_thresh in seeded_rubrics:
            Rubric.objects.get_or_create(
                institution=institution,
                programme=programme,
                name=rubric_name,
                defaults={
                    "criteria": criteria,
                    "total_max_score": total_max,
                    "divergence_threshold_pct": div_thresh,
                    "is_active": True,
                },
            )
        self.stdout.write(
            self.style.SUCCESS(f"Evaluation rubrics verified ({len(seeded_rubrics)} programmes).")
        )

        if options["with_full_demo"]:
            from apps.common.demo_seed import seed_full_demo_content

            seed_full_demo_content(institution=institution, demo_password=demo_password)
            self.stdout.write(
                self.style.SUCCESS("Full Indian demo showcase data verified across all sections.")
            )
