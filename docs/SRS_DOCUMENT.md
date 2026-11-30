# Keystone: Capstone & Sponsored Project Management Platform
## Software Requirements Specification (SRS)

**Course Code:** CSE499 / INT306  
**Course Name:** Capstone Project & Software Systems Engineering  
**Student Name:** Siddhant Maurya  
**Student Registration Number:** 12100000 *(Replace with your University UID)*  
**Institution:** School of Computer Science & Engineering, Lovely Professional University, Punjab (India)  
**Prepared for:** Continuous Assessment 3 (CA-3)  
**Academic Term:** Autumn Term 2026  
**Date of Submission:** November 30, 2026  

---

## Table of Contents
- [Revision History](#revision-history)
- [1. Introduction](#1-introduction)
  - [1.1 Purpose](#11-purpose)
  - [1.2 Scope](#12-scope)
  - [1.3 Definitions, Acronyms, and Abbreviations](#13-definitions-acronyms-and-abbreviations)
  - [1.4 References](#14-references)
  - [1.5 Overview](#15-overview)
- [2. General Description](#2-general-description)
  - [2.1 Product Perspective](#21-product-perspective)
  - [2.2 Product Functions](#22-product-functions)
  - [2.3 User Characteristics](#23-user-characteristics)
  - [2.4 General Constraints](#24-general-constraints)
  - [2.5 Assumptions and Dependencies](#25-assumptions-and-dependencies)
- [3. Specific Requirements](#3-specific-requirements)
  - [3.1 External Interface Requirements](#31-external-interface-requirements)
    - [3.1.1 User Interfaces](#311-user-interfaces)
    - [3.1.2 Hardware Interfaces](#312-hardware-interfaces)
    - [3.1.3 Software Interfaces](#313-software-interfaces)
    - [3.1.4 Communications Interfaces](#314-communications-interfaces)
  - [3.2 Functional Requirements](#32-functional-requirements)
    - [3.2.1 Multi-Tenant Role-Based Access Control & Two-Factor Authentication](#321-multi-tenant-role-based-access-control--two-factor-authentication)
    - [3.2.2 Industry-Sponsored Problem Marketplace & Sponsor Onboarding](#322-industry-sponsored-problem-marketplace--sponsor-onboarding)
    - [3.2.3 Team Formation, Preference Bidding & Lock Protocol](#323-team-formation-preference-bidding--lock-protocol)
    - [3.2.4 Deterministic Gale-Shapley Matching & Allocation Engine](#324-deterministic-gale-shapley-matching--allocation-engine)
    - [3.2.5 Gated Milestone Lifecycle & Versioned Deliverable Submission](#325-gated-milestone-lifecycle--versioned-deliverable-submission)
    - [3.2.6 Weekly Faculty Supervision Logs & Audit Trail](#326-weekly-faculty-supervision-logs--audit-trail)
    - [3.2.7 Automated Originality Checking & Similarity Scanning](#327-automated-originality-checking--similarity-scanning)
    - [3.2.8 Blinded Dual-Examiner Viva Defense & Score Moderation](#328-blinded-dual-examiner-viva-defense--score-moderation)
    - [3.2.9 Institutional Archive & Public Showcase Platform](#329-institutional-archive--public-showcase-platform)
    - [3.2.10 DPDP Act Compliance & Data Privacy Management](#3210-dpdp-act-compliance--data-privacy-management)
  - [3.5 Non-Functional Requirements](#35-non-functional-requirements)
    - [3.5.1 Performance](#351-performance)
    - [3.5.2 Reliability](#352-reliability)
    - [3.5.3 Availability](#353-availability)
    - [3.5.4 Security](#354-security)
    - [3.5.5 Maintainability](#355-maintainability)
    - [3.5.6 Portability](#356-portability)
  - [3.7 Design Constraints](#37-design-constraints)
  - [3.9 Other Requirements](#39-other-requirements)
- [4. Analysis Models](#4-analysis-models)
  - [4.1 Data Flow Diagrams (DFD)](#41-data-flow-diagrams-dfd)
    - [4.1.1 Level 0: Context Diagram](#411-level-0-context-diagram)
    - [4.1.2 Level 1: System Operational DFD](#412-level-1-system-operational-dfd)
    - [4.1.3 Level 2: Core Subsystem DFDs](#413-level-2-core-subsystem-dfds)
- [5. GitHub Link](#5-github-link)
- [6. Deployed Link](#6-deployed-link)

---

## Revision History

| Version | Date | Author(s) | Description / Key Changes |
| :--- | :--- | :--- | :--- |
| **0.1.0** | 14-Nov-2026 | Siddhant Maurya | Initial architectural requirements draft, scope definition, and institutional domain modeling. |
| **0.5.0** | 20-Nov-2026 | Siddhant Maurya | Added Gale-Shapley matching specifications, milestone governance gates, and RBAC schemas. |
| **0.9.0** | 26-Nov-2026 | Siddhant Maurya | Incorporated Turnitin similarity scanning algorithms, dual-examiner viva moderation, and DPDP Act compliance. |
| **1.0.0** | 30-Nov-2026 | Siddhant Maurya | Final IEEE-compliant SRS release for Continuous Assessment 3 (Autumn 2026) defense. |

---

## 1. Introduction

### 1.1 Purpose
This Software Requirements Specification (SRS) establishes the complete functional, non-functional, behavioral, and structural requirements for **Keystone**, an enterprise-grade multi-tenant web application engineered specifically for Lovely Professional University (LPU). Keystone manages the end-to-end lifecycle of undergraduate and postgraduate Capstone projects, faculty-mentored R&D briefs, and industry-sponsored corporate challenges.

The intended audience for this document comprises:
- **Software Developers and Architecture Teams:** For implementation, API contracts, and database schema alignment.
- **Academic Evaluation Committees & Course Evaluators:** For evaluating Continuous Assessment (CA-3) compliance against institutional standards.
- **LPU Department Project Coordinators and HODs:** To verify alignment with academic governance, NAAC A++ accreditation mandates, and AICTE capstone rubrics.
- **Industry Sponsors and Quality Assurance Testers:** To evaluate system boundaries, security guarantees, and user acceptance criteria.

### 1.2 Scope
- **Product Identification:** *Keystone: Capstone & Sponsored Project Platform (LPU Edition)*.
- **Product Capabilities:**
  - Provides a centralized problem marketplace supporting company-sponsored grants and faculty research tracks.
  - Automates peer team formation with self-enforcing member limits (3 to 4 students) and leader authorization locks.
  - Implements a fair, deterministic matching algorithm (extended Gale-Shapley college admissions protocol) to match student preference bids to curated project statements while strictly load-balancing faculty supervision quotas.
  - Enforces a 3-checkpoint milestone progression (Synopsis & Architecture, Mid-Term Prototype & Benchmark, Final Thesis & Blinded Viva Defense).
  - Integrates automated originality scanning using shingled n-gram Jaccard and cosine similarity against an institutional thesis repository.
  - Orchestrates dual-blind viva examinations with automated score variance detection (>15% divergence threshold) and coordinator moderation workflows.
  - Publishes verified project outcomes to a public accredited showcase for recruiter discovery and institutional archival.
  - Ensures compliance with India's Digital Personal Data Protection (DPDP) Act 2023 with cryptographic consent tracking and data portability.
- **Explicit System Exclusions (What the Product Will Not Do):**
  - Keystone does not process credit card transactions or banking payouts directly; it records committed grant tranches and tracks bank transfer proof hashes.
  - Keystone does not replace the university's main ERP for overall semester grade transcripts; it exports signed semester viva marks directly to university databases via standard CSV/JSON endpoints.

### 1.3 Definitions, Acronyms, and Abbreviations
- **AICTE:** All India Council for Technical Education.
- **Gale-Shapley Algorithm:** A mathematical algorithm for finding a stable matching between two sets of agents with ordered preferences.
- **DPDP Act:** Digital Personal Data Protection Act, 2023 (Republic of India).
- **HTMX:** Hypertext Markup Language extension library enabling dynamic, server-driven asynchronous interactions without heavy client-side JavaScript frameworks.
- **MFA / TOTP:** Multi-Factor Authentication / Time-based One-Time Password algorithm (RFC 6238).
- **NAAC:** National Assessment and Accreditation Council.
- **RBAC:** Role-Based Access Control.
- **SRS:** Software Requirements Specification.
- **Turnitin-Equivalent Scanner:** Internal n-gram document fingerprinting engine that detects academic verbatim copying and structural similarity.
- **Viva Voce:** Oral examination where students defend their project deliverables before academic examiners.
- **WCAG 2.2 AA:** Web Content Accessibility Guidelines Level Double-A.

### 1.4 References
1. IEEE Std 830-1998: *IEEE Recommended Practice for Software Requirements Specifications*, IEEE Computer Society, 1998.
2. AICTE Model Curriculum for Undergraduate Degree in Engineering & Technology, Vol. I & II, All India Council for Technical Education, New Delhi.
3. Digital Personal Data Protection Act, Act No. 22 of 2023, Ministry of Law and Justice, Government of India.
4. Gale, D., & Shapley, L. S. (1962). *College Admissions and the Stability of Marriage*. The American Mathematical Monthly, 69(1), 9–15.
5. Django 5.1 Documentation, Django Software Foundation, 2026 (`https://docs.djangoproject.com/`).
6. RFC 6238: *TOTP: Time-Based One-Time Password Algorithm*, Internet Engineering Task Force (IETF).

### 1.5 Overview
The remainder of this specification is organized into five comprehensive sections:
- **Section 2 (General Description):** Details high-level product perspective, user personas, physical constraints, and architectural assumptions.
- **Section 3 (Specific Requirements):** Formulates formal, prioritized, and testable functional requirements (Section 3.2), interface specifications (Section 3.1), and measurable non-functional requirements (Section 3.5).
- **Section 4 (Analysis Models):** Presents complete multi-level Data Flow Diagrams (Context Level 0, Operational Level 1, and Subsystem Level 2 DFDs).
- **Sections 5 & 6:** Provide the active open-source GitHub repository and production live deployment URLs.

---

## 2. General Description

### 2.1 Product Perspective
Keystone operates as an autonomous, self-contained multi-tenant web application designed to integrate into the Lovely Professional University technical computing ecosystem. It replaces disjointed Google Forms, manual spreadsheets, email-based report submissions, and uncalibrated viva spreadsheets with a unified, cryptographically audited governance portal.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        LPU CAMPUS COMPUTING ECOSYSTEM                  │
├─────────────────┬──────────────────────────────────┬───────────────────┤
│ Institutional   │   KEYSTONE GOVERNANCE PLATFORM   │ External Entities │
│ Infrastructure  │                                  │                   │
│                 │  ┌────────────────────────────┐  │ • Corporate       │
│ • Student UMS   │  │ Multi-Tenant Django Engine │  │   Sponsors        │
│   Credentials   │  │ Gale-Shapley Matching Solv.│  │ • Industry Jury   │
│ • Departmental  │  │ Turnitin Similarity Engine │  │ • Recruiters &    │
│   Curriculum    │  │ DPDP Cryptographic Vault   │  │   Public Showcase │
│ • LPU Mail Svc  │  └────────────────────────────┘  │ • AICTE Audits    │
└─────────────────┴──────────────────────────────────┴───────────────────┘
```

### 2.2 Product Functions
Keystone provides seven core macroscopic application functions:
1. **Curated Problem Statement Marketplace:** Enables faculty guides and verified company sponsors to author structured project briefs with grant allocation tracking.
2. **Deterministic Allocation Matching:** Executes student preference bidding through the Gale-Shapley stable allocation algorithm with strict faculty mentor load limits.
3. **Gated 3-Stage Milestone Review:** Enforces staged deliverable reviews (Synopsis, Prototype, Final Thesis) where teams cannot progress without verified approval gates.
4. **Supervision Meeting Journal:** Logs bi-weekly student-mentor supervision minutes with supervisor signatures and timestamped audit logs.
5. **Academic Similarity & Integrity Engine:** Scans submitted documents against previous years' repositories to flag code and text plagiarism.
6. **Calibrated Dual-Examiner Rubric Viva:** Blindly aggregates marks from two independent examiners and raises automatic variance flags if divergence exceeds 15.00%.
7. **Institutional Repository & Public Showcase:** Clears accredited outcomes for public reading, enabling students to showcase verified portfolios to tech recruiters.

### 2.3 User Characteristics
The system supports seven distinct institutional user classes:

| User Class | Technical Competence | Key Responsibilities |
| :--- | :--- | :--- |
| **Student** | Intermediate | Forms teams, bids on problem statements, uploads deliverables, tracks milestones, attends viva. |
| **Faculty Supervisor** | Advanced | Proposes academic briefs, logs supervision minutes, reviews milestone submissions, endorses deliverables. |
| **Project Coordinator** | Expert | Curates problem marketplace, triggers allocation solver, configures viva dates, resolves scoring divergences. |
| **Viva Examiner** | Advanced | Evaluates final thesis submissions, scores oral defenses against calibrated rubrics without seeing peer scores. |
| **Industry Sponsor** | Basic to Intermediate | Submits industrial problem statements, reviews milestone deliverables, tracks grant disbursement status. |
| **Head of Department (HOD)** | Intermediate | Reviews department-wide metrics, overrides contentious allocations, signs off on moderated viva grades. |
| **Institutional Dean** | Intermediate | Accesses university-wide executive analytics, R&D grant totals, and accreditation compliance data. |

### 2.4 General Constraints
1. **Regulatory Compliance:** Must comply with India’s Digital Personal Data Protection (DPDP) Act 2023. User data cannot be harvested or shared without auditable consent.
2. **Zero Commercial API Dependency:** The similarity engine and matching algorithm must execute on local university hardware without relying on paid external SaaS APIs (e.g., Turnitin API).
3. **Accessibility:** Must comply with WCAG 2.2 Level AA accessibility standards (contrast ratios $\ge 4.5:1$, full keyboard navigability).
4. **Hosting Cost:** Must be capable of deploying on 100% free production cloud tiers (e.g., Render, Railway, or university Linux servers).

### 2.5 Assumptions and Dependencies
- **User Environment:** Users possess modern web browsers (Chrome 110+, Firefox 110+, Safari 16+, Edge 110+) with JavaScript enabled.
- **Database Engine:** Relational database support with ACID transactional integrity (PostgreSQL 15+ in production, SQLite 3.40+ in local testing).
- **Python Environment:** CPython 3.11+ runtime with Django 5.1 and virtual environment isolation.

---

## 3. Specific Requirements

### 3.1 External Interface Requirements

#### 3.1.1 User Interfaces
- **Design Philosophy:** Dark cinematic editorial aesthetic inspired by premium artistic design systems, featuring high-contrast warm ivory text (`#F5F0E8`), burnt-orange interactive accents (`#E8732A`), near-black charcoal surfaces (`#121212`, `#161514`), and Playfair Display serif headings paired with Inter and JetBrains Mono body typography.
- **Dual Theme Support:** Fully compliant system-driven and manual Light Mode (`#FAF7F2`) and Dark Mode (`#121212`) toggling via Alpine.js.
- **Dynamic Asynchrony:** Powered by HTMX 2.0 to provide single-page application (SPA) responsiveness without heavy client-side JavaScript bundle overhead.

#### 3.1.2 Hardware Interfaces
- **Client Devices:** Compatible with mobile viewports (minimum width: 320px), tablet screens (768px), and standard desktop displays (1080p, 1440p, 4K).
- **Server Hardware:** Minimum 1 vCPU, 512 MB RAM, and 1 GB persistent storage on cloud or campus infrastructure.

#### 3.1.3 Software Interfaces
- **Operating System:** Platform-independent (Linux Ubuntu 22.04 LTS, Windows Server, macOS).
- **WSGI / ASGI Gateway:** Gunicorn 23.0+ or Uvicorn for asynchronous request dispatching.
- **Static Asset Pipeline:** WhiteNoise 6.8+ with Brotli and Gzip compression manifests.

#### 3.1.4 Communications Interfaces
- **Transport Security:** Strict HTTPS (TLS 1.3) with HTTP Strict Transport Security (HSTS) headers.
- **Asynchronous Protocol:** HTTP/2 over TLS with RESTful JSON and HTML partial exchanges.

---

### 3.2 Functional Requirements

#### 3.2.1 Multi-Tenant Role-Based Access Control & Two-Factor Authentication
- **3.2.1.1 Introduction:** Governs secure authentication, tenant domain isolation, and role authorization across all 7 user personas.
- **3.2.1.2 Inputs:** Username/University UID, password, optional TOTP 6-digit cryptographic token, institution domain header.
- **3.2.1.3 Processing:** Passwords hashed with PBKDF2 with SHA-256 (600,000 iterations); session tokens cryptographically signed; request scoped to active tenant via `TenantMiddleware`.
- **3.2.1.4 Outputs:** Session cookie with `HttpOnly`, `SameSite=Lax`, and `Secure` flags; role-tailored dashboard redirect.
- **3.2.1.5 Error Handling:** Enforces account lockouts after 5 consecutive failed login attempts; displays user-friendly field-level error alerts.

#### 3.2.2 Industry-Sponsored Problem Marketplace & Sponsor Onboarding
- **3.2.2.1 Introduction:** Allows verified industrial sponsors and faculty members to curate real-world project statements.
- **3.2.2.2 Inputs:** Problem title, executive abstract, technical domain (AI/ML, Cloud, IoT, CyberSecurity), target team size (3–4), research grant funding amount ($\text{INR}$), and company registration certificate.
- **3.2.2.3 Processing:** Coordinator verifies sponsor credentials; brief is marked `curated=True` and published to active bidding catalog.
- **3.2.2.4 Outputs:** Public listing with committed grant badges, verified sponsor tag, and bidding eligibility tags.
- **3.2.2.5 Error Handling:** Rejects statements missing required outcome specifications or having team size parameters outside the $3 \le N \le 4$ boundary.

#### 3.2.3 Team Formation, Preference Bidding & Lock Protocol
- **3.2.3.1 Introduction:** Enables student-driven team formation and ranked choice preference bidding.
- **3.2.3.2 Inputs:** Student invitation UIDs, team name, ranked preference list of up to 5 problem statements ($P_1, P_2, \dots, P_5$).
- **3.2.3.3 Processing:** Invitee accepts invitation; system verifies membership count ($3 \le \text{Count} \le 4$); Team Leader initiates irreversible "Team Lock" protocol.
- **3.2.3.4 Outputs:** Cryptographically locked team roster; prioritized bid vector stored for the allocation engine.
- **3.2.3.5 Error Handling:** Disallows students already belonging to an active team from accepting invitations; blocks preference submission if the team is unlocked.

#### 3.2.4 Deterministic Gale-Shapley Matching & Allocation Engine
- **3.2.4.1 Introduction:** Executes fair, automated allocation matching between locked student teams and problem statements.
- **3.2.4.2 Inputs:** Array of locked teams with ranked preferences, problem capacity limits, faculty supervisor capacity quotas ($\text{Max} = 3 \text{ teams/mentor}$).
- **3.2.4.3 Processing:** Implements extended Gale-Shapley deferred acceptance algorithm:
  $$\text{StableMatch}(T, P) \implies \nexists (t, p) \text{ such that } t \text{ prefers } p > \text{assigned}(t) \land p \text{ prefers } t > \text{assigned}(p)$$
- **3.2.4.4 Outputs:** Immutable `ProjectAllocation` records; automated supervisor assignment; coordinator allocation summary table.
- **3.2.4.5 Error Handling:** Flags unassigned teams in an exception queue for manual coordinator adjustment.

#### 3.2.5 Gated Milestone Lifecycle & Versioned Deliverable Submission
- **3.2.5.1 Introduction:** Controls progressive milestone checkpoints throughout the academic year.
- **3.2.5.2 Inputs:** Milestone deliverable archives (`.pdf`, `.zip`), source code repository URLs, executive presentation slides.
- **3.2.5.3 Processing:** Checkpoint 1 (Synopsis, 20% weight), Checkpoint 2 (Mid-Term Prototype, 30% weight), Checkpoint 3 (Final Thesis, 50% weight). System computes SHA-256 file checksums and prevents Checkpoint $N+1$ submission until Checkpoint $N$ status is `Approved`.
- **3.2.5.4 Outputs:** Versioned deliverable records (`v1.0`, `v1.1`), mentor approval badges, milestone roadmap visual progress.
- **3.2.5.5 Error Handling:** Blocks submissions after scheduled cutoff timestamps unless coordinator grants an audited deadline waiver.

#### 3.2.6 Weekly Faculty Supervision Logs & Audit Trail
- **3.2.6.1 Introduction:** Tracks continuous faculty guidance and student attendance.
- **3.2.6.2 Inputs:** Meeting timestamp, agenda topics discussed, weekly student tasks completed, next sprint deliverables.
- **3.2.6.3 Processing:** Faculty mentor verifies student attendance; supervisor adds confidential advisory notes and digitally signs the log.
- **3.2.6.4 Outputs:** Progressive supervision timeline, student compliance meter, exportable audit trail for NAAC inspection.
- **3.2.6.5 Error Handling:** Prompts faculty supervisor if more than 14 calendar days elapse without an approved meeting entry.

#### 3.2.7 Automated Originality Checking & Similarity Scanning
- **3.2.7.1 Introduction:** Scans submitted synopses and final project reports to detect academic plagiarism.
- **3.2.7.2 Inputs:** Uploaded report text or extracted PDF text streams.
- **3.2.7.3 Processing:** Tokenizes text into $k$-shingles ($k=5$), computes MinHash signatures, and calculates Jaccard similarity coefficient against existing university thesis repository:
  $$J(A, B) = \frac{|A \cap B|}{|A \cup B|}$$
- **3.2.7.4 Outputs:** Percentage similarity score, highlighted matching text chunks, automated status flag (`Cleared` if $<15\%$, `Flagged for Review` if $\ge 15\%$).
- **3.2.7.5 Error Handling:** Rejects unreadable, password-encrypted, or non-extractable PDF files with clear re-upload guidance.

#### 3.2.8 Blinded Dual-Examiner Viva Defense & Score Moderation
- **3.2.8.1 Introduction:** Orchestrates fair end-term oral defense scoring without examiner bias.
- **3.2.8.2 Inputs:** Standardized rubric criteria scores (Literature Survey, System Architecture, Prototype Demo, Viva Q&A, IEEE Paper Quality).
- **3.2.8.3 Processing:** Examiner 1 and Examiner 2 input scores independently without seeing peer evaluations. System computes divergence:
  $$\Delta = \left| \text{Score}_1 - \text{Score}_2 \right|$$
  If $\Delta > 15.00\%$, triggers a `Divergence Alert` and queues the project into the Coordinator Moderation Console.
- **3.2.8.4 Outputs:** Consolidated final marks sheet, calibrated grade report, moderation audit justification entry.
- **3.2.8.5 Error Handling:** Disallows viva submission if any mandatory rubric criterion is left unrated.

#### 3.2.9 Institutional Archive & Public Showcase Platform
- **3.2.9.1 Introduction:** Publishes accredited, high-scoring capstone projects for recruiter discovery and institutional pride.
- **3.2.9.2 Inputs:** Project video demo links, published IEEE INDICON paper DOIs, public GitHub repo link, student consent.
- **3.2.9.3 Processing:** Coordinator reviews and approves publication flag (`is_published=True`); generates public showcase slug.
- **3.2.9.4 Outputs:** Public showcase card with verified outcome badges, recruiter contact referral modal, persistent archive entry.
- **3.2.9.5 Error Handling:** Sanitizes all public HTML/markdown to prevent Cross-Site Scripting (XSS).

#### 3.2.10 DPDP Act Compliance & Data Privacy Management
- **3.2.10.1 Introduction:** Implements user privacy rights under India's Digital Personal Data Protection Act 2023.
- **3.2.10.2 Inputs:** User consent preferences (academic audit, public showcase, recruiter discovery), data download requests.
- **3.2.10.3 Processing:** Logs timestamped consent vectors in cryptographic audit logs; packages user data into portable JSON.
- **3.2.10.4 Outputs:** One-click JSON data export archive, consent preference manager, right-to-erasure processing queues.
- **3.2.10.5 Error Handling:** Prevents deletion of active academic grading records during active semester assessment periods.

---

### 3.5 Non-Functional Requirements

#### 3.5.1 Performance
- **Response Latency:** 95% of standard server-side page render transactions shall respond in less than **250 milliseconds** under normal network conditions.
- **Allocation Engine Throughput:** The Gale-Shapley matching algorithm shall process an allocation batch of **500 teams and 200 problem statements in less than 3.0 seconds**.
- **Similarity Scanning Speed:** Document similarity analysis on an 80-page capstone report shall complete in under **8.0 seconds**.

#### 3.5.2 Reliability
- **Mean Time Between Failures (MTBF):** System shall achieve an MTBF greater than **90 operational days**.
- **Data Integrity:** 100% of deliverable uploads and evaluation mark entries must be wrapped in atomic database transactions (`django.db.transaction.atomic`).

#### 3.5.3 Availability
- **System Uptime:** Minimum uptime of **99.5%** during active academic evaluation windows.
- **Graceful Degradation:** When WebGL2 canvas graphics are unavailable on legacy student clients, the UI automatically falls back to lightweight 2D harmonic wave rendering without degrading interface usability.

#### 3.5.4 Security
- **Authentication & Encryption:** TLS 1.3 encryption in transit; sensitive session cookies marked `Secure`, `HttpOnly`, and `SameSite=Lax`.
- **OWASP Top 10 Mitigation:** Automatic CSRF token validation on all state-altering requests; parameterized ORM queries preventing SQL injection; context-aware output escaping preventing XSS.
- **Firewall Isolation:** Multi-tenant scoping enforced at the ORM manager layer (`objects.for_institution(request.institution)`), preventing cross-tenant leakage.

#### 3.5.5 Maintainability
- **Code Quality:** Adheres strictly to PEP 8 standards enforced by Ruff linters; modular Django application structure (`apps/accounts`, `apps/problems`, `apps/milestones`, etc.).
- **Automated Test Coverage:** Maintains passing test suites covering models, views, RBAC firewalls, and WCAG 2.2 AA accessibility.

#### 3.5.6 Portability
- **Platform Agnostic:** Runs identically across Linux, Windows Server, and macOS via containerized or virtual environment configurations.
- **Database Portability:** Django ORM abstraction allows seamless deployment across PostgreSQL, MySQL, and SQLite.

### 3.7 Design Constraints
- **Framework Constraint:** Developed strictly using Python 3.11+ and Django 5.1.
- **Client Bundle Size:** Zero heavy frontend compilation dependencies (no Webpack, Vite, React, or Angular runtime requirements); styled via atomic Tailwind utility classes and lightweight Alpine.js.
- **Academic Calendar Synchronization:** Enforces hard semester gating tied to Lovely Professional University’s academic year schedule (Autumn Term 2026).

### 3.9 Other Requirements
- **Institutional Branding:** Must display the official Lovely Professional University seal and typography across navigation bars, login cards, and evaluation dossiers.

---

## 4. Analysis Models

### 4.1 Data Flow Diagrams (DFD)

#### 4.1.1 Level 0: Context Diagram
The Level 0 Context Diagram depicts the primary boundary of Keystone and its interactions with external system entities (Students, Faculty Guides, Industry Sponsors, Viva Examiners, and Coordinators).

```mermaid
flowchart TD
    subgraph External_Entities["External Actors"]
        Student["Student / Team Lead"]
        Faculty["Faculty Guide / Supervisor"]
        Sponsor["Industry Corporate Sponsor"]
        Examiner["Viva Examiners (1 & 2)"]
        Coord["Project Coordinator / HOD"]
    end

    Keystone["Keystone Capstone Platform<br/>(Process 0.0)"]

    Student -->|"Team Roster, Ranked Bids,<br/>Versioned Deliverables"| Keystone
    Keystone -->|"Allocation Status, Milestone Gates,<br/>Viva Schedules, Marks"| Student

    Faculty -->|"Academic Briefs, Supervision Minutes,<br/>Gate Approvals"| Keystone
    Keystone -->|"Mentee Deliverables, Turnitin Reports,<br/>Supervision Schedule"| Faculty

    Sponsor -->|"Industry Problem Statements,<br/>Grant Commitments"| Keystone
    Keystone -->|"Milestone Prototypes, Verified Outcomes,<br/>Student Profiles"| Sponsor

    Examiner -->|"Blind Rubric Scores,<br/>Viva Defense Remarks"| Keystone
    Keystone -->|"Thesis PDF, Code Repos,<br/>Evaluation Criteria"| Examiner

    Coord -->|"Marketplace Curation, Matching Triggers,<br/>Variance Overrides"| Keystone
    Keystone -->|"Audit Logs, Variance Divergence Alerts,<br/>Consolidated Mark Sheets"| Coord
```

#### 4.1.2 Level 1: System Operational DFD
The Level 1 DFD decomposes Process 0.0 into major functional subsystems, detailing data flows between processes and relational data stores.

```mermaid
flowchart LR
    Student["Student"]
    Faculty["Faculty Guide"]
    Coord["Coordinator"]
    Examiner["Examiner"]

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

    Student -->|"Credentials"| P1
    P1 <-->|"Verify Identity"| D1

    Student -->|"Lock Team & Ranked Bids"| P2
    P2 <-->|"Store Statements & Bids"| D2

    Coord -->|"Trigger Solver"| P3
    D2 -->|"Bid Vectors"| P3
    P3 -->|"Commit Allocation"| D3

    Faculty -->|"Approve Gate & Log Meeting"| P4
    Student -->|"Upload Deliverable"| P4
    P4 <-->|"Versioned Files"| D4

    D4 -->|"Extract Text"| P5
    P5 <-->|"Fingerprint Index"| D5
    P5 -->|"Similarity Score"| D4

    Examiner -->|"Submit Rubric Marks"| P6
    P6 <-->|"Dual Examiner Scores"| D6
    P6 -->|"Variance Alert (>15%)"| Coord

    D4 & D6 -->|"Approved Outcomes"| P7
    P7 -->|"Public Web Access"| Recruiter["Recruiter / Public"]
```

#### 4.1.3 Level 2: Core Subsystem DFDs
##### Level 2.1: Problem Bidding & Deterministic Matching Engine
```mermaid
flowchart TD
    Team["Locked Student Team"] -->|"Top 5 Problem Choices"| Sub1["2.1 Collect & Validate Bids"]
    Sub1 -->|"Valid Bid Vector"| D_Bids[("D2.1 Bids Store")]

    Faculty["Faculty Mentors"] -->|"Supervision Cap Quotas"| Sub2["2.2 Mentor Capacity Validation"]
    Sub2 -->|"Available Slots (Max 3)"| D_Quota[("D2.2 Quota Store")]

    Coord["Coordinator"] -->|"Trigger Matching Batch"| Sub3["3.1 Gale-Shapley Stable Solver"]
    D_Bids --> Sub3
    D_Quota --> Sub3

    Sub3 -->|"Deterministic Assignment"| Sub4["3.2 Verify Workload Balance"]
    Sub4 -->|"Commit Final Matches"| D_Alloc[("D3 Allocations")]
    Sub4 -->|"Unmatched Teams Queue"| Coord
```

##### Level 2.2: Blinded Viva Voce & Score Variance Moderation Subsystem
```mermaid
flowchart TD
    Ex1["Examiner 1"] -->|"Literature (20), Arch (30), Demo (30), Viva (20)"| Score1["6.1 Record Blind Score E1"]
    Ex2["Examiner 2"] -->|"Literature (20), Arch (30), Demo (30), Viva (20)"| Score2["6.2 Record Blind Score E2"]

    Score1 --> D_Scores[("D6 Viva Scores Store")]
    Score2 --> D_Scores

    D_Scores --> Check["6.3 Compute Divergence: |E1 - E2|"]
    Check -->|"Divergence <= 15%"| AutoCalc["6.4 Final Average = (E1 + E2) / 2"]
    AutoCalc --> D_Final[("D6.1 Final Published Grades")]

    Check -->|"Divergence > 15%"| Alert["6.5 Queue Moderation Alert"]
    Alert --> HOD["HOD / Coordinator Panel"]
    HOD -->|"Calibrated Moderated Mark"| D_Final
```

---

## 5. GitHub Link
- **Source Code Repository:**  
  `https://github.com/SiddhantMaurya/Keystone-Capstone-Platform`  
  *(Public repository containing complete Django 5.1 architecture, test suites, and documentation)*

---

## 6. Deployed Link
- **Production Web Application URL:**  
  `https://keystone-capstone.onrender.com`  
  *(Live production deployment hosted with HTTPS, WhiteNoise asset pipeline, and persistent PostgreSQL storage)*

---

*End of Software Requirements Specification Document.*
