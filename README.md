# P16 — Capstone & Sponsored Project Management Platform

Track P (`Python 3.12+` / `Django 5.x LTS` / `PostgreSQL 16` / `Celery` / `Redis` / `HTMX` / `DRF`) modular monolith implementing end-to-end final-year capstone and industry-sponsored project management.

## Core Modules
- **`accounts` & `common`:** Multi-tenant `Institution` isolation, 7 canonical RBAC groups, TOTP MFA enforcement (`Coordinator`/`Admin`), DPDP Act 2023 consent/export/anonymization, rate-limited auth, immutable `AuditLog`, Fernet encrypted fields.
- **`problems` & `sponsors`:** Curated problem marketplace (faculty + verified sponsors), sponsorship agreements (`PDF`), payment milestone tracking, encrypted sponsor tax IDs.
- **`teams` & `allocations`:** Team creation/invitations, ranked preference submission, deterministic fair allocation (`scipy.optimize.linear_sum_assignment` + dry-run + manual override).
- **`milestones`, `supervision` & `similarity`:** Programme templates, immutable versioned deliverable uploads (`.zip`/`.pdf`/`.docx`/code) with SHA-256 checksums, meeting logs, repository links, async similarity detection (`builtin` / `jplag` / `moss`).
- **`evaluations`:** Weighted rubrics, viva scheduling (`.ics` export), multi-examiner scoring, >15% divergence moderation queue, strict **Sponsor Grading Firewall**.
- **`archive`, `showcase` & `dashboards`:** Institutional full-text archive, public showcase with immediate cache invalidation and `restricted_fields` redaction, HoD analytics + PDF (`WeasyPrint`) & Excel (`openpyxl`) exports.
- **`locale` (`en`, `hi`, `pa`):** English, Hindi, and Punjabi UI translations (`/i18n/setlang/`).

## One-Command Local Setup (Docker)

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_data
```

Access the application at `http://localhost:8000`, Swagger UI at `http://localhost:8000/api/v1/docs/`, MinIO console at `http://localhost:9001`.

### Seeded Demo Accounts (`python manage.py seed_data`)
Idempotent bootstrap provisions sample institution, rubric, milestone templates, problems, and role users (`admin1`, `coordinator1`, `hod1`, `supervisor1`, `examiner1`, `student1`, `sponsor1`). Set `SEED_DEMO_PASSWORD` in `.env` (defaults to `CapstoneDev#2026` in dev only).

## Local Virtual Environment Development

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements/dev.txt
python scripts/compile_mo.py
python manage.py check
python manage.py spectacular --file docs/api-specification/openapi.yaml --validate
pytest --cov=apps --cov-fail-under=70
ruff check .
ruff format --check .
```

## Production Hardening & Operations
- **Compose Stack:** `docker-compose.prod.yml` (Nginx TLS + security headers, Gunicorn, PgBouncer, PostgreSQL 16, Redis 7, Celery Worker + Beat).
- **Backup & Restore:** `scripts/backup.sh` and `scripts/restore.sh` (see [Backup & Restore Runbook](docs/runbooks/backup-and-restore.md)).
- **Security Scanning:** `pip-audit -r requirements/base.txt` and `deploy/security/zap-baseline.sh`.
- **Load & Playwright E2E:** `tests/load/locustfile.py` and `RUN_E2E=1 pytest -m playwright`.

## Health & API Endpoints
- `GET /health/` — Liveness probe (`200 {"status": "ok"}`)
- `GET /ready/` — Readiness probe verifying PostgreSQL and Redis (`200` or `503`)
- `GET /api/v1/schema/` & `GET /api/v1/docs/` — OpenAPI 3 schema and interactive docs

## Architecture & Operations Documentation
- [Entity-Relationship Schema](docs/erd/schema.md)
- [Permissions Matrix](docs/permissions-matrix.md) & [Environment Variables](docs/env-vars.md)
- [Grading Firewall Statement](docs/grading-firewall-statement.md)
- [ADRs](docs/architecture-decisions/) (`0001`–`0006`)
- [Deployment & Rollback Runbook](docs/runbooks/deployment-and-rollback.md) & [Backup/Restore](docs/runbooks/backup-and-restore.md)
- [Admin Guide](docs/user-guides/admin-guide.md) & [Quick Start](docs/user-guides/end-user-quick-start.md)
- [UAT Plan & Defect Log](docs/testing/uat-plan-and-defect-log.md) & [Load/Security Report](docs/testing/load-and-security-report.md)
- [Known Issues & Tech Debt](docs/known-issues-and-tech-debt.md)
