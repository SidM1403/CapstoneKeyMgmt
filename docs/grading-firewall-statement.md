# Sponsor Grading Firewall Statement

**Applies To:** External Sponsors (`External Sponsor` role, `is_external=True`)
**Policy Owner:** Academic Governance / Project Coordinator & Head of Department

## Core Guarantee
External industry sponsors who fund or propose capstone problem statements have **strict read-only visibility into project progress and deliverables**, and are **unconditionally blocked** from viewing, modifying, exporting, or inferring any academic assessment data.

## What External Sponsors CAN Access
- Their own organization's onboarding profile, sponsorship agreements, and payment milestone schedules (`/sponsors/`).
- Their own sponsored problem statements (`/problems/`).
- Progress milestones, deliverable submission timelines, and non-academic files for teams allocated to their sponsored problem (`/milestones/`, `/dashboards/sponsors/`).
- Publicly published institutional showcase summaries (`/showcase/`, `/api/v1/showcase/`), subject to coordinator-configured field redactions (`restricted_fields`).

## What External Sponsors CANNOT Access (Strictly Blocked)
Every web view, HTMX partial, PDF/Excel export, and REST API endpoint handling academic assessment denies `External Sponsor` accounts with **HTTP `403 Forbidden`**:
1. **Examiner Scoring & Rubric Breakdowns:** `/evaluations/`, `/evaluations/score/<id>/`, `/api/v1/evaluations/`, `/api/v1/evaluations/rubrics/`.
2. **Viva Schedules & Examiner Panels:** `/evaluations/vivas/`, `/api/v1/evaluations/vivas/`.
3. **Moderation Queues & Score Reconciliation:** `/evaluations/moderation/`, `/evaluations/moderation/<id>/resolve/`, `/api/v1/evaluations/moderation/`.
4. **Examiner Variance & Grade Exports:** `/dashboards/examiner-variance/`, `/dashboards/export/evaluation-pdf/`.
5. **Public Showcase & Dashboard Projections:** Zero grades, marks, examiner names, or rubric comments are serialized into `/showcase/`, `/api/v1/showcase/`, or sponsor dashboard endpoints.

## Coordinator Self-Verification
Coordinators and accreditation auditors can verify this firewall at any time by running:

```bash
pytest apps/evaluations/tests/test_grading_firewall.py tests/e2e/test_full_lifecycle_e2e.py
```

