# ADR 0002: Multi-Tenancy, RBAC Groups, Immutable Audit Log & DPDP Controls

- **Status:** Accepted
- **Date:** 2026-11-12

## Context
Every project domain record must carry an institution identifier from day one, privileged actions require an immutable audit trail, admin/coordinator roles require TOTP MFA, and user personal data must comply with DPDP Act 2023.

## Decision
1. **Tenant Isolation:** `InstitutionScopedModel` provides a shared `institution` foreign key and `.for_institution()` manager. `InstitutionMiddleware` binds `request.institution` and blocks inactive institutions.
2. **RBAC:** Canonical roles live in `apps.accounts.roles.CANONICAL_ROLES` backed by Django Groups, checked via `RoleRequiredMixin` (CBVs) and `HasRolePermission` + `IsSameInstitution` (DRF).
3. **Immutable Audit Log:** `AuditLog` rejects `.save()` updates, `.delete()`, queryset `.update()`/`.delete()`, and Django Admin add/change/delete. `actor` uses `SET_NULL` alongside `actor_label` so DPDP user anonymization preserves audit integrity.
4. **MFA & Rate Limiting:** `AdminCoordinatorMFAMiddleware` enforces `django-otp` TOTP verification for `Administrator` and `Project Coordinator`; login POSTs are rate-limited by IP and username via `django-ratelimit`.

