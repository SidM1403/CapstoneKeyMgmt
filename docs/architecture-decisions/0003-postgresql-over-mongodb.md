# ADR 0003: PostgreSQL 16 as Unified Transactional, Search & JSONB Store

- **Status:** Accepted
- **Date:** 2026-11-12
- **Phase:** 0–7 (Core Platform & Institutional Archive)

## Context
CapStoneMgmt requires strict ACID integrity across team locks, deterministic solver allocations, multi-examiner grade locks, payment milestones, immutable `AuditLog` append trails, full-text search across curated problem statements and institutional archives, and flexible schema extensions (rubric criteria, problem required skills, showcase redaction lists, outcomes).

## Decision
We standardize on **PostgreSQL 16** as the sole primary datastore (with Django's ORM and `django.contrib.postgres` `SearchVectorField` / `GinIndex` for PostgreSQL runtime, plus pure-Python fallback querysets when executed on SQLite test runners).

- Relational foreign keys and `UniqueConstraint` / `CheckConstraint` enforce single active team membership, one allocation per team/problem, unique deliverable version numbers, and single-row viva evaluations per `(allocation, examiner, rubric)`.
- `JSONField` (`GIN`-indexed where appropriate) handles semi-structured rubric criteria (`Rubric.criteria`), rubric score breakdowns (`Evaluation.scores`), similarity pair breakdowns (`SimilarityReport.matched_pairs`), and archive outcomes (`ArchiveEntry.outcomes`).
- `SearchVector` / `icontains` queries power sub-second institutional archive search (`archive:list`, `/api/v1/archive/`) without deploying Elasticsearch or MongoDB.

## Consequences
- **Positive:** Zero dual-write synchronization bugs, single backup/restore boundary (`pg_dump` / `pg_restore`), transactional `select_for_update()` locking across solver runs and grade locks, lower operational footprint under PgBouncer connection pooling.
- **Trade-offs:** Document-centric extensions rely on validated `JSONField` schemas rather than schemaless Mongo collections.

