# End-User Quick Start Guide (`P16 CapStoneMgmt`)

## Language Selection
Use the language switcher (`English` / `हिन्दी` / `ਪੰਜਾਬੀ`) in the top navigation bar at any time. UI text and directionality switch cleanly via session cookie (`/i18n/setlang/`).

## Quick Start by Role

### 1. Students
1. **Browse Problems (`/problems/`):** Filter published academic & industry problems by keyword, department, skill, or sponsorship status.
2. **Form a Team (`/teams/`):** Create a team (`teams:create`), invite peers (`teams:invite`), or respond to pending invitations (`Accept` / `Decline`).
3. **Rank Preferences (`/allocations/preferences/`):** Once locked, rank preferred published problem statements (`1..N`).
4. **Submit Deliverables (`/milestones/`):** Upload versioned artifacts (`.pdf`, `.zip`, `.docx`, source archives) before due dates; each submission receives an immutable version number and SHA-256 checksum.
5. **Meeting Logs & Repository (`/supervision/`):** Log supervisor meeting notes/action items and link Git repositories (`GitHub`/`GitLab`).
6. **Archive (`/archive/create/<allocation_id>/`):** Submit final abstract, keywords, report PDF, and outcomes upon completion.

### 2. Supervisors
1. **Track Assigned Teams (`/supervision/`, `/milestones/`):** Review meeting agendas, add formative feedback, and approve completed milestones.
2. **Propose Problems (`/problems/new/`):** Draft problem statements and submit them to the Coordinator curation queue.

### 3. Examiners
1. **Assigned Viva Queue (`/evaluations/`):** Review scheduled viva sessions and download deliverables cleanly (`.ics` calendar invite available at `/evaluations/vivas/<id>/ics/`).
2. **Rubric Scoring (`/evaluations/score/<allocation_id>/`):** Enter criterion scores (draft saves permitted; finalized submissions lock scores atomically).

### 4. External Sponsors
1. **Onboard & Agreements (`/sponsors/`):** Register organization profile, manage agreements, and track payment milestones.
2. **Monitor Sponsored Projects (`/milestones/`, `/dashboards/sponsors/`):** Review deliverable timelines and progress dashboards. *Note: Academic grades and viva evaluations are strictly blocked under the Sponsor Grading Firewall.*

### 5. Head of Department (HoD)
- Access real-time institutional KPIs, supervisor load balancing, examiner score variance charts, and PDF/Excel accreditation exports under `/dashboards/department/`.

