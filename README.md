<div align="center">

<img src="static/images/lpu-logo.png" alt="LPU Seal" width="96" height="96" />

# Keystone

### University Capstone & Sponsored Project Governance Platform

*Built for the School of Computer Science & Engineering, Lovely Professional University (LPU)*

[![Live Demo](https://img.shields.io/badge/Live%20Site-Render-E8732A?style=for-the-badge&logo=render&logoColor=white)](https://keystone-capstone-platform.onrender.com)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Django](https://img.shields.io/badge/Django-5.2-092E20?style=for-the-badge&logo=django&logoColor=white)](https://djangoproject.com)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-Warm%20Editorial%20UI-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)](https://tailwindcss.com)
[![WCAG 2.2 AA](https://img.shields.io/badge/Accessibility-WCAG%202.2%20AA-6D28D9?style=for-the-badge)](https://www.w3.org/WAI/WCAG22/quickref/)

[Live Platform](https://keystone-capstone-platform.onrender.com) · [Public Showcase](https://keystone-capstone-platform.onrender.com/showcase/) · [Problem Marketplace](https://keystone-capstone-platform.onrender.com/problems/) · [Quick Start](#-quick-start-local-setup)

</div>

---

## What Is Keystone?

**Keystone** is an all-in-one web platform that manages university final-year capstone projects from **day one to final graduation archive**—replacing scattered spreadsheets, email threads, and unversioned PDFs with one structured system.

Whether you are a **student** forming a team, a **faculty guide** tracking weekly progress, an **industry sponsor** funding a real-world problem, or an **examiner** grading a viva defense, Keystone gives every stakeholder a dedicated workspace with strict privacy and academic fairness built in.

### Highlights at a Glance

| Area | What Keystone Does |
| :--- | :--- |
| **Dual-Theme Editorial UI** | Comfortable **Dark Mode** and warm-parchment **Light Mode**, `⌘K` Command Palette, and multi-language UI support. |
| **Problem Marketplace** | Faculty and verified industry sponsors publish real-world problem statements; coordinators curate and open them for student teams. |
| **Smart Team Allocation** | Teams rank their preferred projects, and Keystone's **Min-Cost Max-Flow** solver matches teams fairly while balancing supervisor workloads. |
| **Gated Milestones & Versioning** | 3-stage milestone checkpoints with **immutable deliverable versions** and **SHA-256** file fingerprints. |
| **Built-in Plagiarism Check** | Scans submissions against institutional archives using **60% Cosine + 40% Jaccard 3-shingle** similarity (25% default threshold). |
| **Blind Viva & Moderation** | Internal and external examiners grade independently; if scores diverge by **>15%**, a moderation ticket opens automatically. |
| **Sponsor Grading Firewall** | External sponsors can view progress and outcomes, but are strictly blocked from seeing internal grades or rubrics. |
| **Institutional Archive & Showcase** | Completed projects are archived permanently and—with consent & optional field redaction—published to the **Public Showcase**. |

---

## How Keystone Works (End-to-End Flow)

```mermaid
flowchart LR
    A["1. Problem Submission<br/>Faculty & Sponsors"] --> B["2. Curation & Marketplace<br/>Coordinator"]
    B --> C["3. Team & Ranked Bids<br/>Students (3–4 members)"]
    C --> D["4. Fair Allocation Solver<br/>Min-Cost Max-Flow"]
    D --> E["5. Milestones & Logs<br/>Weekly Supervision"]
    E --> F["6. Similarity Scan<br/>Cosine + Jaccard"]
    F --> G["7. Blind Viva Grading<br/>Variance Check (>15%)"]
    G --> H["8. Archive & Showcase<br/>Public Portfolio"]
```

1. **Publish & Curate Problems** — Sponsors and faculty submit project briefs; coordinators review and publish them to the Problem Marketplace.
2. **Form Teams & Bid** — Students form teams, lock their rosters, and submit ranked project preferences.
3. **Run Fair Allocation** — Coordinators run the allocation solver to assign projects and balance faculty mentor loads.
4. **Track Milestones & Supervision** — Teams upload versioned deliverables (`v1`, `v2`, ...) while supervisors log weekly meetings and approve milestone gates.
5. **Check Originality** — Submissions are fingerprinted and scanned for similarity before evaluation.
6. **Evaluate Blindly** — Examiners score rubrics independently; large score differences trigger HOD/Coordinator moderation.
7. **Archive & Showcase** — Final projects enter the institutional archive and can be published to `/showcase/` with field-level privacy controls.

---

## User Roles & Workspaces

| Role | Primary Responsibilities |
| :--- | :--- |
| **Student** | Browse marketplace, form a team, rank preferences, upload versioned deliverables, view feedback |
| **Faculty Supervisor** | Propose academic briefs, log weekly supervision notes, review & approve milestone checkpoints |
| **Coordinator** | Curate problems, onboard sponsors, run allocation solver, review similarity flags, moderate scores |
| **Examiner** | Grade assigned teams blindly on standardized rubrics and record viva outcomes |
| **Corporate Sponsor** | Submit industry problem statements, manage agreements/grants, view non-graded progress digests |
| **Department HOD** | Monitor department-wide analytics, supervisor load, examiner variance, and final outcomes |
| **System Admin** | Manage institution tenants, users, roles, and audit logs |

---

## Tech Stack

- **Backend:** Python, Django 5.2, Django REST Framework (`drf-spectacular` OpenAPI)
- **Frontend:** Django Templates, Tailwind CSS, Alpine.js, HTMX, WebGL2 (`SlicedWaves`)
- **Database & Storage:** PostgreSQL (production) / SQLite (local dev), WhiteNoise static delivery
- **Security & Privacy:** Multi-tenant `InstitutionScopedModel`, RBAC via Django Groups, TOTP 2FA, Fernet field encryption, SHA-256 upload validation, immutable `AuditLog`
- **Testing & Quality:** `pytest`, `ruff`, FactoryBoy, WCAG 2.2 AA template & Playwright accessibility checks

---

## Quick Start (Local Setup)

### 1. Clone the repository
```bash
git clone https://github.com/SidM1403/CapstoneKeyMgmt.git
cd CapstoneKeyMgmt
```

### 2. Create a virtual environment & install dependencies
```powershell
# Windows PowerShell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements/dev.txt
```
```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements/dev.txt
```

### 3. Migrate & seed demo data
```bash
python manage.py migrate
python manage.py seed_data --with-demo-users
```

### 4. Run the server
```bash
python manage.py runserver
```
Visit **`http://127.0.0.1:8000`** in your browser.

<details>
<summary><strong>Demo Accounts (created by <code>seed_data --with-demo-users</code>)</strong></summary>

| Role | Username | Password |
| :--- | :--- | :--- |
| **System Admin** | `admin1` | `CapstoneDev#2026` |
| **Coordinator** | `coordinator1` | `CapstoneDev#2026` |
| **Department HOD** | `hod1` | `CapstoneDev#2026` |
| **Supervisor** | `supervisor1` | `CapstoneDev#2026` |
| **Examiner** | `examiner1` | `CapstoneDev#2026` |
| **Student** | `student1` | `CapstoneDev#2026` |
| **Sponsor** | `sponsor1` | `CapstoneDev#2026` |

</details>

---

## Running Tests & Linting

```bash
# Lint & format check
ruff check .
ruff format --check .

# Full test suite
pytest -q

# Accessibility checks
pytest tests/a11y/test_wcag_templates.py -v
```

---

## Documentation

- [Software Requirements Specification](docs/SRS_DOCUMENT.md)
- [Database Schema (ERD)](docs/erd/schema.md)
- [Permissions Matrix](docs/permissions-matrix.md)
- [Grading Firewall Statement](docs/grading-firewall-statement.md)
- [Render Deployment Blueprint](render.yaml)

---

## License

Licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
