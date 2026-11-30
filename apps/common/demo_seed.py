"""Rich Indian-domain demo dataset across every CapStoneMgmt module for interactive exploration."""

from __future__ import annotations

import hashlib
from datetime import date, timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.accounts.roles import (
    ROLE_EXAMINER,
    ROLE_SPONSOR,
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
)
from apps.accounts.services import assign_role
from apps.allocations.models import ProjectAllocation, TeamPreference
from apps.archive.cache import invalidate_showcase_cache
from apps.archive.models import ArchiveEntry, ShowcasePermission
from apps.common.models import ConsentRecord, Institution, Notification
from apps.evaluations.models import Evaluation, Moderation, Rubric, VivaSchedule
from apps.milestones.models import Deliverable, DeliverableVersion, Milestone
from apps.problems.models import ProblemStatement
from apps.similarity.models import SimilarityReport
from apps.sponsors.models import PaymentMilestone, Sponsor, SponsorshipAgreement
from apps.supervision.models import MeetingLog, ProjectRepositoryLink
from apps.teams.models import Team, TeamInvitation, TeamMember

EXTRA_USERS = [
    ("diya.patel", "Diya", "Patel", "diya.patel@capstone.local", ROLE_STUDENT, "CSE", "2023CSE014"),
    (
        "kabir.malhotra",
        "Kabir",
        "Malhotra",
        "kabir.malhotra@capstone.local",
        ROLE_STUDENT,
        "CSE",
        "2023CSE022",
    ),
    (
        "rohan.gupta",
        "Rohan",
        "Gupta",
        "rohan.gupta@capstone.local",
        ROLE_STUDENT,
        "CSE",
        "2023CSE031",
    ),
    (
        "ishita.banerjee",
        "Ishita",
        "Banerjee",
        "ishita.banerjee@capstone.local",
        ROLE_STUDENT,
        "ECE",
        "2023ECE009",
    ),
    (
        "neha.joshi",
        "Neha",
        "Joshi",
        "neha.joshi@capstone.local",
        ROLE_STUDENT,
        "CSE",
        "2023CSE045",
    ),
    (
        "arjun.reddy",
        "Arjun",
        "Reddy",
        "arjun.reddy@capstone.local",
        ROLE_STUDENT,
        "CSE",
        "2023CSE048",
    ),
    (
        "examiner2",
        "Kavita",
        "Subramanian",
        "kavita.subramanian@capstone.local",
        ROLE_EXAMINER,
        "CSE",
        "",
    ),
    (
        "sponsor2",
        "Vikramaditya",
        "Mehta",
        "vikram.mehta@nirmaanmed.in",
        ROLE_SPONSOR,
        "",
        "",
    ),
    (
        "sponsor3",
        "Suresh",
        "Kulkarni",
        "suresh.kulkarni@kavericleangrid.in",
        ROLE_SPONSOR,
        "",
        "",
    ),
    (
        "supervisor2",
        "Dr. Rajesh",
        "Nair",
        "rajesh.nair@capstone.local",
        ROLE_SUPERVISOR,
        "ECE",
        "",
    ),
    (
        "tanvi.sharma",
        "Tanvi",
        "Sharma",
        "tanvi.sharma@capstone.local",
        ROLE_STUDENT,
        "CSE",
        "2022CSE011",
    ),
    (
        "vivek.patel",
        "Vivek",
        "Patel",
        "vivek.patel@capstone.local",
        ROLE_STUDENT,
        "ECE",
        "2022ECE019",
    ),
    (
        "ananya.nair",
        "Ananya",
        "Nair",
        "ananya.nair@capstone.local",
        ROLE_STUDENT,
        "IT",
        "2022IT007",
    ),
    (
        "devansh.verma",
        "Devansh",
        "Verma",
        "devansh.verma@capstone.local",
        ROLE_STUDENT,
        "CSE",
        "2022CSE034",
    ),
]


def _make_sample_pdf(filename: str, title_line: str) -> ContentFile:
    body = f"CapStoneMgmt Sample Document: {title_line}".encode()
    payload = (
        b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"
        b"2 0 obj << /Length "
        + str(len(body) + 12).encode("ascii")
        + b" >> stream\nBT ("
        + body
        + b") Tj ET\nendstream\n%%EOF\n"
    )
    return ContentFile(payload, name=filename)


def _get_or_create_extra_users(
    institution: Institution, demo_password: str
) -> dict[str, CustomUser]:
    users = {u.username: u for u in CustomUser.objects.filter(institution=institution)}
    for username, first_name, last_name, email, role_name, dept, enrollment in EXTRA_USERS:
        user, created = CustomUser.objects.get_or_create(
            username=username,
            defaults={
                "first_name": first_name,
                "last_name": last_name,
                "email": email,
                "institution": institution,
                "department": dept,
                "enrollment_number": enrollment,
                "is_external": (role_name == ROLE_SPONSOR),
            },
        )
        if created:
            user.set_password(demo_password)
            user.save()
        if not user.has_role(role_name):
            assign_role(user=user, role_name=role_name)
        users[username] = user
    return users


