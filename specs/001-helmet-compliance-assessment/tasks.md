---

description: "Implementation tasks for HelmetCheck helmet compliance assessment"
---

# Tasks: Helmet Compliance Assessment

**Input**: Design documents from `specs/001-helmet-compliance-assessment/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`,
`contracts/openapi.yaml`, and `quickstart.md`

**Tests**: Automated tests are included because the specification and constitution
require API, model-decision, access-control, and user-flow validation. Each story's
tests are written before its implementation tasks and must fail for the missing
behavior before implementation.

**Organization**: Tasks are grouped by the three prioritized user stories. Shared
schema, authentication, and security foundations precede all story work.

## Format

Every task follows `- [ ] T### [P?] [US#?] Description with file path`.
`[P]` marks independent work in a different file; story labels appear only in
user-story phases.

## Phase 1: Setup

**Purpose**: Create the React/Vite and FastAPI project foundations and safe local
configuration.

- [X] T001 [P] Initialize the React, Vite, TypeScript app and standard dev/test/build scripts in `frontend/package.json`, `frontend/vite.config.ts`, and `frontend/src/main.tsx`
- [X] T002 [P] Initialize the Python 3.11+ FastAPI project and backend test/development dependencies in `backend/pyproject.toml`
- [X] T003 [P] Add repository ignore rules, a secret-free configuration template, and Supabase CLI project configuration in `.gitignore`, `.env.example`, and `supabase/config.toml`; include only variable names and non-secret examples for Supabase, model, disclosure version, quotas, image cap, and timeout

## Phase 2: Foundational

**Purpose**: Establish validated configuration, auth, schema, RLS, and controlled
operations required by every story.

**Critical**: Complete this phase before implementing any user story.

- [X] T004 Validate required backend settings and reject invalid limits at startup in `backend/app/settings.py`, including active disclosure version, inference flag, per-user window/count, daily quota, maximum image bytes, and inference timeout
- [X] T005 [P] Configure the frontend Supabase Auth client using only public project settings in `frontend/src/auth/supabase.ts`
- [X] T006 [P] Verify Supabase bearer-token signature, issuer, audience, and expiry and expose only the verified subject as the request owner in `backend/app/auth/supabase_jwt.py`
- [X] T007 Create the FastAPI app, versioned router registration, explicit error responses, and origin-restricted CORS in `backend/app/main.py`
- [X] T008 Create the assessment schema migration implementing every canonical definition in `specs/001-helmet-compliance-assessment/data-model.md` for `assessments.id`, `assessments.user_id`, `assessments.idempotency_key`, `assessments.status`, `assessments.overall_state`, `assessments.reason`, `assessments.created_at`, `assessments.completed_at`, `assessments.model_provider`, `assessments.model_project`, `assessments.model_version`, `assessments.retention_expires_at`, `assessments.failure_code`, `assessments.external_inference_acknowledged_at`, and `assessments.external_inference_disclosure_version` in `supabase/migrations/001_assessments.sql`
- [X] T009 Create the child-table migration implementing every canonical definition in `specs/001-helmet-compliance-assessment/data-model.md` for `assessment_images.id`, `assessment_images.assessment_id`, `assessment_images.user_id`, `assessment_images.perspective`, `assessment_images.storage_bucket`, `assessment_images.storage_path`, `assessment_images.media_type`, `assessment_images.byte_size`, `assessment_images.width`, `assessment_images.height`, `assessment_images.quality_status`, `assessment_images.uploaded_at`, `assessment_images.expires_at`, `assessment_images.deleted_at`, `assessment_checks.id`, `assessment_checks.assessment_id`, `assessment_checks.check_type`, `assessment_checks.state`, `assessment_checks.reason_code`, `assessment_checks.reason`, `assessment_checks.confidence_score`, `assessment_checks.confidence_status`, `assessment_checks.evidence_perspective`, and `assessment_checks.created_at` in `supabase/migrations/002_assessment_children.sql`
- [X] T010 Create the usage-ledger migration implementing every canonical definition in `specs/001-helmet-compliance-assessment/data-model.md` for `assessment_usage_events.id`, `assessment_usage_events.user_id`, `assessment_usage_events.assessment_id`, `assessment_usage_events.idempotency_key`, `assessment_usage_events.accepted_at`, `assessment_usage_events.image_count`, `assessment_usage_events.inference_attempt_count`, and `assessment_usage_events.expires_at` in `supabase/migrations/003_assessment_usage.sql`
- [X] T011 Add RLS and private Storage policies in `supabase/migrations/004_rls_storage_policies.sql`: owner-only assessment reads; child reads only through an owned parent; no authenticated result/ownership/image-metadata/usage writes; private bucket owner-path inserts only for matching processing assessments; no browser object read, update, or delete policies
- [X] T012 Add fixed backend-only assessment and quota procedures in `supabase/migrations/005_assessment_operations.sql`; revoke execution from `PUBLIC`, `anon`, and `authenticated`, fix `search_path`, generate acknowledgment time in the database, and enforce verified-owner and valid-state transitions
- [X] T013 Build sign-up, sign-in, sign-out, authenticated app shell, and protected routes in `frontend/src/App.tsx`, `frontend/src/auth/AuthProvider.tsx`, `frontend/src/components/ProtectedRoute.tsx`, and `frontend/src/pages/AuthPage.tsx`
- [X] T014 Add a Storage adapter that uploads using the caller's validated JWT and exposes only owner-checked deletion operations to the backend in `backend/app/services/storage.py`
- [X] T015 Define shared frontend assessment states and response types from `contracts/openapi.yaml` in `frontend/src/types/assessment.ts`

