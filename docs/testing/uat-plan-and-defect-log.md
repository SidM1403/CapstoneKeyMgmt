# UAT Plan & Defect Log (`P16 CapStoneMgmt`)

## UAT Acceptance Matrix (8 Core Journeys)

| Journey ID | Scenario & Primary Roles | Verification Method | Status |
| :--- | :--- | :--- | :--- |
| **UAT-01** | Faculty/Sponsor submits Problem Statement -> Coordinator curates, approves, publishes to Marketplace | `tests/e2e/test_full_lifecycle_e2e.py`, `apps/problems/tests/` | Passed |
| **UAT-02** | Student creates team -> invites peer -> peer accepts -> Coordinator locks team -> ranked preferences saved | `tests/e2e/test_full_lifecycle_e2e.py`, `apps/teams/tests/` | Passed |
| **UAT-03** | Coordinator previews Dry-Run allocation -> commits bipartite solver assignment cleanly with AuditLog | `tests/e2e/test_full_lifecycle_e2e.py`, `apps/allocations/tests/` | Passed |
| **UAT-04** | Student submits versioned deliverable -> Similarity pipeline flags peer lexical overlap -> Coordinator clears/confirms | `tests/e2e/test_full_lifecycle_e2e.py`, `apps/similarity/tests/` | Passed |
| **UAT-05** | Multi-examiner viva scoring -> divergence >15% triggers pending Moderation -> Coordinator records final reconciled score | `tests/e2e/test_full_lifecycle_e2e.py`, `apps/evaluations/tests/` | Passed |
| **UAT-06** | External Sponsor Grading Firewall blocks HTML views, PDF/Excel exports, and REST APIs (`403`) + public showcase omits grades | `apps/evaluations/tests/test_grading_firewall.py`, `tests/e2e/test_full_lifecycle_e2e.py` | Passed |
| **UAT-07** | Institutional Archive entry created -> private showcase returns `404` -> public toggle with `restricted_fields` immediately invalidates cache and redacts sponsor/repo/report | `apps/archive/tests/test_archive_showcase.py`, `tests/e2e/test_full_lifecycle_e2e.py` | Passed |
| **UAT-08** | Sponsor onboards (encrypted Tax ID) -> verified by Coordinator -> PDF Sponsorship Agreement & payment tranches tracked through `Paid` | `apps/sponsors/tests/test_sponsors.py`, `tests/e2e/test_full_lifecycle_e2e.py` | Passed |
| **UAT-09** | Language switching (`en` / `hi` / `pa`) via `/i18n/setlang/` using compiled `.mo` catalogs | `tests/e2e/test_i18n_and_security_headers.py` | Passed |
| **UAT-10** | WCAG 2.2 AA structural landmarks (`lang`, skip link, `<main>`, single `<h1>`, labeled form controls) | `tests/a11y/test_wcag_templates.py` | Passed |

## Defect Log (Discovered & Resolved During Phase 8 Hardening)

| Defect ID | Description | Root Cause | Fix & Verification | Status |
| :--- | :--- | :--- | :--- | :--- |
| **DEF-01** | `encrypt_value` raised `TypeError: argument of type 'NoneType' is not iterable` when `settings.SETTINGS_MODULE` was `None` under direct `pytest-django` runs. | `apps/common/fields.py` checked `"test" not in settings.SETTINGS_MODULE` without null-coalescing or reading `DJANGO_SETTINGS_MODULE` env fallback. | Updated `_get_fernet()` in `apps/common/fields.py` to coerce `(settings.SETTINGS_MODULE or os.environ.get("DJANGO_SETTINGS_MODULE", ""))`; verified by full `pytest` + E2E run. | Closed |
| **DEF-02** | MinGW 32-bit `msgfmt.exe` on Windows dev machines failed with DLL relocation error while compiling `.po` files. | Legacy 32-bit MinGW toolchain incompatibility with Windows ASLR. | Added cross-platform pure-Python compiler `scripts/compile_mo.py` generating valid GNU `.mo` binaries for `en`, `hi`, and `pa`; verified via `test_i18n_set_language_and_compiled_catalogs`. | Closed |