def _seed_sponsors_and_problems(
    institution: Institution, users: dict[str, CustomUser]
) -> dict[str, ProblemStatement]:
    now = timezone.now()
    today = date.today()
    sponsor1, _ = Sponsor.objects.get_or_create(
        institution=institution,
        contact_person=users["sponsor1"],
        defaults={
            "company_name": "Bharat AgriTech Solutions Pvt. Ltd.",
            "industry": "Precision Agriculture & Agri-AI",
            "website": "https://bharatagritech.example.in",
            "tax_or_registration_id": "27AABCB1234D1Z5",
            "is_verified": True,
            "verified_by": users["coordinator1"],
            "verified_at": now - timedelta(days=20),
        },
    )
    sponsor2, _ = Sponsor.objects.update_or_create(
        institution=institution,
        contact_person=users["sponsor2"],
        defaults={
            "company_name": "Nirmaan MedTech Innovations LLP",
            "industry": "Rural Healthcare Diagnostics",
            "website": "https://nirmaanmed.example.in",
            "tax_or_registration_id": "29AAACN9876M1Z2",
            "is_verified": True,
            "verified_by": users["coordinator1"],
            "verified_at": now - timedelta(days=15),
        },
    )
    sponsor3, _ = Sponsor.objects.update_or_create(
        institution=institution,
        contact_person=users["sponsor3"],
        defaults={
            "company_name": "Kaveri CleanGrid Systems Pvt. Ltd.",
            "industry": "Water Telemetry & Renewable Microgrids",
            "website": "https://kavericleangrid.example.in",
            "tax_or_registration_id": "33AAACK4512P1Z8",
            "is_verified": True,
            "verified_by": users["coordinator1"],
            "verified_at": now - timedelta(days=18),
        },
    )

    specs = [
        (
            "crop_advisory",
            {
                "title": "KrishiMitra: Multilingual Crop Disease Advisory for Smallholder Farmers",
                "description": (
                    "Offline-capable vision & voice advisory app diagnosing wheat, paddy, "
                    "and cotton leaf diseases in Hindi, Punjabi, and Marathi."
                ),
                "submitted_by": users["sponsor1"],
                "sponsor": sponsor1,
                "status": ProblemStatement.Status.ALLOCATED,
                "department": "CSE",
                "tags": ["AgriTech", "Computer Vision", "Indic NLP"],
                "required_skills": ["Python", "PyTorch", "Django", "Edge AI"],
                "min_team_size": 2,
                "max_team_size": 4,
                "academic_year": "2026-27",
                "is_sponsored": True,
                "published_at": now - timedelta(days=18),
            },
        ),
        (
            "metro_feeder",
            {
                "title": "Smart Metro Feeder E-Rickshaw Demand & Battery-Swap Optimizer",
                "description": (
                    "Predict peak last-mile passenger demand around metro stations in Jaipur "
                    "and Indore and optimize Swappable Battery kiosk inventory."
                ),
                "submitted_by": users["supervisor1"],
                "sponsor": None,
                "status": ProblemStatement.Status.ALLOCATED,
                "department": "CSE",
                "tags": ["Smart Mobility", "EV", "Operations Research"],
                "required_skills": ["Python", "PostgreSQL", "SciPy", "Time Series"],
                "min_team_size": 2,
                "max_team_size": 4,
                "academic_year": "2026-27",
                "is_sponsored": False,
                "published_at": now - timedelta(days=30),
            },
        ),
        (
            "upi_guard",
            {
                "title": "UPI Micro-Merchant Offline Fraud & Phishing Voice Alert Assistant",
                "description": (
                    "Real-time SMS/notification spoofing detector with spoken confirmation "
                    "alerts in regional languages for kirana shopkeepers."
                ),
                "submitted_by": users["supervisor1"],
                "sponsor": None,
                "status": ProblemStatement.Status.PUBLISHED,
                "department": "CSE",
                "tags": ["FinTech", "Security", "Speech"],
                "required_skills": ["Python", "Android", "NLP", "REST API"],
                "min_team_size": 2,
                "max_team_size": 4,
                "academic_year": "2026-27",
                "is_sponsored": False,
                "published_at": now - timedelta(days=5),
            },
        ),
        (
            "solar_microgrid",
            {
                "title": "Solar Microgrid Predictive Load Shedding & Smart Meter Analytics",
                "description": (
                    "Forecast village rooftop solar generation and schedule irrigation pump "
                    "loads fairly without transformer overload."
                ),
                "submitted_by": users["supervisor1"],
                "sponsor": None,
                "status": ProblemStatement.Status.PUBLISHED,
                "department": "ECE",
                "tags": ["CleanTech", "IoT", "Smart Grid"],
                "required_skills": ["MQTT", "Python", "Embedded C", "Forecasting"],
                "min_team_size": 2,
                "max_team_size": 4,
                "academic_year": "2026-27",
                "is_sponsored": False,
                "published_at": now - timedelta(days=4),
            },
        ),
        (
            "zk_credentials",
            {
                "title": "Zero-Knowledge Academic Transcript & Degree Verification Ledger",
                "description": (
                    "Privacy-preserving verifiable credential wallet allowing graduates to "
                    "prove GPA and capstone outcomes to employers without exposing PII."
                ),
                "submitted_by": users["supervisor1"],
                "sponsor": None,
                "status": ProblemStatement.Status.PUBLISHED,
                "department": "CSE",
                "tags": ["Cryptography", "Security", "Web3"],
                "required_skills": ["Python", "Cryptography", "Django", "React"],
                "min_team_size": 2,
                "max_team_size": 4,
                "academic_year": "2026-27",
                "is_sponsored": False,
                "published_at": now - timedelta(days=3),
            },
        ),
        (
            "med_triage_ai",
            {
                "title": "Edge-AI Chest X-Ray Screening & TB Triage Assistant for Clinics",
                "description": (
                    "Lightweight quantized vision model running on clinic laptops to flag "
                    "high-risk pulmonary scans in rural health centers."
                ),
                "submitted_by": users["sponsor2"],
                "sponsor": sponsor2,
                "status": ProblemStatement.Status.PUBLISHED,
                "department": "CSE",
                "tags": ["HealthTech", "Medical AI", "Quantization"],
                "required_skills": ["PyTorch", "ONNX", "Python", "FastAPI"],
                "min_team_size": 3,
                "max_team_size": 4,
                "academic_year": "2026-27",
                "is_sponsored": True,
                "published_at": now - timedelta(days=2),
            },
        ),
        (
            "campus_bus_eta",
            {
                "title": "Campus Shuttle Telemetry & Real-Time Crowd Occupancy Forecaster",
                "description": (
                    "Predict morning peak queue buildup across university shuttle stops using "
                    "GPS telemetry and student timetable schedules."
                ),
                "submitted_by": users["supervisor1"],
                "sponsor": None,
                "status": ProblemStatement.Status.PUBLISHED,
                "department": "IT",
                "tags": ["Smart Campus", "Time Series", "Telemetry"],
                "required_skills": ["Python", "PostgreSQL", "Leaflet", "Django"],
                "min_team_size": 2,
                "max_team_size": 4,
                "academic_year": "2026-27",
                "is_sponsored": False,
                "published_at": now - timedelta(days=2),
            },
        ),
        (
            "autonomous_drone",
            {
                "title": "Autonomous Greenhouse Drone Thermal Stress & Pest Mapper",
                "description": (
                    "Onboard optical-flow drone flight planner for polyhouse crop monitoring "
                    "and early fungal hotspot localization."
                ),
                "submitted_by": users["sponsor1"],
                "sponsor": sponsor1,
                "status": ProblemStatement.Status.PUBLISHED,
                "department": "ECE",
                "tags": ["Robotics", "Drones", "AgriTech"],
                "required_skills": ["ROS2", "C++", "OpenCV", "Python"],
                "min_team_size": 3,
                "max_team_size": 4,
                "academic_year": "2026-27",
                "is_sponsored": True,
                "published_at": now - timedelta(days=1),
            },
        ),
        (
            "smart_water_iot",
            {
                "title": "Smart Canal IoT Flow & Soil Moisture Telemetry Grid",
                "description": (
                    "Solar-powered LoRaWAN sensor mesh regulating distributary canal gates "
                    "and preventing tail-end agricultural water scarcity."
                ),
                "submitted_by": users["sponsor3"],
                "sponsor": sponsor3,
                "status": ProblemStatement.Status.ALLOCATED,
                "department": "ECE",
                "tags": ["IoT", "LoRaWAN", "AgriTech"],
                "required_skills": ["Embedded C", "LoRaWAN", "Python", "TimescaleDB"],
                "min_team_size": 2,
                "max_team_size": 4,
                "academic_year": "2025-26",
                "is_sponsored": True,
                "published_at": now - timedelta(days=120),
            },
        ),
        (
            "indic_sign_translator",
            {
                "title": "Real-Time Indian Sign Language Gesture-to-Speech Bridge",
                "description": (
                    "Bi-directional ISL pose-estimation pipeline synthesizing natural "
                    "Hindi and English voice output at 30 FPS on browser and mobile."
                ),
                "submitted_by": users["sponsor2"],
                "sponsor": sponsor2,
                "status": ProblemStatement.Status.ALLOCATED,
                "department": "CSE",
                "tags": ["Accessibility", "Computer Vision", "Indic Speech"],
                "required_skills": ["MediaPipe", "PyTorch", "React", "FastAPI"],
                "min_team_size": 2,
                "max_team_size": 4,
                "academic_year": "2025-26",
                "is_sponsored": True,
                "published_at": now - timedelta(days=135),
            },
        ),
        (
            "phc_triage",
            {
                "title": "Rural Primary Health Centre Triage & Tele-Diagnostics Hub",
                "description": (
                    "Low-bandwidth ABDM-compatible intake workflow assisting ANM workers "
                    "with vitals capture and specialist tele-consult escalation."
                ),
                "submitted_by": users["supervisor1"],
                "sponsor": None,
                "status": ProblemStatement.Status.SUBMITTED,
                "department": "CSE",
                "tags": ["HealthTech", "Telemedicine"],
                "required_skills": ["Django", "PostgreSQL", "HL7 FHIR"],
                "min_team_size": 2,
                "max_team_size": 4,
                "academic_year": "2026-27",
                "is_sponsored": False,
                "curator_notes": "Awaiting final Coordinator review before publishing.",
            },
        ),
    ]

    problems: dict[str, ProblemStatement] = {}
    for key, defaults in specs:
        title = defaults.pop("title")
        prob, _ = ProblemStatement.objects.get_or_create(
            institution=institution,
            title=title,
            defaults=defaults,
        )
        problems[key] = prob

    agreement, _ = SponsorshipAgreement.objects.get_or_create(
        institution=institution,
        sponsor=sponsor1,
        problem_statement=problems["crop_advisory"],
        defaults={
            "ip_terms": (
                "Joint academic-industry non-exclusive research license; open-source "
                "KrishiMitra dataset attribution retained by university."
            ),
            "total_amount": Decimal("250000.00"),
            "agreement_document": _make_sample_pdf(
                "bharat_agritech_mou.pdf", "Bharat AgriTech Sponsorship MoU"
            ),
            "signed_at": now - timedelta(days=15),
            "status": SponsorshipAgreement.Status.ACTIVE,
        },
    )

    PaymentMilestone.objects.get_or_create(
        institution=institution,
        agreement=agreement,
        title="Tranche 1: Edge Camera Kits & Crop Dataset Grant",
        defaults={
            "amount": Decimal("125000.00"),
            "due_date": today - timedelta(days=10),
            "paid_at": now - timedelta(days=8),
            "reference_note": "NEFT Ref #HDFC20261104IN",
        },
    )
    PaymentMilestone.objects.get_or_create(
        institution=institution,
        agreement=agreement,
        title="Tranche 2: Kharif Field Pilot & Final Acceptance",
        defaults={
            "amount": Decimal("125000.00"),
            "due_date": today + timedelta(days=40),
            "reference_note": "Payable upon Final Thesis approval",
        },
    )

    agreement_med, _ = SponsorshipAgreement.objects.get_or_create(
        institution=institution,
        sponsor=sponsor2,
        problem_statement=problems["med_triage_ai"],
        defaults={
            "ip_terms": (
                "Dual-use clinical research license; rural PHC deployment rights "
                "shared with Nirmaan MedTech Innovations LLP."
            ),
            "total_amount": Decimal("150000.00"),
            "agreement_document": _make_sample_pdf(
                "nirmaan_medtech_mou.pdf", "Nirmaan MedTech Clinical AI Grant MoU"
            ),
            "signed_at": now - timedelta(days=9),
            "status": SponsorshipAgreement.Status.ACTIVE,
        },
    )
    PaymentMilestone.objects.get_or_create(
        institution=institution,
        agreement=agreement_med,
        title="Tranche 1: Clinical Dataset Curations & Edge GPU Lab Grant",
        defaults={
            "amount": Decimal("75000.00"),
            "due_date": today - timedelta(days=4),
            "paid_at": now - timedelta(days=2),
            "reference_note": "RTGS Ref #ICIC20261118IN",
        },
    )
    PaymentMilestone.objects.get_or_create(
        institution=institution,
        agreement=agreement_med,
        title="Tranche 2: PHC Field Validation & Audit Sign-off",
        defaults={
            "amount": Decimal("75000.00"),
            "due_date": today + timedelta(days=50),
            "reference_note": "Payable upon clinical benchmark review",
        },
    )

    agreement_kaveri, _ = SponsorshipAgreement.objects.get_or_create(
        institution=institution,
        sponsor=sponsor3,
        problem_statement=problems["smart_water_iot"],
        defaults={
            "ip_terms": (
                "Apache-2.0 firmware release with commercial field telemetry rights "
                "retained by Kaveri CleanGrid Systems."
            ),
            "total_amount": Decimal("150000.00"),
            "agreement_document": _make_sample_pdf(
                "kaveri_cleangrid_mou.pdf", "Kaveri CleanGrid Canal IoT MoU"
            ),
            "signed_at": now - timedelta(days=110),
            "status": SponsorshipAgreement.Status.COMPLETED,
        },
    )
    PaymentMilestone.objects.get_or_create(
        institution=institution,
        agreement=agreement_kaveri,
        title="Tranche 1: LoRaWAN Nodes & Canal Sensor Hardware",
        defaults={
            "amount": Decimal("75000.00"),
            "due_date": today - timedelta(days=90),
            "paid_at": now - timedelta(days=88),
            "reference_note": "NEFT Ref #SBIN20260711IN",
        },
    )
    PaymentMilestone.objects.get_or_create(
        institution=institution,
        agreement=agreement_kaveri,
        title="Tranche 2: Final Deployment & Public Showcase Clearance",
        defaults={
            "amount": Decimal("75000.00"),
            "due_date": today - timedelta(days=15),
            "paid_at": now - timedelta(days=12),
            "reference_note": "NEFT Ref #SBIN20261019IN",
        },
    )
    return problems


