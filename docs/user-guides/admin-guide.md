# Administrator & Coordinator Operational Guide (`P16 CapStoneMgmt`)

## Initial Institution Bootstrap & Seed Data
For local/staging validation or fresh institution setup:
```bash
python manage.py migrate
python manage.py seed_data
```
Running `seed_data` multiple times is strictly idempotent (`get_or_create` across institutions, canonical roles, sample sponsor/problems, rubrics, and milestone templates). Default development demo credentials are provisioned for `admin1`, `coordinator1`, `hod1`, `supervisor1`, `examiner1`, `student1`, and `sponsor1` (override password via `SEED_DEMO_PASSWORD`).

## Multi-Factor Authentication (TOTP)
- `Administrator` and `Project Coordinator` roles enforce `django-otp` TOTP verification on protected routes via `AdminCoordinatorMFAMiddleware`.
- Enrollment flow: `/accounts/mfa/setup/` -> scan provisioning QR URI -> verify code at `/accounts/mfa/verify/`.

## Lifecycle Operations Checklist (Per Academic Cohort)
1. **Sponsor Onboarding & Verification (`/sponsors/manage/`)**
   - Review newly onboarded external sponsors, verify organization identity (`tax_or_registration_id` encrypted at rest with Fernet), create sponsorship agreements (`PDF`), and schedule payment milestones.
2. **Problem Statement Curation (`/problems/curation/`)**
   - Review faculty & sponsor submissions, record `curator_notes`, approve, and publish approved problems to `/problems/`.
3. **Team Governance & Deterministic Allocation (`/teams/`, `/allocations/run/`)**
   - Lock eligible student teams, ensure ranked preferences are submitted, execute a **Dry Run** allocation preview first, inspect unallocated/under-capacity warnings, then **Commit Allocation**.
   - Use `/allocations/<id>/adjust/` for post-commit manual coordinator adjustments (every change creates an immutable `AuditLog` record).
4. **Milestone Templates & Delivery Monitoring (`/milestones/apply-template/`)**
   - Apply programme milestone templates (`B.Tech CSE Final Year` etc.) to allocations; Celery Beat task `apps.milestones.tasks.mark_overdue_milestones` flags overdue items daily at `01:00 UTC`.
5. **Similarity Review Queue (`/similarity/`)**
   - Review flagged `SimilarityReport` entries (`status=FLAGGED`), download matched source breakdowns, and mark either `CLEARED` or `CONFIRMED_PLAGIARISM`.
6. **Evaluations, Viva Scheduling & >15% Moderation (`/evaluations/rubrics/`, `/evaluations/vivas/`, `/evaluations/moderation/`)**
   - Configure weighted rubrics (`criteria` JSON), schedule vivas with examiner panels (`ICS` calendar download supported), monitor variance queue when multi-examiner divergence exceeds threshold (`15.00%` default), and resolve final `moderated_score`.
7. **Archive Governance & Public Showcase (`/archive/`, `/showcase/`)**
   - Approve `is_public=True` showcase permissions and configure `restricted_fields` (e.g., `sponsor_name`, `repository_url`, `final_report`, `outcomes`) to redact confidential industry data cleanly; cache invalidation is immediate.
8. **DPDP Act 2023 Privacy Requests (`/accounts/privacy/`, Django Admin)**
   - Users can export JSON personal data or request anonymization (`is_anonymized=True`, `AuditLog` retains `actor_label` integrity).

