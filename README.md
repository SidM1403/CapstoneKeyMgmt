# Keystone: Capstone & Sponsored Project Governance Platform

<p align="center">
  <img src="static/images/lpu-logo.png" alt="LPU Seal" width="120" height="120" style="border-radius: 50%;" />
</p>

<p align="center">
  <strong>Autonomous Final-Year Capstone, Faculty R&D Brief, and Industry-Sponsored Project Operating System</strong><br />
  <em>Engineered for the School of Computer Science & Engineering, Lovely Professional University, Punjab (India)</em>
</p>

<p align="center">
  <a href="https://python.org"><img src="https://img.shields.io/badge/Python-3.12.8-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12" /></a>
  <a href="https://djangoproject.com"><img src="https://img.shields.io/badge/Django-5.1%20LTS-092E20?style=for-the-badge&logo=django&logoColor=white" alt="Django 5.1" /></a>
  <a href="https://postgresql.org"><img src="https://img.shields.io/badge/PostgreSQL-16.x-336791?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL 16" /></a>
  <a href="https://tailwindcss.com"><img src="https://img.shields.io/badge/Tailwind-3.4-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white" alt="Tailwind CSS" /></a>
  <a href="https://render.com"><img src="https://img.shields.io/badge/Deploy-Render.com-46E3B7?style=for-the-badge&logo=render&logoColor=black" alt="Render" /></a>
  <a href="https://www.w3.org/WAI/WCAG22/quickref/"><img src="https://img.shields.io/badge/Accessibility-WCAG%202.2%20AA-blueviolet?style=for-the-badge" alt="WCAG 2.2 AA" /></a>
</p>

---

## Executive Overview

**Keystone** is an enterprise-grade, multi-tenant academic and industrial governance platform engineered to orchestrate the complete lifecycle of university capstone projects. It unifies faculty research briefs, student preference bidding, company-sponsored grants, phase-gated milestone reviews, weekly supervision journals, automated originality audits, and double-blind viva defense examinations into a single, cryptographically audited platform.

Built specifically to meet NAAC A++, AICTE, and UGC accreditation standards, Keystone replaces ad-hoc spreadsheets and unversioned file uploads with deterministic algorithms and immutable institutional archives.

---

## Key Capabilities & System Features

### 1. Industry-Sponsored Problem Marketplace
- **Curated Research Catalog:** Verified industrial partners (Bharat AgriTech, Cognizant, IEEE, etc.) and university faculty post real-world challenges with committed research funding pools (e.g. ₹2,50,000+).
- **Grant Tranche Tracking:** Multi-stage sponsorship agreements, legal NDA approvals, and milestone-linked grant disbursement tracking with verified payment receipt proofs.
- **Strict Sponsor Firewall:** Industry liaisons track progress telemetry and deliver feedback without compromising academic grading independence.

### 2. Team Formation & Preference Bidding Protocol
- **Self-Enforcing Rosters:** Enforces strictly verified team sizes (3–4 members) across eligible university registration UIDs.
- **Ranked-Choice Bidding:** Teams author prioritized preference vectors over approved problem briefs ($P_1, P_2, \dots, P_k$).
- **Irreversible Cryptographic Lock:** Team leaders execute an irreversible lock protocol, generating an immutable hash before the allocation deadline.

### 3. Gale-Shapley Stable Allocation Solver
- **Pareto-Optimal Matching:** Implements the extended Gale-Shapley deferred acceptance algorithm to guarantee a stable, conflict-free match between teams and project briefs:
  $$\text{StableMatch}(T, P) \implies \nexists (t, p) \text{ such that } t \text{ prefers } p > \text{assigned}(t) \land p \text{ prefers } t > \text{assigned}(p)$$
- **Workload Balancing:** Enforces hard caps on faculty mentor allocations ($\text{Max} = 3 \text{ teams/supervisor}$) to eliminate mentor oversubscription.
- **Secondary Pool Buffer:** Automated exception queues route unmatched teams to fallback allocations with full coordinator audit trails.