def _seed_teams_and_allocations(
    institution: Institution,
    users: dict[str, CustomUser],
    problems: dict[str, ProblemStatement],
) -> tuple[ProjectAllocation, ProjectAllocation]:
    now = timezone.now()
    pragati, _ = Team.objects.get_or_create(
        institution=institution,
        name="Team Pragati",
        academic_year="2026-27",
        defaults={
            "leader": users["student1"],
            "status": Team.Status.LOCKED,
            "is_cross_department": False,
            "locked_at": now - timedelta(days=12),
        },
    )
    for member_key, role in [
        ("student1", TeamMember.RoleInTeam.LEADER),
        ("diya.patel", TeamMember.RoleInTeam.MEMBER),
        ("kabir.malhotra", TeamMember.RoleInTeam.MEMBER),
    ]:
        TeamMember.objects.get_or_create(
            institution=institution,
            team=pragati,
            student=users[member_key],
            defaults={"role_in_team": role, "academic_year": "2026-27", "is_active": True},
        )

    sankalp, _ = Team.objects.get_or_create(
        institution=institution,
        name="Team Sankalp",
        academic_year="2026-27",
        defaults={
            "leader": users["neha.joshi"],
            "status": Team.Status.LOCKED,
            "is_cross_department": False,
            "locked_at": now - timedelta(days=25),
        },
    )
    for member_key, role in [
        ("neha.joshi", TeamMember.RoleInTeam.LEADER),
        ("arjun.reddy", TeamMember.RoleInTeam.MEMBER),
    ]:
        TeamMember.objects.get_or_create(
            institution=institution,
            team=sankalp,
            student=users[member_key],
            defaults={"role_in_team": role, "academic_year": "2026-27", "is_active": True},
        )

    udaan, _ = Team.objects.get_or_create(
        institution=institution,
        name="Team Udaan",
        academic_year="2026-27",
        defaults={
            "leader": users["rohan.gupta"],
            "status": Team.Status.FORMING,
            "is_cross_department": True,
        },
    )
    for member_key, role in [
        ("rohan.gupta", TeamMember.RoleInTeam.LEADER),
        ("ishita.banerjee", TeamMember.RoleInTeam.MEMBER),
    ]:
        TeamMember.objects.get_or_create(
            institution=institution,
            team=udaan,
            student=users[member_key],
            defaults={"role_in_team": role, "academic_year": "2026-27", "is_active": True},
        )
    TeamInvitation.objects.get_or_create(
        institution=institution,
        team=udaan,
        invitee=users["student1"],
        defaults={
            "invited_by": users["rohan.gupta"],
            "status": TeamInvitation.Status.DECLINED,
            "responded_at": now - timedelta(days=14),
        },
    )

    for rank, prob_key in enumerate(["upi_guard", "solar_microgrid"], start=1):
        TeamPreference.objects.get_or_create(
            institution=institution,
            team=udaan,
            problem_statement=problems[prob_key],
            defaults={"rank": rank},
        )

    alloc_pragati, _ = ProjectAllocation.objects.get_or_create(
        institution=institution,
        team=pragati,
        defaults={
            "problem_statement": problems["crop_advisory"],
            "supervisor": users["supervisor1"],
            "academic_year": "2026-27",
            "allocated_by": users["coordinator1"],
            "allocation_method": ProjectAllocation.Method.AUTO,
            "match_score": 0.94,
            "status": ProjectAllocation.Status.ACTIVE,
            "notes": "Matched to top-ranked Bharat AgriTech sponsored problem.",
            "allocated_at": now - timedelta(days=12),
        },
    )
    alloc_sankalp, _ = ProjectAllocation.objects.get_or_create(
        institution=institution,
        team=sankalp,
        defaults={
            "problem_statement": problems["metro_feeder"],
            "supervisor": users["supervisor1"],
            "academic_year": "2026-27",
            "allocated_by": users["coordinator1"],
            "allocation_method": ProjectAllocation.Method.AUTO,
            "match_score": 0.91,
            "status": ProjectAllocation.Status.ARCHIVED,
            "notes": "Completed pilot evaluation with Jaipur Metro feeder dataset.",
            "allocated_at": now - timedelta(days=25),
        },
    )

    garuda, _ = Team.objects.get_or_create(
        institution=institution,
        name="Team Garuda",
        academic_year="2025-26",
        defaults={
            "leader": users["tanvi.sharma"],
            "status": Team.Status.LOCKED,
            "is_cross_department": True,
            "locked_at": now - timedelta(days=110),
        },
    )
    for member_key, role in [
        ("tanvi.sharma", TeamMember.RoleInTeam.LEADER),
        ("vivek.patel", TeamMember.RoleInTeam.MEMBER),
    ]:
        TeamMember.objects.get_or_create(
            institution=institution,
            team=garuda,
            student=users[member_key],
            defaults={"role_in_team": role, "academic_year": "2025-26", "is_active": True},
        )

    vikrant, _ = Team.objects.get_or_create(
        institution=institution,
        name="Team Vikrant",
        academic_year="2025-26",
        defaults={
            "leader": users["ananya.nair"],
            "status": Team.Status.LOCKED,
            "is_cross_department": True,
            "locked_at": now - timedelta(days=125),
        },
    )
    for member_key, role in [
        ("ananya.nair", TeamMember.RoleInTeam.LEADER),
        ("devansh.verma", TeamMember.RoleInTeam.MEMBER),
    ]:
        TeamMember.objects.get_or_create(
            institution=institution,
            team=vikrant,
            student=users[member_key],
            defaults={"role_in_team": role, "academic_year": "2025-26", "is_active": True},
        )

    alloc_garuda, _ = ProjectAllocation.objects.get_or_create(
        institution=institution,
        team=garuda,
        defaults={
            "problem_statement": problems["smart_water_iot"],
            "supervisor": users["supervisor2"],
            "academic_year": "2025-26",
            "allocated_by": users["coordinator1"],
            "allocation_method": ProjectAllocation.Method.AUTO,
            "match_score": 0.93,
            "status": ProjectAllocation.Status.ARCHIVED,
            "notes": "Completed Kaveri CleanGrid solar canal IoT deployment.",
            "allocated_at": now - timedelta(days=108),
        },
    )
    alloc_vikrant, _ = ProjectAllocation.objects.get_or_create(
        institution=institution,
        team=vikrant,
        defaults={
            "problem_statement": problems["indic_sign_translator"],
            "supervisor": users["supervisor2"],
            "academic_year": "2025-26",
            "allocated_by": users["coordinator1"],
            "allocation_method": ProjectAllocation.Method.AUTO,
            "match_score": 0.92,
            "status": ProjectAllocation.Status.ARCHIVED,
            "notes": "Delivered live Hindi/English ISL speech synthesizer.",
            "allocated_at": now - timedelta(days=122),
        },
    )
    return alloc_pragati, alloc_sankalp, alloc_garuda, alloc_vikrant


