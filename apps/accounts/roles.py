"""Canonical institutional role definitions."""

ROLE_STUDENT = "Student"
ROLE_SUPERVISOR = "Supervisor"
ROLE_EXAMINER = "Examiner"
ROLE_COORDINATOR = "Project Coordinator"
ROLE_HOD = "Head of Department"
ROLE_SPONSOR = "External Sponsor"
ROLE_ADMIN = "Administrator"

CANONICAL_ROLES = (
    ROLE_STUDENT,
    ROLE_SUPERVISOR,
    ROLE_EXAMINER,
    ROLE_COORDINATOR,
    ROLE_HOD,
    ROLE_SPONSOR,
    ROLE_ADMIN,
)

MFA_REQUIRED_ROLES = (ROLE_ADMIN, ROLE_COORDINATOR)