**Checkpoint**: Authenticated frontend/API shells, canonical schema, restricted RLS,
and controlled database operations are ready for story work.

## Phase 3: User Story 1 - Submit a Helmet Assessment (Priority: P1) - MVP

**Goal**: Let an authenticated rider submit front/side images after acknowledging
the current external-processing disclosure and receive honest evidence-limited
results. The chin-strap check always returns Unable to Verify; overall Correct
remains unreachable.

**Independent Test**: With a mocked detector, submit a valid two-image assessment
with the active disclosure version. Verify both images are validated, the
server-generated UTC consent record is stored before inference, no more than two
image calls occur, reasons/confidence and limitations are displayed, and overall
state is never Correct. Verify missing/outdated acknowledgment and exhausted quota
cause zero provider calls.

### Tests for User Story 1

- [X] T016 [P] [US1] Validate required multipart fields, disclosure acknowledgment/version, idempotency header, response states, and error shapes against `contracts/openapi.yaml` in `backend/tests/contract/test_assessment_contract.py`
- [X] T017 [P] [US1] Test all three aggregation states, the permanent MVP chin-strap Unable to Verify rule, and that unvalidated Helmet/No Helmet detections cannot establish wearing or overall Correct in `backend/tests/unit/test_decision.py`
- [X] T018 [P] [US1] Test missing/false/outdated consent, server-generated timestamp, per-user/daily quota rejection, same-key replay, and provider call counts with mocked dependencies in `backend/tests/integration/test_assessment_submission.py`
- [X] T019 [P] [US1] Test disclosure visibility/version, submit gating, capture/upload guidance, result reasons, and MVP limitations in `frontend/tests/assessment-submission.test.tsx`

### Implementation for User Story 1

- [X] T020 [P] [US1] Build front and side camera/upload inputs, capture instructions, and client-side file feedback in `frontend/src/components/capture/ImageCapture.tsx`
- [X] T021 [P] [US1] Display the Roboflow transfer notice, current disclosure version, explicit acknowledgment, and evidence-limited model disclaimer in `frontend/src/components/assessment/ExternalInferenceDisclosure.tsx` and `frontend/src/content/externalInferenceDisclosure.ts`
- [X] T022 [P] [US1] Validate JPEG/PNG content, decoded dimensions, file-size cap, perspective, and image quality using OpenCV with actionable errors in `backend/app/services/image_validation.py`
- [X] T023 [P] [US1] Define the provider-independent detector protocol and development-only mocked front/side responses in `backend/app/cv/interface.py` and `backend/app/cv/providers/mock.py`
- [X] T024 [P] [US1] Implement the Roboflow project/version 1 adapter with server-side header-only key transport, bounded timeout, normalized detections, and explicit enablement in `backend/app/cv/providers/roboflow.py`; never fall back silently to mock results in live mode
- [X] T025 [US1] Implement conservative three-state aggregation and evidence reasons in `backend/app/cv/decision.py`; keep all unvalidated Helmet/No Helmet outputs Unable to Verify, chin strap always Unable to Verify, and overall Correct unreachable
- [X] T026 [US1] Implement assessment admission in `backend/app/services/assessment_service.py`: verify active disclosure version, store only the database-generated acknowledgment timestamp, enforce serialized per-user/daily quotas, persist the idempotency event, and replay same-key outcomes without another inference
- [X] T027 [US1] Implement the image submission endpoint from `contracts/openapi.yaml` in `backend/app/api/v1/assessments.py`; validate before storage/provider calls, upload both owner-scoped images, call the detector at most once per image, persist results through fixed procedures, and return safe distinct quota/provider errors
- [X] T028 [US1] Implement the authenticated multipart submission client and unique per-submission idempotency key in `frontend/src/services/assessmentSubmissionApi.ts`
- [X] T029 [US1] Render exactly one overall state with individual check reasons, confidence status, corrective/recapture guidance, and the permanent MVP limitations in `frontend/src/components/assessment/AssessmentResult.tsx`
- [X] T030 [US1] Integrate capture, disclosure acknowledgment, submission, loading/error states, and results into `frontend/src/pages/AssessmentPage.tsx`

