# Database table checklist

The [AI Interview System BRD](BRD_AI_Interview_System.md) describes the workflows. This checklist maps them to the [storage architecture](architecture.md) and the [initial PostgreSQL migration](../services/python/api/migrations/versions/20261230_0001_initial_schema.py).

**16 tables are defined in the migration.** A checked box means the migration defines the table. Deployment status is unverified. Check off proposed tables when a migration or an existing storage design covers the stated need.

## Proposed PostgreSQL tables

### Phase 1 · MCQs, administration and reports

- [ ] `subject_materials` — Track each source's subject, topic, file reference, version, approval and retirement. Link question sources to the approved version used for generation. (FR-21, FR-40)
- [ ] `difficulty_levels` — Let admins manage available levels for questions and sessions. Migrate the three values currently fixed in the question constraint. (FR-02)
- [ ] `assessment_jobs` — Track generation, validation, grading and report jobs through retries and failures. Use a unique job key to prevent duplicate processing. (§8 performance and availability, §9)
- [ ] `ai_usage_events` — Record model usage and estimated cost per call. Sum by session and store the spending ceiling in `sessions.configuration`. (§8 cost)
- [ ] `deletion_requests` — Track user requests and scheduled retention cleanups, including their status and completion time. (§8 privacy)
- [ ] `deletion_tasks` — Track each resource in a deletion request so workers can retry individual failures across storage systems. (§8 privacy)

### Phase 2 · Voice and video interviews

- [ ] `interview_turns` — Preserve the order of spoken prompts, follow-ups and replies within a session question. Link each turn to its transcript segments and the answer being graded. (FR-11, FR-14, FR-18, FR-31)

### Phase 3 · Live coding

- [ ] `programming_languages` — Manage enabled languages, runtime versions and sandbox limits. Reference the selected runtime from each submission. (FR-51, FR-52)

## PostgreSQL tables in the initial migration

### Accounts, consent and content

- [x] `users` — Account, email, role and account status. (FR-01)
- [x] `subjects` — Admin-managed subject list and retirement status. (FR-02, FR-40)
- [x] `topics` — Topics within each subject. (FR-02)
- [x] `rubric_versions` — Versioned grading criteria, weights and prompt references. (FR-13, FR-40, §7)
- [x] `questions` — Reusable bank indexed by subject, topic, type, difficulty and status. (FR-02, FR-10, FR-23)
- [x] `question_versions` — Exact prompt, MCQ options, private answer key, explanation, validation results and rubric reference. (FR-13, FR-20–24)
- [x] `consents` — Recording and privacy decisions, retention period and withdrawal time. (FR-19, §8)

### Attempts, answers and reports

- [x] `sessions` — Attempt owner, mode, settings, timer, resume checkpoint and recording reference. (FR-03, FR-14, FR-19, §5)
- [x] `session_questions` — Ordered questions with pinned versions, rubrics and follow-up limits. Join to sessions for each user's question history. (FR-10, FR-11, FR-13, FR-25)
- [x] `answers` — One response per session question, including the selected MCQ option or transcript reference. (FR-15, FR-18, FR-24)
- [x] `coding_submissions` — Source code, language, execution status, test summary and output reference per run. (FR-50–54)
- [x] `answer_scores` — Criterion scores, cited evidence, MCQ correctness, grading versions and correction details. (FR-13, FR-24, FR-31, FR-41, §7)
- [x] `session_scores` — Overall and per-skill results, strengths, gaps, recommendations and PDF reference. (FR-03, FR-30, FR-32)

### Review, audit and background processing

- [x] `flags` — Question, grade or transcript complaints and reviewer resolutions. (FR-04, FR-18, FR-41)
- [x] `audit_events` — Actor, event details and grading versions. Record previous and revised grades with each correction. (FR-41, §8)
- [x] `outbox_events` — Queue assessment events in the same transaction as the attempt update and track publication retries. (§8 availability, §9)

## Requirements that can use existing tables

These are implementation checks. The migration defines the parent tables, and the following details still need verification.

- [ ] Store a stable provider and subject ID on `users` if the application manages SSO identities. (FR-01)
- [ ] Keep visible and hidden coding tests in versioned question content. Restrict hidden cases and MCQ keys to the server. Store execution results in `coding_submissions.test_summary`. (FR-12, FR-24, FR-53)
- [ ] Link uploaded resumes or job descriptions through private object references in `sessions.configuration` if tailoring is enabled. (FR-16, optional)
- [ ] Capture report helpfulness ratings and expert sample grades as structured `audit_events` linked to the session or answer for success measurement and calibration. (§2, §10)

## MongoDB collections

The architecture assigns these records to MongoDB. The collection names are proposed.

- [ ] `material_chunks` — Approved passages with source version and location for retrieval and citation. (FR-21, FR-40)
- [ ] `transcript_segments` — Timestamped speech by speaker and turn, with stable segment IDs for evidence and error flags. (FR-18, FR-31)