def _seed_milestones_supervision_and_similarity(
    institution: Institution,
    users: dict[str, CustomUser],
    alloc_pragati: ProjectAllocation,
    alloc_sankalp: ProjectAllocation,
) -> None:
    now = timezone.now()
    today = date.today()

    ms1, _ = Milestone.objects.get_or_create(
        institution=institution,
        allocation=alloc_pragati,
        title="Synopsis & Architecture Design",
        defaults={
            "description": "Problem scope, SRS, and KrishiMitra offline inference architecture.",
            "due_date": today - timedelta(days=3),
            "completed_at": now - timedelta(days=4),
            "status": Milestone.Status.APPROVED,
        },
    )
    ms2, _ = Milestone.objects.get_or_create(
        institution=institution,
        allocation=alloc_pragati,
        title="Mid-Term Prototype & Demo",
        defaults={
            "description": "Working TFLite leaf classifier, Hindi/Punjabi TTS, and pytest suite.",
            "due_date": today + timedelta(days=10),
            "status": Milestone.Status.SUBMITTED,
        },
    )
    Milestone.objects.get_or_create(
        institution=institution,
        allocation=alloc_pragati,
        title="Final Thesis & Release",
        defaults={
            "description": "Complete thesis PDF, codebase release tag, and Kharif benchmark.",
            "due_date": today + timedelta(days=45),
            "status": Milestone.Status.PENDING,
        },
    )

    deliv_srs, _ = Deliverable.objects.get_or_create(
        institution=institution,
        milestone=ms1,
        title="KrishiMitra Synopsis & SRS Document",
        defaults={"deliverable_type": Deliverable.DeliverableType.DOCUMENT},
    )
    ver_srs, _ = DeliverableVersion.objects.get_or_create(
        institution=institution,
        deliverable=deliv_srs,
        version_number=1,
        defaults={
            "submitted_by": users["student1"],
            "file": _make_sample_pdf(
                "krishimitra_srs_v1.pdf",
                "KrishiMitra SRS by Aarav Sharma & Team Pragati",
            ),
            "original_filename": "krishimitra_srs_v1.pdf",
            "file_size": 182,
            "mime_type": "application/pdf",
            "checksum": hashlib.sha256(b"krishimitra-srs-v1").hexdigest(),
        },
    )

    deliv_proto, _ = Deliverable.objects.get_or_create(
        institution=institution,
        milestone=ms2,
        title="Prototype Source Archive",
        defaults={"deliverable_type": Deliverable.DeliverableType.CODE},
    )
    ver_proto, _ = DeliverableVersion.objects.get_or_create(
        institution=institution,
        deliverable=deliv_proto,
        version_number=1,
        defaults={
            "submitted_by": users["student1"],
            "file": _make_sample_pdf(
                "krishimitra_prototype_v1.pdf",
                "KrishiMitra Mid-Term Prototype Notes",
            ),
            "original_filename": "krishimitra_prototype_v1.pdf",
            "file_size": 190,
            "mime_type": "application/pdf",
            "checksum": hashlib.sha256(b"krishimitra-proto-v1").hexdigest(),
        },
    )

    # Supervision meetings & Git repository link
    m1, m1_created = MeetingLog.objects.get_or_create(
        institution=institution,
        allocation=alloc_pragati,
        agenda="Sprint 1 Review: PlantVillage India Wheat/Paddy Dataset & Model Quantization",
        defaults={
            "created_by": users["student1"],
            "scheduled_at": now - timedelta(days=5),
            "actual_date": now - timedelta(days=5),
            "notes": "Benchmarked MobileNetV3-Small quantized to INT8 (18ms inference on Moto G).",
            "supervisor_feedback": (
                "Strong edge latency results, Aarav. Include Punjabi voice fallback "
                "metrics and field lighting edge cases before Mid-Term Viva."
            ),
            "action_items": [
                "Collect 150 Ludhiana farm field validation images",
                "Add offline SQLite sync retry queue",
            ],
            "status": MeetingLog.Status.COMPLETED,
        },
    )
    if m1_created:
        m1.attendees.add(users["student1"], users["diya.patel"], users["supervisor1"])

    m2, m2_created = MeetingLog.objects.get_or_create(
        institution=institution,
        allocation=alloc_pragati,
        agenda="Mid-Term Defence Rehearsal & Live Demo Walkthrough",
        defaults={
            "created_by": users["supervisor1"],
            "scheduled_at": now + timedelta(days=3),
            "status": MeetingLog.Status.SCHEDULED,
        },
    )
    if m2_created:
        m2.attendees.add(
            users["student1"], users["diya.patel"], users["kabir.malhotra"], users["supervisor1"]
        )

    ProjectRepositoryLink.objects.get_or_create(
        institution=institution,
        allocation=alloc_pragati,
        defaults={
            "provider": ProjectRepositoryLink.Provider.GITHUB,
            "repo_url": "https://github.com/team-pragati/krishi-mitra-ai",
            "sync_status": ProjectRepositoryLink.SyncStatus.SYNCED,
            "last_synced_at": now - timedelta(hours=6),
            "commit_summary": {
                "total_commits": 42,
                "contributors": ["Aarav Sharma", "Diya Patel", "Kabir Malhotra"],
                "last_commit_message": "feat: add Punjabi audio crop advisory prompts",
            },
        },
    )

    # Sankalp deliverable & Similarity Reports (1 cleared, 1 flagged for review)
    ms_sankalp, _ = Milestone.objects.get_or_create(
        institution=institution,
        allocation=alloc_sankalp,
        title="Final Thesis & Release",
        defaults={
            "description": "Completed Jaipur E-Rickshaw dispatch optimization thesis.",
            "due_date": today - timedelta(days=2),
            "completed_at": now - timedelta(days=3),
            "status": Milestone.Status.APPROVED,
        },
    )
    deliv_sankalp, _ = Deliverable.objects.get_or_create(
        institution=institution,
        milestone=ms_sankalp,
        title="Final Project Report",
        defaults={"deliverable_type": Deliverable.DeliverableType.DOCUMENT},
    )
    ver_sankalp, _ = DeliverableVersion.objects.get_or_create(
        institution=institution,
        deliverable=deliv_sankalp,
        version_number=1,
        defaults={
            "submitted_by": users["neha.joshi"],
            "file": _make_sample_pdf(
                "sankalp_metro_feeder_thesis.pdf",
                "Metro Feeder E-Rickshaw Optimizer by Team Sankalp",
            ),
            "original_filename": "sankalp_metro_feeder_thesis.pdf",
            "file_size": 198,
            "mime_type": "application/pdf",
            "checksum": hashlib.sha256(b"sankalp-thesis-v1").hexdigest(),
        },
    )

    SimilarityReport.objects.get_or_create(
        institution=institution,
        deliverable_version=ver_proto,
        defaults={
            "tool_used": SimilarityReport.ToolUsed.BUILTIN_TEXT,
            "status": SimilarityReport.Status.COMPLETED,
            "similarity_score": Decimal("64.50"),
            "threshold_used": Decimal("25.00"),
            "is_flagged": True,
            "checked_at": now - timedelta(hours=12),
            "review_status": SimilarityReport.ReviewStatus.PENDING,
            "matched_sources": [
                {
                    "team": "Team Sankalp",
                    "score": "64.50",
                    "note": "Shared SRS boilerplate section detected; awaiting Coordinator triage.",
                }
            ],
        },
    )
    SimilarityReport.objects.get_or_create(
        institution=institution,
        deliverable_version=ver_sankalp,
        defaults={
            "tool_used": SimilarityReport.ToolUsed.BUILTIN_TEXT,
            "status": SimilarityReport.Status.COMPLETED,
            "similarity_score": Decimal("11.20"),
            "threshold_used": Decimal("25.00"),
            "is_flagged": False,
            "checked_at": now - timedelta(days=2),
            "reviewed_by": users["coordinator1"],
            "review_status": SimilarityReport.ReviewStatus.CLEARED,
            "review_notes": "Original experimental report verified.",
            "matched_sources": [],
        },
    )


