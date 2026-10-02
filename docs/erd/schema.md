# Entity-Relationship Schema (`P16 CapStoneMgmt`)

All domain tables inherit UUID primary keys (`id`), `created_at`/`updated_at` timestamps, and `institution_id` tenancy isolation from `common.InstitutionScopedModel` (except `common.Institution` and append-only `common.AuditLog`).

## Core Domain ERD

```mermaid
erDiagram
    Institution ||--o{ CustomUser : "tenants"
    Institution ||--o{ Sponsor : "tenants"
    Institution ||--o{ ProblemStatement : "tenants"
    Institution ||--o{ Team : "tenants"
    Institution ||--o{ ProjectAllocation : "tenants"

    CustomUser ||--o{ AuditLog : "actor (SET_NULL)"
    CustomUser ||--o{ ConsentRecord : "grants"
    CustomUser ||--o{ Notification : "receives"

    CustomUser ||--o| Sponsor : "contact_person"
    Sponsor ||--o{ ProblemStatement : "sponsors"
    Sponsor ||--o{ SponsorshipAgreement : "signs"
    ProblemStatement ||--o{ SponsorshipAgreement : "covered_by"
    SponsorshipAgreement ||--o{ PaymentMilestone : "schedules"

    CustomUser ||--o{ Team : "leads"
    Team ||--o{ TeamMember : "has"
    CustomUser ||--o{ TeamMember : "joins"
    Team ||--o{ TeamInvitation : "issues"
    Team ||--o{ TeamPreference : "ranks"
    ProblemStatement ||--o{ TeamPreference : "ranked_in"

    Team ||--|| ProjectAllocation : "assigned"
    ProblemStatement ||--o{ ProjectAllocation : "allocated_to"
    CustomUser ||--o{ ProjectAllocation : "supervises"

    ProjectAllocation ||--o{ Milestone : "tracks"
    Milestone ||--o{ Deliverable : "requires"
    Deliverable ||--o{ DeliverableVersion : "versions"
    DeliverableVersion ||--o{ SimilarityReport : "screened_by"

    ProjectAllocation ||--o{ MeetingLog : "logs"
    ProjectAllocation ||--o| ProjectRepositoryLink : "links"

    ProjectAllocation ||--o{ VivaSchedule : "examined_in"
    ProjectAllocation ||--o{ Evaluation : "scored_in"
    Rubric ||--o{ Evaluation : "uses"
    ProjectAllocation ||--o{ Moderation : "moderated_by"
    Rubric ||--o{ Moderation : "scoped_to"

    ProjectAllocation ||--|| ArchiveEntry : "archived_as"
    ArchiveEntry ||--|| ShowcasePermission : "governed_by"
```

## Complete Table Inventory