**Checkpoint**: The P1 journey works independently with a mocked detector and no
live provider secret; current results never imply verified fit, strap fastening, or
guaranteed safety.

## Phase 4: User Story 2 - Review Scan History (Priority: P2)

**Goal**: Let an authenticated rider list and inspect only their own assessment
metadata, including clear empty and image-expired states.

**Independent Test**: Seed completed and expired-image records for two test accounts.
Verify each account sees only its own records, pagination and empty state work, and
expired images are not presented as available.

### Tests for User Story 2

- [ ] T031 [P] [US2] Test paginated history, assessment details, empty history, expired-image metadata, and cross-user denial against Supabase RLS in `backend/tests/integration/test_assessment_history.py`
- [ ] T032 [P] [US2] Test history loading, empty state, result details, pagination, and expired-image messaging in `frontend/tests/assessment-history.test.tsx`

### Implementation for User Story 2

- [ ] T033 [US2] Implement owner-scoped history and detail queries using the authenticated user's JWT in `backend/app/services/history_service.py`
- [ ] T034 [US2] Implement `GET /assessments` and `GET /assessments/{assessment_id}` per `contracts/openapi.yaml` in `backend/app/api/v1/assessment_history.py`
- [ ] T035 [US2] Implement typed history and detail requests with cursor handling in `frontend/src/services/assessmentHistoryApi.ts`
- [ ] T036 [US2] Build the history list, assessment detail, empty state, pagination, and expired-image status in `frontend/src/pages/AssessmentHistoryPage.tsx` and `frontend/src/pages/AssessmentDetailsPage.tsx`

**Checkpoint**: Seeded accounts can independently verify owner-only history and
details without accessing another rider's records or images.

## Phase 5: User Story 3 - Manage Assessment Images (Priority: P3)

**Goal**: Let an owner delete an assessment through the backend and automatically
purge expired image objects while retaining only permitted metadata.

**Independent Test**: Seed an owned assessment with two private objects and an
expired assessment. Verify owner deletion removes objects before metadata success,
cross-user deletion fails, a storage failure remains retryable, and retention cleanup
removes expired objects while keeping permitted history metadata.

### Tests for User Story 3

- [ ] T037 [P] [US3] Test owner authorization, object-before-metadata deletion order, storage failure handling, cross-user denial, and expired-object cleanup in `backend/tests/integration/test_assessment_deletion.py`
- [ ] T038 [P] [US3] Test owner confirmation, deletion success/failure messaging, and removal from the visible history in `frontend/tests/assessment-deletion.test.tsx`

### Implementation for User Story 3

- [ ] T039 [US3] Add owner-checked begin/finalize deletion procedures in `supabase/migrations/006_assessment_deletion.sql`; preserve retryable metadata until Storage confirms both object deletions
- [ ] T040 [US3] Implement assessment deletion orchestration in `backend/app/services/assessment_deletion.py`; derive owner from the verified token, remove private objects first, and finalize metadata only after success
- [ ] T041 [US3] Implement `DELETE /assessments/{assessment_id}` with safe not-found and storage-failure responses in `backend/app/api/v1/assessment_deletion.py`
- [ ] T042 [US3] Build an explicit owner-confirmed deletion control with pending, success, and failure states in `frontend/src/components/assessment/DeleteAssessmentDialog.tsx`
- [ ] T043 [US3] Integrate the deletion control into `frontend/src/pages/AssessmentDetailsPage.tsx` without exposing Storage paths or privileged operations
- [ ] T044 [US3] Implement an idempotent retention cleanup command using the deployment's existing scheduler in `backend/app/jobs/purge_expired_images.py`; select only expired image references and mark deletion only after Storage confirmation

**Checkpoint**: Owner-requested and scheduled deletion follow the same private
object-first lifecycle; failures remain visible and retryable.

## Phase 6: Polish and Cross-Cutting Concerns

**Purpose**: Close model-validation, local setup, privacy, and full acceptance gaps
without expanding the MVP.