def _seed_evaluations_archive_and_privacy(
    institution: Institution,
    users: dict[str, CustomUser],
    alloc_pragati: ProjectAllocation,
    alloc_sankalp: ProjectAllocation,
    alloc_garuda: ProjectAllocation | None = None,
    alloc_vikrant: ProjectAllocation | None = None,
) -> None:
    now = timezone.now()
    rubric = Rubric.objects.filter(
        institution=institution, programme="B.Tech CSE", is_active=True
    ).first()
    if rubric is not None:
        viva_pragati, vp_created = VivaSchedule.objects.get_or_create(
            institution=institution,
            allocation=alloc_pragati,
            defaults={
                "scheduled_at": now + timedelta(days=5),
                "venue": "Block C, Seminar Hall 204 / Google Meet",
                "status": VivaSchedule.Status.SCHEDULED,
                "notes": "Bring edge hardware kit for live leaf scan demonstration.",
            },
        )
        if vp_created:
            viva_pragati.examiners.add(users["examiner1"], users["examiner2"])

        viva_sankalp, vs_created = VivaSchedule.objects.get_or_create(
            institution=institution,
            allocation=alloc_sankalp,
            defaults={
                "scheduled_at": now - timedelta(days=3),
                "venue": "Block A, Innovation Lab 102",
                "status": VivaSchedule.Status.COMPLETED,
                "notes": "Completed final panel evaluation.",
            },
        )
        if vs_created:
            viva_sankalp.examiners.add(users["examiner1"], users["examiner2"])

        # Pragati divergent examiner scores -> Pending Moderation (>15% divergence)
        Evaluation.objects.get_or_create(
            institution=institution,
            allocation=alloc_pragati,
            examiner=users["examiner1"],
            rubric=rubric,
            defaults={
                "scores": {
                    "problem_formulation": "23.00",
                    "implementation": "44.00",
                    "viva_defense": "22.00",
                },
                "total_score": Decimal("89.00"),
                "comments": (
                    "Impressive quantization speed and field relevance for Punjab/UP farmers."
                ),
                "evaluated_at": now - timedelta(hours=8),
                "is_final": True,
            },
        )
        Evaluation.objects.get_or_create(
            institution=institution,
            allocation=alloc_pragati,
            examiner=users["examiner2"],
            rubric=rubric,
            defaults={
                "scores": {
                    "problem_formulation": "16.00",
                    "implementation": "30.00",
                    "viva_defense": "15.00",
                },
                "total_score": Decimal("61.00"),
                "comments": "Needs stronger baseline comparison against ResNet-50.",
                "evaluated_at": now - timedelta(hours=6),
                "is_final": True,
            },
        )
        Moderation.objects.get_or_create(
            institution=institution,
            allocation=alloc_pragati,
            rubric=rubric,
            defaults={
                "triggered_by_rule": "examiner_variance_gt_15_pct",
                "divergence_percentage": Decimal("28.00"),
                "status": Moderation.Status.PENDING,
            },
        )

        # Sankalp consensus scores
        for ex_key, total in [("examiner1", "85.00"), ("examiner2", "83.00")]:
            Evaluation.objects.get_or_create(
                institution=institution,
                allocation=alloc_sankalp,
                examiner=users[ex_key],
                rubric=rubric,
                defaults={
                    "scores": {
                        "problem_formulation": "21.00",
                        "implementation": "42.00" if total == "85.00" else "40.00",
                        "viva_defense": "22.00",
                    },
                    "total_score": Decimal(total),
                    "comments": "Solid Jaipur Metro simulation & battery swap scheduling results.",
                    "evaluated_at": now - timedelta(days=3),
                    "is_final": True,
                },
            )

        # Showcase consensus scores for Garuda & Vikrant
        for showcase_alloc, days_ago, score_pair, comment_text in [
            (
                alloc_garuda,
                22,
                ("88.00", "86.00"),
                "Reliable LoRaWAN node uptime and canal valve telemetry validation.",
            ),
            (
                alloc_vikrant,
                30,
                ("91.00", "89.00"),
                "Low-latency ISL pose recognition with clear Indic speech synthesis.",
            ),
        ]:
            if showcase_alloc is None:
                continue
            viva_done, vd_created = VivaSchedule.objects.get_or_create(
                institution=institution,
                allocation=showcase_alloc,
                defaults={
                    "scheduled_at": now - timedelta(days=days_ago),
                    "venue": "Block 34, Capstone Jury Room",
                    "status": VivaSchedule.Status.COMPLETED,
                    "notes": "Completed jury defense and archive verification.",
                },
            )
            if vd_created:
                viva_done.examiners.add(users["examiner1"], users["examiner2"])
            for ex_key, total in [("examiner1", score_pair[0]), ("examiner2", score_pair[1])]:
                Evaluation.objects.get_or_create(
                    institution=institution,
                    allocation=showcase_alloc,
                    examiner=users[ex_key],
                    rubric=rubric,
                    defaults={
                        "scores": {
                            "problem_formulation": "23.00",
                            "implementation": "44.00" if total == score_pair[0] else "42.00",
                            "viva_defense": "22.00",
                        },
                        "total_score": Decimal(total),
                        "comments": comment_text,
                        "evaluated_at": now - timedelta(days=days_ago),
                        "is_final": True,
                    },
                )

    # Archive & Public Showcase
    entry_sankalp, _ = ArchiveEntry.objects.get_or_create(
        institution=institution,
        allocation=alloc_sankalp,
        defaults={
            "abstract": (
                "An operations-research and gradient-boosted demand forecasting system built by "
                "Team Sankalp (Neha Joshi & Arjun Reddy) that reduced last-mile metro feeder "
                "passenger wait times in simulated Jaipur corridors by 24%."
            ),
            "keywords": ["smart-mobility", "e-rickshaw", "jaipur-metro", "battery-swap", "scipy"],
            "final_report": _make_sample_pdf(
                "sankalp_final_thesis.pdf",
                "Smart Metro Feeder Optimizer Final Report",
            ),
            "repository_url": "https://github.com/team-sankalp/metro-feeder-optimizer",
            "outcomes": [
                {
                    "type": "publication",
                    "title": "IEEE INDICON 2026: Last-Mile EV Battery Kiosk Optimization",
                    "url": "https://ieeexplore.ieee.org/example",
                    "year": 2026,
                }
            ],
            "search_blob": "metro feeder e-rickshaw jaipur battery swap neha joshi arjun reddy",
        },
    )

    ShowcasePermission.objects.get_or_create(
        institution=institution,
        archive_entry=entry_sankalp,
        defaults={
            "is_public": True,
            "approved_by": users["coordinator1"],
            "approved_at": now - timedelta(days=1),
            "restricted_fields": [],
        },
    )

    if alloc_garuda is not None:
        entry_garuda, _ = ArchiveEntry.objects.get_or_create(
            institution=institution,
            allocation=alloc_garuda,
            defaults={
                "abstract": (
                    "Solar-powered LoRaWAN sensor grid built by Team Garuda (Tanvi Sharma & "
                    "Vivek Patel) automating canal flow metering and soil moisture balancing "
                    "across 18 km of feeder distributaries."
                ),
                "keywords": ["iot", "lorawan", "smart-canal", "agritech", "telemetry"],
                "final_report": _make_sample_pdf(
                    "garuda_canal_iot_report.pdf",
                    "Smart Canal IoT Flow & Telemetry Final Report",
                ),
                "repository_url": "https://github.com/team-garuda/canal-telemetry-grid",
                "outcomes": [
                    {
                        "type": "deployment",
                        "title": "Kaveri CleanGrid 12-Node Field Pilot",
                        "url": "https://kavericleangrid.example.in/pilot",
                        "year": 2026,
                    }
                ],
                "search_blob": (
                    "smart canal iot lorawan telemetry tanvi sharma vivek patel kaveri cleangrid"
                ),
            },
        )
        ShowcasePermission.objects.get_or_create(
            institution=institution,
            archive_entry=entry_garuda,
            defaults={
                "is_public": True,
                "approved_by": users["coordinator1"],
                "approved_at": now - timedelta(days=20),
                "restricted_fields": [],
            },
        )

    if alloc_vikrant is not None:
        entry_vikrant, _ = ArchiveEntry.objects.get_or_create(
            institution=institution,
            allocation=alloc_vikrant,
            defaults={
                "abstract": (
                    "Real-time 30 FPS Indian Sign Language pose-to-speech translator built by "
                    "Team Vikrant (Ananya Nair & Devansh Verma) supporting bilingual Hindi and "
                    "English voice synthesis for clinical and campus accessibility desks."
                ),
                "keywords": ["accessibility", "indian-sign-language", "mediapipe", "speech-ai"],
                "final_report": _make_sample_pdf(
                    "vikrant_isl_bridge_thesis.pdf",
                    "Indian Sign Language Gesture-to-Speech Bridge Thesis",
                ),
                "repository_url": "https://github.com/team-vikrant/isl-voice-bridge",
                "outcomes": [
                    {
                        "type": "patent",
                        "title": "Indian Patent App #202611048219: Edge ISL Gesture Pipeline",
                        "url": "https://ipindia.gov.in/example",
                        "year": 2026,
                    }
                ],
                "search_blob": (
                    "indian sign language gesture speech ananya nair devansh verma accessibility"
                ),
            },
        )
        ShowcasePermission.objects.get_or_create(
            institution=institution,
            archive_entry=entry_vikrant,
            defaults={
                "is_public": True,
                "approved_by": users["coordinator1"],
                "approved_at": now - timedelta(days=25),
                "restricted_fields": [],
            },
        )

    entry_pragati, _ = ArchiveEntry.objects.get_or_create(
        institution=institution,
        allocation=alloc_pragati,
        defaults={
            "abstract": (
                "Draft archival abstract for KrishiMitra offline multilingual crop disease "
                "advisory pending final semester sign-off."
            ),
            "keywords": ["agritech", "edge-ai", "hindi", "punjabi", "crop-disease"],
            "repository_url": "https://github.com/team-pragati/krishi-mitra-ai",
            "outcomes": [],
            "search_blob": "krishimitra crop disease aarav sharma diya patel bharat agritech",
        },
    )
    ShowcasePermission.objects.get_or_create(
        institution=institution,
        archive_entry=entry_pragati,
        defaults={
            "is_public": False,
            "restricted_fields": ["sponsor_name", "repository_url"],
        },
    )
    invalidate_showcase_cache()

    ConsentRecord.objects.get_or_create(
        institution=institution,
        user=users["student1"],
        purpose=ConsentRecord.Purpose.ACADEMIC_MANAGEMENT,
        defaults={"granted": True, "granted_at": now - timedelta(days=15)},
    )
    Notification.objects.get_or_create(
        institution=institution,
        recipient=users["student1"],
        event="allocation",
        title="Allocated to KrishiMitra (Bharat AgriTech Sponsored)",
        defaults={
            "message": (
                "Team Pragati allocated to KrishiMitra under supervisor Dr. Priya Deshmukh."
            )
        },
    )
    Notification.objects.get_or_create(
        institution=institution,
        recipient=users["coordinator1"],
        event="moderation_required",
        title="Moderation Required: Team Pragati (28.00% Divergence)",
        defaults={"message": "Examiner scores diverged beyond 15.00% threshold on Team Pragati."},
    )


def seed_full_demo_content(institution: Institution, demo_password: str) -> None:
    """Populate realistic Indian-named domain records across every left-sidebar module."""
    users = _get_or_create_extra_users(institution, demo_password)
    problems = _seed_sponsors_and_problems(institution, users)
    alloc_pragati, alloc_sankalp, alloc_garuda, alloc_vikrant = _seed_teams_and_allocations(
        institution, users, problems
    )
    _seed_milestones_supervision_and_similarity(institution, users, alloc_pragati, alloc_sankalp)
    _seed_evaluations_archive_and_privacy(
        institution,
        users,
        alloc_pragati,
        alloc_sankalp,
        alloc_garuda,
        alloc_vikrant,
    )
