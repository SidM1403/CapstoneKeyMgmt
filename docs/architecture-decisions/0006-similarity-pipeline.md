# ADR 0006: Async Similarity Detection Pipeline (`builtin` + JPlag / MOSS Adapters)

- **Status:** Accepted
- **Date:** 2026-11-12
- **Phase:** 5 (Supervision & Async Similarity Pipeline)

## Context
Student deliverable submissions (`.zip`, `.tar.gz`, `.pdf`, `.docx`, `.txt`, code files) require automated similarity / plagiarism screening against peer team deliverables in the same institution without blocking HTTP upload requests. Academic institutions also have varying availability of external engines (JPlag JAR, Stanford MOSS user ID).

## Decision
Implemented in `apps/similarity/`:
1. **Asynchronous Worker Execution (`apps/similarity/tasks.py`):**
   - Deliverable submissions optionally enqueue `run_similarity_check_task` via Celery (`Redis` broker) or run synchronously when triggered by coordinators (`similarity:trigger`, `/api/v1/similarity/`).
2. **Pluggable Provider Strategy (`apps/similarity/engines.py` & `services.py`):**
   - `SIMILARITY_PROVIDER=builtin` (default): Built-in AST/token-shingle & Jaccard/n-gram comparison engine extracting source/text tokens from zip archives, text files, and extracted document streams (zero external network dependency, runs in isolated workers).
   - Optional `jplag` (`JPLAG_JAR_PATH`) and `moss` (`MOSS_USER_ID`) adapters isolated behind `SIMILARITY_RUNNER_TIMEOUT` subprocess wrappers.
3. **Immutable Report & Human-in-the-Loop Triage:**
   - Stores `SimilarityReport` (`max_score`, `threshold`, `flagged`, `matched_pairs` JSON, JSON report artifact download) without ever automatically penalizing grades.
   - Coordinators triage flagged reports cleanly (`CLEARED` or `CONFIRMED_PLAGIARISM`) via `review_similarity_report()` with mandatory audit logging (`AuditLog`) and team notifications.

## Consequences
- **Positive:** Zero HTTP latency impact on deliverable uploads, works out-of-the-box offline with `builtin`, cleanly upgradable to JPlag/MOSS without model or API changes, keeps academic review strictly human-mediated.

