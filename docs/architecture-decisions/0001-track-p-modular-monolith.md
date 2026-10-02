# ADR 0001: Track P Modular Monolith & Path P1 Delivery

- **Status:** Accepted
- **Date:** 2026-11-12

## Context
P16 requires relational integrity across team formation, preference-based allocation, immutable deliverable versioning, multi-examiner rubric moderation, and a strict structural grading firewall preventing external sponsors from viewing evaluation data.

## Decision
1. **Track P (Python 3.12+ / Django 5.x LTS / PostgreSQL 16):** PostgreSQL provides `transaction.atomic()`, `select_for_update()`, `UniqueConstraint`, `GinIndex`, and full-text search natively with Django ORM.
2. **Modular Monolith:** One Django app per functional module (`common`, `accounts`, `problems`, `sponsors`, `teams`, `allocations`, `milestones`, `supervision`, `similarity`, `evaluations`, `archive`, `dashboards`). Cross-module collaboration happens through documented `services.py` functions, never direct cross-app ORM mutations.
3. **Path P1 (Django Templates + HTMX + Alpine.js + Tailwind CSS):** Minimizes dual-framework duplication while providing responsive interactive UX, alongside optional DRF `/api/v1/` endpoints documented with `drf-spectacular`.

## Consequences
- Single deployable application codebase with clear extraction seams.
- All business rules stay unit-testable in `services.py` without HTTP overhead.

