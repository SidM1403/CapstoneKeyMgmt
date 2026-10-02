# Load, Security & Accessibility Verification Report (`P16 CapStoneMgmt`)

## 1. Automated Dependency & Django Security Verification (Executed)

| Check | Command | Observed Result |
| :--- | :--- | :--- |
| **Dependency Vulnerability Audit** | `.venv\Scripts\pip-audit.exe -r requirements\base.txt` | **Exited `0`: `No known vulnerabilities found`** |
| **Production Security Check** | `manage.py check --deploy --settings=config.settings.production` | **Exited `0`: `0` errors** (`0` security warnings; 5 `drf_spectacular.W001` OpenAPI schema hints only) |
| **HTTP Security Header Tests** | `pytest tests/e2e/test_i18n_and_security_headers.py` | Verified `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cross-Origin-Opener-Policy: same-origin`, and strict production SSL/HSTS/cookie flags |
| **Sponsor Grading Firewall Tests** | `pytest apps/evaluations/tests/test_grading_firewall.py tests/e2e/test_full_lifecycle_e2e.py` | **Passed:** External sponsor receives `403 Forbidden` across all evaluation HTML views, exports, and REST API endpoints |
| **Static Analysis & Formatting** | `ruff check .` & `ruff format --check .` | `All checks passed!`, `239 files already formatted` |
| **Full Suite & Coverage** | `pytest --cov=apps --cov-fail-under=70` | **`98 passed, 1 skipped` in `43.23s`; `85.50%` total coverage** (`1` Playwright test intentionally skipped without `RUN_E2E=1`) |

## 2. Dynamic Security (OWASP ZAP) Configuration
- **Script:** [zap-baseline.sh](../../deploy/security/zap-baseline.sh) runs `ghcr.io/zaproxy/zaproxy:stable zap-baseline.py` against a live staging/production container target.
- **Hardening Controls Verified in Repository:**
  - TLS 1.2/1.3, HSTS (`max-age=31536000; includeSubDomains`), CSP, `X-Frame-Options: DENY`, and `server_tokens off` configured in [nginx.conf](../../deploy/nginx/nginx.conf).
  - PII & secret scrubbing filter (`apps.common.logging.SensitiveDataFilter`) active across JSON logs.
  - Field-level Fernet encryption (`EncryptedCharField` / `EncryptedTextField`) active on sponsor tax IDs, payment reference notes, and repository tokens.
- **Note:** Live container DAST execution via Docker daemon should be run against the deployed staging host prior to institutional go-live.

## 3. Load Testing Harness & Performance Targets
- **Harness:** [locustfile.py](../../tests/load/locustfile.py) models concurrent `PublicShowcaseVisitor` (showcase HTML/API + `/health/`) and `AuthenticatedCapstoneUser` (login + marketplace search + milestone board + team dashboard + `/api/v1/dashboards/overview/`) sessions.
- **Architecture Performance Safeguards Implemented:**
  - PgBouncer transaction pooling (`max_client_conn = 200`, `default_pool_size = 25`) in [pgbouncer.ini](../../deploy/pgbouncer/pgbouncer.ini).
  - Redis showcase detail/list caching with instant invalidation on `ShowcasePermission` updates (`apps.archive.cache`).
  - `select_related` / `prefetch_related` query optimization across examiner evaluation queues and dashboards.
- **SLA Targets (for staging Locust benchmark execution):**
  - Read endpoints p95 < `400 ms` at `100` concurrent users.
  - Write endpoints p95 < `800 ms` under `0%` unexpected `5xx` error rate.

## 4. Accessibility (WCAG 2.2 AA) & Localisation Verification
- **Executed Structural Compliance (`tests/a11y/test_wcag_templates.py`):** Verified `14/14` template & form assertions (`<html lang>`, single `<h1>`, skip link `#main-content`, `<main id="main-content">`, `<header>`, `<nav>`, `<footer>`, viewport meta, explicit `<label>` + CSRF on login).
- **Browser `axe-core` Runner (`tests/e2e/test_playwright_axe_e2e.py`):** Wired into `.github/workflows/ci.yml` (`e2e-browser` job with `RUN_E2E=1`).
- **Multi-Language Support (`tests/e2e/test_i18n_and_security_headers.py`):** Verified `/i18n/setlang/` switching across English (`en`), Hindi (`hi`), and Punjabi (`pa`) backed by `.mo` catalogs compiled via [compile_mo.py](../../scripts/compile_mo.py).