### 4. 3-Stage Gated Milestone Progression
- **Progressive Checkpoint Gates:**
  1. **Phase 01 (Synopsis & System Architecture):** 20% weight — Problem formulation, UML models, and literature survey.
  2. **Phase 02 (Mid-Term Prototype & Benchmarking):** 30% weight — Functional repository verification and test suites.
  3. **Phase 03 (Final Thesis & Blind Viva Voce):** 50% weight — Production deployment, IEEE paper draft, and viva defense.
- **Deliverable Versioning:** Automatic SHA-256 checksum fingerprinting on `.pdf`, `.zip`, and code archives with revision history diffs.
- **Phase Gating:** Teams are strictly barred from advancing to Checkpoint $N+1$ until Checkpoint $N$ receives verified faculty sign-off.

### 5. Automated Similarity & Originality Engine
- **In-House Plagiarism Scanner:** Eliminates dependencies on expensive external commercial APIs by executing high-performance $k$-shingle MinHash text fingerprinting.
- **Jaccard Coefficient Similarity:** Scans student synopses and theses against previous years' university repositories:
  $$J(A, B) = \frac{|A \cap B|}{|A \cup B|}$$
- **Automated Threshold Flags:** Automatically clears reports with $<15\%$ similarity; flags submissions exceeding $15\%$ for coordinator review with highlighted matching passages.

### 6. Calibrated Double-Blind Viva Examination
- **Blind Scoring Matrices:** Internal and External examiners independently submit marks across standardized rubrics (Literature Survey, Architecture, Demo Execution, Code Quality, IEEE Paper).
- **Automatic Variance Detection:** The system continuously compares scores:
  $$\Delta = \left| \text{Score}_1 - \text{Score}_2 \right|$$
  If score divergence $\Delta > 15.00\%$, an automatic **Divergence Alert** triggers, routing the project to the HOD/Coordinator Moderation Console for calibration.

### 7. India DPDP Act 2023 Statutory Privacy Compliance
- **Consent-Driven Showcase:** Explicit cryptographic consent tracking before publishing student names, photos, or project artifacts to public galleries.
- **Data Portability:** One-click JSON data archive downloads conforming to India's Digital Personal Data Protection Act (Act No. 22 of 2023).

---

## Architectural Models & Data Flow

### Level 0: Context Data Flow Diagram

```mermaid
flowchart TD
    subgraph External_Actors["Stakeholders"]
        Student["Student / Team Lead"]
        Faculty["Faculty Guide / Supervisor"]
        Sponsor["Industry Corporate Sponsor"]
        Examiner["Viva Examiners (Internal & External)"]
        Coord["Project Coordinator / HOD"]
    end

    Keystone["Keystone Capstone Platform<br/>(Process 0.0)"]

    Student -->|"Team Roster, Ranked Bids,<br/>Versioned Deliverables"| Keystone
    Keystone -->|"Allocation Status, Milestone Gates,<br/>Viva Schedules, Final Marks"| Student

    Faculty -->|"Academic Briefs, Supervision Minutes,<br/>Milestone Approvals"| Keystone
    Keystone -->|"Mentee Deliverables, Turnitin Reports,<br/>Supervision Calendar"| Faculty

    Sponsor -->|"Industry Problem Statements,<br/>Grant Commitments"| Keystone
    Keystone -->|"Milestone Prototypes, Verified Outcomes,<br/>Recruiter Referral Pipeline"| Sponsor

    Examiner -->|"Blind Rubric Scores,<br/>Viva Defense Remarks"| Keystone
    Keystone -->|"Thesis PDF, Code Repos,<br/>Evaluation Rubrics"| Examiner

    Coord -->|"Marketplace Curation, Matching Triggers,<br/>Variance Moderation Overrides"| Keystone
    Keystone -->|"Audit Logs, Variance Divergence Alerts,<br/>Consolidated Mark Sheets"| Coord
```

### Level 1: System Operational Architecture