| App | Model | PostgreSQL Table | Key Foreign Keys & Notable Columns |
| :--- | :--- | :--- | :--- |
| `common` | `Institution` | `common_institution` | `id`, `name`, `slug`, `domain`, `data_retention_years`, `is_active` |
| `common` | `AuditLog` | `common_auditlog` | `institution`, `actor` (`SET_NULL`), `actor_label`, `action`, `target_type`, `target_id`, `before`, `after`, `ip_address`, `timestamp` (immutable) |
| `common` | `ConsentRecord` | `common_consentrecord` | `institution`, `user`, `purpose`, `granted`, `granted_at`, `withdrawn_at` |
| `common` | `Notification` | `common_notification` | `institution`, `recipient`, `event`, `title`, `message`, `context`, `is_read`, `read_at` |
| `accounts` | `CustomUser` | `accounts_customuser` | `institution`, `username`, `email`, `department`, `enrollment_number`, `expertise_areas`, `max_supervision_slots`, `is_external`, `is_anonymized` |
| `sponsors` | `Sponsor` | `sponsors_sponsor` | `institution`, `company_name`, `contact_person`, `website`, `industry`, `tax_or_registration_id` (Fernet encrypted), `is_verified`, `verified_by`, `verified_at` |
| `sponsors` | `SponsorshipAgreement` | `sponsors_sponsorshipagreement` | `institution`, `sponsor`, `problem_statement`, `ip_terms`, `total_amount`, `agreement_document`, `signed_at`, `status` |
| `sponsors` | `PaymentMilestone` | `sponsors_paymentmilestone` | `institution`, `agreement`, `title`, `amount`, `due_date`, `paid_at`, `reference_note` (Fernet encrypted) |
| `problems` | `ProblemStatement` | `problems_problemstatement` | `institution`, `title`, `description`, `submitted_by`, `sponsor`, `status`, `department`, `tags`, `required_skills`, `min_team_size`, `max_team_size`, `academic_year`, `is_sponsored`, `published_at`, `curator_notes` |
| `teams` | `Team` | `teams_team` | `institution`, `name`, `academic_year`, `leader`, `status`, `is_cross_department`, `locked_at` |
| `teams` | `TeamMember` | `teams_teammember` | `institution`, `team`, `student`, `role_in_team`, `academic_year`, `is_active`, `joined_at` |
| `teams` | `TeamInvitation` | `teams_teaminvitation` | `institution`, `team`, `invited_by`, `invitee`, `status`, `responded_at` |
| `allocations` | `TeamPreference` | `allocations_teampreference` | `institution`, `team`, `problem_statement`, `rank`, `submitted_at` |
| `allocations` | `ProjectAllocation` | `allocations_projectallocation` | `institution`, `team`, `problem_statement`, `supervisor`, `academic_year`, `allocated_by`, `allocation_method`, `match_score`, `status`, `notes`, `allocated_at` |
| `milestones` | `MilestoneTemplate` | `milestones_milestonetemplate` | `institution`, `name`, `programme`, `milestones_json`, `is_active` |
| `milestones` | `Milestone` | `milestones_milestone` | `institution`, `allocation`, `title`, `description`, `due_date`, `completed_at`, `status` |
| `milestones` | `Deliverable` | `milestones_deliverable` | `institution`, `milestone`, `title`, `description`, `deliverable_type` |
| `milestones` | `DeliverableVersion` | `milestones_deliverableversion` | `institution`, `deliverable`, `submitted_by`, `file`, `original_filename`, `file_size`, `mime_type`, `version_number`, `submitted_at`, `checksum` |
| `supervision` | `MeetingLog` | `supervision_meetinglog` | `institution`, `allocation`, `created_by`, `scheduled_at`, `actual_date`, `agenda`, `notes`, `supervisor_feedback`, `action_items`, `status` |
| `supervision` | `ProjectRepositoryLink` | `supervision_projectrepositorylink` | `institution`, `allocation`, `provider`, `repo_url`, `access_token` (Fernet encrypted), `sync_status`, `sync_error`, `last_synced_at`, `commit_summary` |
| `similarity` | `SimilarityReport` | `similarity_similarityreport` | `institution`, `deliverable_version`, `tool_used`, `status`, `similarity_score`, `threshold_used`, `matched_sources`, `report_file`, `is_flagged`, `error_message`, `checked_at`, `reviewed_by`, `review_status`, `review_notes` |
| `evaluations` | `Rubric` | `evaluations_rubric` | `institution`, `name`, `programme`, `criteria`, `total_max_score`, `divergence_threshold_pct`, `is_active` |
| `evaluations` | `VivaSchedule` | `evaluations_vivaschedule` | `institution`, `allocation`, `scheduled_at`, `venue`, `status`, `notes` (+ M2M `examiners`) |
| `evaluations` | `Evaluation` | `evaluations_evaluation` | `institution`, `allocation`, `examiner`, `rubric`, `scores`, `total_score`, `comments`, `evaluated_at`, `is_final` |
| `evaluations` | `Moderation` | `evaluations_moderation` | `institution`, `allocation`, `rubric`, `triggered_by_rule`, `divergence_percentage`, `moderator`, `moderated_score`, `resolution`, `resolved_at`, `status` |
| `archive` | `ArchiveEntry` | `archive_archiveentry` | `institution`, `allocation`, `abstract`, `keywords`, `final_report`, `repository_url`, `outcomes`, `search_blob`, `archived_at` |
| `archive` | `ShowcasePermission` | `archive_showcasepermission` | `institution`, `archive_entry`, `is_public`, `approved_by`, `approved_at`, `restricted_fields` |