- [ ] T045 [P] Document the held-out model validation protocol, class metrics, approval gate, unsupported cases, and false-Correct reporting in `docs/model-validation.md`; do not add datasets, weights, credentials, or unapproved thresholds
- [ ] T046 Run the complete mocked-detector quickstart, frontend/backend tests, OpenAPI validation, and Supabase RLS/Storage checks; update runnable commands and expected outcomes in `specs/001-helmet-compliance-assessment/quickstart.md`

## Dependencies and Execution Order

### Phase Dependencies

- **Phase 1 Setup**: T001-T003 have no dependencies and can run in parallel.
- **Phase 2 Foundational**: Begins after setup. T005 and T006 can run independently;
  schema migrations follow their FK order; RLS and controlled procedures follow all
  schema migrations. This phase blocks every user story.
- **Phase 3 User Story 1**: Begins after Phase 2. Tests precede implementation;
  detector protocol precedes its provider adapter and decision integration.
- **Phase 4 User Story 2**: Begins after Phase 2 and can be developed in parallel
  with US1 using seeded assessment rows. It depends on shared auth, schema, and RLS,
  not on the US1 page or detector.
- **Phase 5 User Story 3**: Begins after Phase 2; deletion can be developed in
  parallel with US1 backend work. The UI integration task T043 depends on
  `AssessmentDetailsPage.tsx` from T036.
- **Phase 6 Polish**: T045 can run alongside story work after the plan is accepted;
  T046 depends on all desired stories being integrated.

### Story Dependency Graph

```text
Setup → Foundation ─┬─→ US1 (P1) ──┐
                    ├─→ US2 (P2) ──┼─→ Polish
                    └─→ US3 (P3) ──┘
                           ↑
                    US3 UI integration also requires US2 T036
```

US1, US2, and the backend portion of US3 can be implemented independently after the
foundation. Deliver in priority order for the clearest MVP demonstration.

### Parallel Opportunities

- **Setup**: T001, T002, and T003 touch separate files and can run together.
- **Foundation**: T005/T006 can run in parallel; after T008, child schema T009 and
  usage schema T010 are independent; T011 waits for all schemas.
- **US1**: T016-T019 are separate test files. After the contracts/types exist, T020,
  T021, T022, T023, and T028/T029 can proceed in separate files; T024 depends on
  T023, T025 depends on the detector interface, and T026/T027/T030 integrate later.
- **US2**: T031 and T032 can run in parallel. T033/T035 are independent service
  files; T034 depends on T033 and T036 depends on T035.
- **US3**: T037 and T038 can run in parallel. T039/T042 are separate files; T040
  depends on T039, T041 on T040, and T043 on T036 plus T042.

### Parallel Examples

```text
User Story 1 after Phase 2:
  T016 API contract tests
  T017 decision unit tests
  T019 frontend disclosure/capture tests
  T020 capture UI component
  T021 disclosure UI component
  T022 image validation service
  T023 detector protocol and mock

User Story 2 after Phase 2:
  T031 backend history/RLS tests
  T032 frontend history tests
  T033 history query service
  T035 history API client

User Story 3 after Phase 2:
  T037 backend deletion/retention tests
  T038 frontend deletion tests
  T039 deletion procedure migration
  T042 deletion confirmation component
```

## Implementation Strategy

### MVP First

1. Complete Setup and Foundation.
2. Complete US1 with mocked inference; demonstrate two-view capture, versioned
   disclosure, safe results, quotas, and idempotency without any live provider key.
3. Keep production Roboflow calls disabled until provider privacy review and active
   disclosure approval are complete. Keep model-based classification disabled until
   held-out validation is approved.
4. Include US3 before accepting real rider images so retention and deletion controls
   are operational. Add US2 history for the complete feature workflow.
5. Run quickstart and security acceptance checks before release.

### Incremental Delivery

- **Demo MVP**: Foundation + US1 using fixtures and mocked provider responses.
- **Private real-user MVP**: US1 plus US3 retention/deletion, provider privacy
  approval, and server-side secret configuration. Assessment states remain
  evidence-limited and overall Correct remains unreachable.
- **Complete feature**: Add US2 scan history and complete the cross-account access
  and expiry scenarios.
- Do not add hardware, local training, CCTV, enforcement, face recognition, queues,
  or cost-pricing assumptions.

## Notes

- Every task uses the required checkbox, sequential ID, optional `[P]`, story label
  only in story phases, and an implementation file path.
- Tests are included because the spec and constitution require automated validation;
  each story's tests precede its implementation.
- `data-model.md` is canonical for every entity field constraint. T008-T010 cite
  every field explicitly by `Entity.field`.
- No dataset, model weights, secrets, or real rider images are created or committed.