```mermaid
flowchart LR
    P1["1.0 Auth & Tenant RBAC"]
    P2["2.0 Problem & Bidding"]
    P3["3.0 Gale-Shapley Matching"]
    P4["4.0 Milestone & Supervision"]
    P5["5.0 Originality Scanning"]
    P6["6.0 Blind Viva Evaluation"]
    P7["7.0 Public Showcase"]

    D1[("D1: User & Tenant Store")]
    D2[("D2: Problem Marketplace")]
    D3[("D3: Allocations & Teams")]
    D4[("D4: Deliverables & Milestones")]
    D5[("D5: Thesis Fingerprints")]
    D6[("D6: Viva Rubric Scores")]

    P1 <-->|"Verify Identity"| D1
    P2 <-->|"Statements & Bids"| D2
    D2 -->|"Bid Vectors"| P3
    P3 -->|"Commit Allocations"| D3
    P4 <-->|"Versioned Files"| D4
    D4 -->|"Extract Text"| P5
    P5 <-->|"Fingerprint Index"| D5
    P5 -->|"Similarity Score"| D4
    P6 <-->|"Dual Examiner Marks"| D6
    D4 & D6 -->|"Approved Outcomes"| P7
```

---

## Role-Based Access Control (RBAC) Matrix

| Feature / Domain | Student | Faculty Guide | Coordinator | Examiner | Sponsor | HOD | Admin |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Browse Problem Marketplace** | Read | Read | Full | Read | Read | Read | Full |
| **Submit Industry Problem / Grant** | - | Propose | Review | - | Author | Endorse | Full |
| **Form Team & Submit Bids** | Full | - | Override | - | - | - | Full |
| **Run Gale-Shapley Allocation** | - | - | Execute | - | - | Approve | Full |
| **Submit Milestone Deliverable** | Write | - | - | - | - | - | Full |
| **Approve Milestone Checkpoint** | - | Review | Override | - | Advisory | - | Full |
| **Log Supervision Minutes** | View | Author | Audit | - | - | Audit | Full |
| **Originality / Similarity Scan** | View % | Full Diff | Full Diff | View | - | Full Diff | Full |
| **Submit Blind Viva Marks** | - | - | Moderate | Score | - | Finalize | Full |
| **Publish to Public Showcase** | Consent | Nominate | Approve | - | - | Endorse | Full |

---

## Technology Stack

| Layer | Component | Version / Description |
| :--- | :--- | :--- |
| **Backend Core** | Python & Django | Python 3.12.8 / Django 5.1 LTS |
| **API Framework** | Django REST Framework | DRF 3.15 + OpenAPI 3 Schema (drf-spectacular) |
| **Database** | PostgreSQL | PostgreSQL 16 (Neon Serverless / Supabase / AWS RDS) |
| **Caching & Rate Limit** | Redis | Redis 7.2 (Session Cache, Token Bucket Limiting) |
| **Static Delivery** | WhiteNoise | WhiteNoise 6.8 with Gzip & Brotli Manifest Compression |
| **Frontend Styling** | Tailwind CSS | Custom Institutional Theme (`#121212`, `#E8732A`, `#FAF7F2`) |
| **Reactivity** | Alpine.js & HTMX | Lightweight client-side modals, carousels, and SPA-like DOM swaps |
| **3D Kinetic Shader** | WebGL2 Canvas | Custom sliced harmonic wave visualization with dark/light transitions |
| **Authentication** | PBKDF2 + TOTP | 600,000 PBKDF2-SHA256 iterations + RFC 6238 Two-Factor Auth |
| **Testing Suite** | Pytest | Pytest 8.x, FactoryBoy, WCAG 2.2 AA Accessibility Audits |
| **Deployment** | Render.com & Gunicorn | Production Infrastructure via `render.yaml` & `deploy/build.sh` |

---

## Quick Start & Installation

### Option 1: 1-Click Free Cloud Deployment (Render.com + Neon)

