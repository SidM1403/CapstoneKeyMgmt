# ADR 0004: Deterministic Fair Allocation Solver (`scipy.optimize.linear_sum_assignment` + Greedy Fallback)

- **Status:** Accepted
- **Date:** 2026-11-12
- **Phase:** 3 (Team Formation & Project Allocation)

## Context
Allocating student teams to capacity-constrained faculty/sponsored problem statements and balancing supervisor load requires a deterministic, auditable algorithm that maximizes student preference satisfaction while respecting team size bounds and problem slot capacities.

## Decision
Implemented in `apps/allocations/solver.py` and invoked via `apps/allocations/services.py:run_allocation`:
1. **Optimal Bipartite Cost Matrix:** Uses `scipy.optimize.linear_sum_assignment` (Hungarian algorithm) over expanded problem capacity slots (`cost = rank^2` for ranked choices `1..N`, large penalty for optional unranked fallback when `allow_unranked_fallback=True`, or forbidden infinity when fallback is disabled).
2. **Deterministic Tie-Breaking:** Candidate teams and problems are ordered deterministically by primary key/timestamps (`created_at`, `id`), ensuring repeatable dry-run previews and committed allocations on identical input snapshots.
3. **Graceful Pure-Python Fallback:** If `scipy` is unavailable in minimal test containers, the solver falls back to a deterministic greedy rank-ordered assignment over remaining slots.
4. **Manual Override & Audit Trail:** Coordinators preview via `dry_run=True` (zero DB writes) before committing atomically inside `transaction.atomic()`, with post-commit manual swaps via `adjust_allocation()` writing immutable `AuditLog` entries.

## Consequences
- **Positive:** 100% deterministic fairness, globally minimum total preference dissatisfaction cost, full support for multi-slot problems and size constraints, complete auditability.
- **Trade-offs:** Preference updates after commit require an explicit coordinator adjustment (`adjust_allocation`).

