# Known Issues & Technical Debt Register (`P16 CapStoneMgmt`)

| ID | Area | Description | Severity | Planned Mitigation |
| :--- | :--- | :--- | :--- | :--- |
| **TD-01** | Frontend CSS Delivery | `templates/base.html` references Tailwind CSS and HTMX from CDN (`cdn.tailwindcss.com`, `unpkg.com`) for rapid iteration rather than precompiled static bundles. | Low | Compile Tailwind CLI output into `static/css/app.css` and vendor `htmx.min.js` locally in `static/js/` before strict offline/air-gapped campus deployment. |
| **TD-02** | Test Runner Search Engine Parity | Automated pytest suite executes against SQLite in-memory database (`config.settings.test`) where PostgreSQL `SearchVector` falls back to multi-field `icontains` queries. | Low | PostgreSQL 16 integration tests run in `.github/workflows/ci.yml` (`postgres:16-alpine` service container). |
| **TD-03** | Windows Local `msgfmt` Tooling | MinGW 32-bit `msgfmt.exe` on developer workstations hits Windows ASLR DLL relocation; `scripts/compile_mo.py` compiles `.po` -> `.mo` deterministically in pure Python. | Low | Docker / Linux CI images use GNU `gettext` (`msgfmt`), while `scripts/compile_mo.py` works cross-platform cleanly. |
| **TD-04** | External Similarity Runners | Default offline configuration uses `SIMILARITY_PROVIDER=builtin` token-shingle comparison; external `jplag` JAR and Stanford `moss` require institution credentials/JAR provisioning. | Informational | Configure `SIMILARITY_PROVIDER=jplag` or `moss` with `JPLAG_JAR_PATH` / `MOSS_USER_ID` per `docs/env-vars.md`. |
| **TD-05** | Repository Sync Token Validation | `ProjectRepositoryLink` encrypts access tokens cleanly at rest via Fernet; live GitHub/GitLab API calls in Celery workers gracefully degrade if offline or rate-limited. | Informational | Configure Celery Beat retry backoff and institutional GitHub App installation tokens in production. |

