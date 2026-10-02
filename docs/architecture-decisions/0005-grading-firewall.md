# ADR 0005: Sponsor Grading Firewall Architecture

- **Status:** Accepted
- **Date:** 2026-11-12
- **Phase:** 6–7 (Evaluations, Public Showcase & Dashboards)

## Context
Industry sponsors collaborate closely with teams by proposing problem statements, signing sponsorship agreements, tracking payment tranches, and reviewing project milestones and deliverable artifacts. However, academic accreditation and integrity policies strictly prohibit external sponsors from viewing, influencing, or accessing academic evaluations, rubric score breakdowns, internal viva marks, moderation decisions, or examiner variance analytics.

## Decision
We enforce a **defense-in-depth Grading Firewall** at four independent layers:
1. **View & CBV Permission Mixin Layer (`apps/evaluations/permissions.py` & `apps/dashboards/permissions.py`):**
   - `DenySponsorsMixin` and `EVALUATION_STAFF_ROLES` / `VARIANCE_ANALYTICS_ROLES` unconditionally deny `ROLE_SPONSOR` (`is_external=True`) with HTTP `403 Forbidden` before any evaluation query executes (`examiner_queue`, `submit_score`, `rubrics`, `vivas`, `moderation_queue`, `resolve_moderation`, `examiner_variance`, `export_eval_pdf`).
2. **DRF API Permission Layer (`apps/evaluations/api.py`, `apps/dashboards/api.py`):**
   - `EvaluationStaffPermission` and `DashboardViewPermission` block `ROLE_SPONSOR` across `/api/v1/evaluations/*` and restrict `/api/v1/dashboards/` sponsor endpoints strictly to milestone/payment summaries without evaluation scores.
3. **Serializer / DTO Projection Layer (`apps/archive/services.py`, `apps/dashboards/selectors.py`):**
   - `ArchiveEntry` public showcase projections (`get_public_showcase_entry`) and institutional dashboard sponsor aggregations explicitly omit `Evaluation`, `Moderation`, rubric criteria scores, and examiner comments.
4. **Automated Firewall Verification (`apps/evaluations/tests/test_grading_firewall.py` & `tests/e2e/test_full_lifecycle_e2e.py`):**
   - Automated tests assert `403 Forbidden` across every evaluation HTML/API/export endpoint for sponsor credentials and verify zero grade leakage in public showcase payloads.

## Consequences
- **Positive:** Even if a sponsor owns a sponsored problem statement and actively tracks deliverables in `milestones`, zero evaluation records or academic grades can leak via UI, API, or PDF/Excel exports.