1. Fork or push this repository to your GitHub account (`https://github.com/<your-username>/Keystone-Capstone`).
2. Log into [Render.com](https://render.com) &rarr; Click **New +** &rarr; Select **Blueprint**.
3. Choose your repository. Render reads [render.yaml](render.yaml) automatically:
   - Configures Python 3.12 environment.
   - Installs dependencies from `requirements/prod.txt`.
   - Collects static assets and sets up WhiteNoise caching.
   - Executes database migrations and seeds initial accounts.
4. Set the `DATABASE_URL` environment variable from your free [Neon.tech](https://neon.tech) PostgreSQL instance.
5. Click **Deploy Blueprint**. Your platform is live in ~3 minutes with free SSL!

---

### Option 2: Local Development Setup

#### Prerequisites
- Python 3.11 or 3.12 installed.
- Git installed.

#### Step-by-Step Instructions

1. **Clone the repository:**
   ```bash
   git clone https://github.com/SiddhantMaurya/Keystone-Capstone-Platform.git
   cd Keystone-Capstone-Platform
   ```

2. **Create and activate a virtual environment:**
   ```powershell
   # Windows PowerShell:
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1

   # macOS / Linux:
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements/dev.txt
   ```

4. **Initialize database & seed demo accounts:**
   ```bash
   python manage.py migrate
   python manage.py seed_data --with-demo-users
   ```

5. **Start the local development server:**
   ```bash
   python manage.py runserver
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser!

---

### Option 3: Docker Compose Setup

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_data
```
The application will be accessible at `http://localhost:8000` with MinIO storage at `http://localhost:9001`.

---

## Default Seeded Accounts for Testing

Running `python manage.py seed_data --with-demo-users` provisions the following sandbox accounts:

| Role | Username | Default Password | Access Scope |
| :--- | :--- | :--- | :--- |
| **System Admin** | `admin1` | `CapstoneDev#2026` | Full platform superuser, tenant administration |
| **Academic Coordinator** | `coordinator1` | `CapstoneDev#2026` | Marketplace curation, Gale-Shapley matching, score moderation |
| **Department HOD** | `hod1` | `CapstoneDev#2026` | Department-wide analytics, grade finalization, allocation overrides |
| **Faculty Supervisor** | `supervisor1` | `CapstoneDev#2026` | Mentee review queue, supervision logs, gate sign-offs |
| **Viva Examiner** | `examiner1` | `CapstoneDev#2026` | Double-blind oral defense grading matrix |
| **Student (Team Lead)** | `student1` | `CapstoneDev#2026` | Team formation, preference bidding, deliverable uploads |
| **Corporate Sponsor** | `sponsor1` | `CapstoneDev#2026` | Problem brief curation, grant commitment tracking |

---

## Automated Verification & Test Suites

Keystone includes comprehensive automated test coverage across models, services, RBAC firewalls, and WCAG AA accessibility:

```bash
# Run complete test suite:
pytest tests/ apps/ -q

# Run accessibility compliance tests:
pytest tests/a11y/ -q

# Run end-to-end lifecycle integration tests:
pytest tests/e2e/test_full_lifecycle_e2e.py -q
```

---

## Project Documentation & Deliverables

- **Software Requirements Specification (Markdown):** [docs/SRS_DOCUMENT.md](docs/SRS_DOCUMENT.md)
- **Microsoft Word CA-3 Report (.docx):** [docs/Keystone_Project_Report_CA3.docx](docs/Keystone_Project_Report_CA3.docx)
- **Database Entity-Relationship Diagram:** [docs/erd/schema.md](docs/erd/schema.md)
- **Permissions Matrix & Security Model:** [docs/permissions-matrix.md](docs/permissions-matrix.md)
- **Grading Firewall Specification:** [docs/grading-firewall-statement.md](docs/grading-firewall-statement.md)
- **Production Deployment Blueprint:** [render.yaml](render.yaml)

---

## Academic Accreditation Details

- **Course Code:** CSE499 / INT306 (Capstone Project & Software Systems Engineering)
- **Academic Term:** Autumn Term 2026
- **Institution:** School of Computer Science & Engineering, Lovely Professional University, Punjab (India)
- **Author / Lead Engineer:** Siddhant Maurya (Reg No: 12100000)

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.


---

## Academic Accreditation Details

- **Course Code:** CSE499 / INT306 (Capstone Project & Software Systems Engineering)
- **Academic Term:** Autumn Term 2026
- **Institution:** School of Computer Science & Engineering, Lovely Professional University, Punjab (India)
- **Author / Lead Engineer:** Siddhant Maurya (Reg No: 12100000)

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
