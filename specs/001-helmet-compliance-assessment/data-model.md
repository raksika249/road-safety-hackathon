# Data Model: Helmet Compliance Assessment

## Ownership and relationships

Supabase Auth owns identities in `auth.users`. No separate profile table is required
for the MVP. Each assessment belongs to one authenticated user and owns exactly one
front and one side image plus its two individual checks.

```text
auth.users 1 ─── * assessments
assessments 1 ─── 2 assessment_images (front, side)
assessments 1 ─── 2 assessment_checks (helmet, chin_strap)
assessment attempts 1 ─── 1 assessment_usage_events
```

All timestamps are UTC. UUID primary keys are generated server-side or by PostgreSQL.
User identity is taken from a verified Supabase token, never from an untrusted body
field.

## Entities

### `assessments`

One assessment attempt and its overall result.

| Field | Type / constraint | Meaning |
|---|---|---|
| `id` | UUID primary key | Assessment identifier |
| `user_id` | UUID, FK to `auth.users.id`, not null | Authorized owner |
| `idempotency_key` | Text, nullable; unique with `user_id` when present | Deduplicates client retries |
| `status` | `processing`, `completed`, `failed`, `deleting` | Processing and lifecycle state |
| `overall_state` | `Correct`, `Incorrect`, `Unable to Verify`, nullable until completed | Exactly one final classification |
| `reason` | Text, not null when completed | Overall explanation, not a safety guarantee |
| `created_at` | Timestamp with time zone | Submission time |
| `completed_at` | Timestamp with time zone, nullable | Completion time |
| `model_provider` | Text, nullable | Provider identifier |
| `model_project` | Text, nullable | Configured project name |
| `model_version` | Text, nullable | Pinned model version |
| `retention_expires_at` | Timestamp with time zone, nullable | Image expiration deadline |
| `failure_code` | Text, nullable | Sanitized non-sensitive error category |
| `external_inference_acknowledged_at` | Timestamp with time zone, not null | Database-server UTC time when active disclosure was acknowledged |
| `external_inference_disclosure_version` | Text, not null | Active disclosure version accepted for this assessment |

Constraints:

- `overall_state` is null until `status = completed`; completed rows have exactly
  one allowed overall state and a non-empty reason.
- `idempotency_key` uniqueness is scoped to the user.
- The backend validates the submitted disclosure version against its active
  configuration before any provider call. The database server generates the
  acknowledgment timestamp when the assessment is admitted; the API does not accept
  a client-supplied timestamp.
- Acknowledgment time and version are persisted before either image is sent to
  Roboflow. A missing, false, or outdated acknowledgment rejects the request without
  provider transmission.
- Index `(user_id, created_at DESC)` for history and `(status, retention_expires_at)`
  for lifecycle cleanup.
- Failed or processing records never masquerade as completed results.

### `assessment_images`

One private image for each required perspective.

| Field | Type / constraint | Meaning |
|---|---|---|
| `id` | UUID primary key | Image record identifier |
| `assessment_id` | UUID, FK to assessments, not null | Parent assessment |
| `user_id` | UUID, FK to auth.users.id, not null | Duplicated owner for direct RLS checks |
| `perspective` | `front` or `side`, not null | Required view role |
| `storage_bucket` | Text, not null | Private Storage bucket |
| `storage_path` | Text, nullable after deletion | Server-generated object key |
| `media_type` | `image/jpeg` or `image/png` | Verified decoded format |
| `byte_size` | Positive integer, maximum 10 MB (10,000,000 bytes) | Accepted file size |
| `width`, `height` | Positive integers | Decoded dimensions |
| `quality_status` | `accepted` or `rejected` | Pre-inference validation result |
| `uploaded_at` | Timestamp with time zone | Storage upload time |
| `expires_at` | Timestamp with time zone | No later than assessment completion + 30 days |
| `deleted_at` | Timestamp with time zone, nullable | Confirmed deletion time |

Constraints:

- Unique `(assessment_id, perspective)`; every completed assessment has exactly one
  accepted front and one accepted side image.
- A composite relationship `(assessment_id, user_id)` references the same owner on
  `assessments`.
- `storage_path` is generated as `{user_id}/{assessment_id}/{perspective}` with a
  server-controlled extension. Do not persist the submitted filename.
- When the image is deleted, clear `storage_path` and set `deleted_at`; retain only
  fields permitted by the disclosed metadata policy.

### `assessment_checks`

Evidence and state for the helmet and chin-strap check.

| Field | Type / constraint | Meaning |
|---|---|---|
| `id` | UUID primary key | Check identifier |
| `assessment_id` | UUID, FK to assessments, not null | Parent assessment |
| `check_type` | `helmet` or `chin_strap`, not null | Assessment dimension |
| `state` | `Correct`, `Incorrect`, or `Unable to Verify` | Check outcome |
| `reason_code` | Text, not null | Stable UI/test code for the explanation |
| `reason` | Text, not null | User-facing evidence explanation |
| `confidence_score` | Numeric in `[0,1]`, nullable | Model confidence if meaningful and available |
| `confidence_status` | `available`, `low`, `unavailable`, `not_validated` | Interpretation status |
| `evidence_perspective` | `front`, `side`, or `both`, nullable | Source view(s) for the conclusion |
| `created_at` | Timestamp with time zone | Check creation time |

Constraints:

- Unique `(assessment_id, check_type)`; each completed assessment has exactly one
  helmet check and one chin-strap check.
- Confidence is model/system confidence, never probability of rider safety. Do not
  invent a combined confidence score for the overall result.
- MVP chin-strap rows always have `state = Unable to Verify`,
  `confidence_status = not_validated`, and null confidence score.
- A helmet-object detection cannot create a `Correct` wearing check. Empty output
  cannot create an `Incorrect` no-helmet check. Any enabled `Incorrect` check must
  reference a validated model capability and sufficient evidence.

### `assessment_usage_events`

One admitted assessment submission used for idempotency, per-user request limits,
daily quotas, and inference-usage estimates. This is internal operational metadata,
not a user-facing history feature.

| Field | Type / constraint | Meaning |
|---|---|---|
| `id` | UUID primary key | Usage event identifier |
| `user_id` | UUID, FK to `auth.users.id`, not null | Authenticated owner |
| `assessment_id` | UUID, nullable, FK with `ON DELETE SET NULL` | Assessment, detached if owner deletes its result |
| `idempotency_key` | Opaque text, not null; unique with `user_id` | Prevents duplicate assessment and inference work |
| `accepted_at` | Timestamp with time zone, not null | Server-generated UTC admission time |
| `image_count` | Integer, exactly 2 | Images submitted for this assessment |
| `inference_attempt_count` | Integer from 0 to 2 | Number of image calls attempted at the provider boundary |
| `expires_at` | Timestamp with time zone | Usage/idempotency record expiration, at least 30 days after admission |

Constraints and accounting:

- The backend checks for an existing `(user_id, idempotency_key)` before charging
  quota. A replay returns the prior in-progress/completed/failed outcome and never
  invokes inference again. A new user action gets a new idempotency key.
- If an owner deletes the assessment while its usage event remains in the replay
  window, a duplicate key returns a consumed-key conflict without creating a new
  assessment or inference call.
- Each newly admitted, validated assessment consumes one per-user request and one
  daily assessment quota, even if a later provider call fails. Invalid image or
  invalid consent requests rejected before admission do not consume an assessment
  quota.
- The backend serializes quota admission per user in a database transaction. It
  checks the configured rolling request window and UTC daily quota and inserts the
  usage event atomically before provider calls.
- Increment `inference_attempt_count` immediately before each of the two image
  calls. Aggregate attempted image calls, not successful assessments, to estimate
  provider usage. Timeouts can make the provider's final billing count uncertain;
  this is an estimate, not a monetary-cost calculation.
- Retain the event for at least 30 days to preserve daily counting and idempotent
  replay. Purge expired events after they are no longer needed for either control.

## State and lifecycle rules

```text
processing ──successful checks──> completed
processing ──validation/provider/storage failure──> failed
completed ──owner deletion──> deleting ──confirmed object deletion──> row removed
completed ──retention expiry──> completed with images marked deleted
```

- Overall aggregation is: if any evidence-backed check is `Incorrect`, overall is
  `Incorrect`; else if any check is `Unable to Verify`, overall is
  `Unable to Verify`; otherwise overall is `Correct`.
- With the MVP chin-strap check fixed at `Unable to Verify`, overall `Correct` is
  unreachable. Keep that invariant in the decision service and tests.
- Owner-requested assessment deletion removes its images first, then the assessment
  metadata. Do not report success while object deletion is unconfirmed.
- Retention expiry removes image objects and references but leaves only permitted
  assessment/check metadata as disclosed in the product policy.

## Authorization and retention

- Enable PostgreSQL RLS on `assessments`, `assessment_images`,
  `assessment_checks`, and `assessment_usage_events`.
- **Assessments**: grant authenticated users `SELECT` only, with
  `USING (user_id = auth.uid())`. Define no authenticated `INSERT`, `UPDATE`, or
  `DELETE` policy and revoke those table privileges. In particular, users cannot
  set or change ownership, state, model predictions, reasons, confidence, or
  disclosure audit fields.
- **Images**: grant authenticated users `SELECT` only when `user_id = auth.uid()`
  and an `EXISTS` check confirms the parent assessment has the same owner. Define no
  authenticated insert/update/delete policy for image metadata.
- **Checks**: grant authenticated users `SELECT` only through an `EXISTS` check
  confirming the parent assessment belongs to `auth.uid()`. Define no authenticated
  insert/update/delete policy; result and confidence fields are immutable to users.
- **Usage events**: define no authenticated policies or table grants. Only the
  backend admission/accounting procedures can read or mutate these rows.
- **Private Storage bucket**: keep the bucket non-public. Allow authenticated
  `INSERT` only when the first object-path segment equals `auth.uid()`, a matching
  image metadata row exists for that user and exact path, and its assessment is in
  `processing`. Do not define authenticated `SELECT`, `UPDATE`, or `DELETE` policies
  for browser clients; this MVP has no image-preview feature. This denies cross-owner
  object access and prevents users from deleting objects outside the application
  deletion workflow.
- All assessment creation/finalization/failure transitions, child metadata writes,
  user-requested object deletion, retention deletion, and usage accounting use
  fixed backend operations only. Revoke their database procedure execution from
  `PUBLIC`, `anon`, and `authenticated`; grant execution only to the backend's
  server-side role. Procedures must use a fixed `search_path`, fully qualified
  objects, validate state transitions, and accept owner IDs only from FastAPI after
  token verification. Never expose a generic database or Storage proxy.
- **Privileged-operation exception**: Supabase `service_role` bypasses RLS and is
  needed only for controlled assessment writes/finalization and image deletion
  after FastAPI verifies the caller owns the assessment, plus retention cleanup of
  expired paths. Keep the key in backend secret storage, never send it to the
  browser, limit access to the API/cleanup process, call only fixed reviewed
  procedures and owner-checked operations, and audit/rotate the credential. Normal
  owner reads and assessment image uploads remain scoped to the user's JWT and RLS.
- The API deletion workflow marks the assessment `deleting`, removes the two
  Storage objects, and only then removes assessment metadata. If object deletion
  fails, retain retryable metadata and do not report deletion as complete.
- Purge image objects no later than 30 days after completion, or earlier on owner
  request. A scheduled job must be monitored and retry failed deletions; records of
  images are marked deleted only after Storage confirms deletion.
- Enforce `ASSESSMENT_RATE_LIMIT_COUNT` within
  `ASSESSMENT_RATE_LIMIT_WINDOW_SECONDS` and `DAILY_ASSESSMENT_QUOTA` per user.
  Require positive, validated settings at startup. Set `MAX_IMAGE_BYTES` no higher
  than 10,000,000 bytes and bound `INFERENCE_TIMEOUT_SECONDS`. Quota exhaustion
  returns a clear rate-limit response before either provider call.
- One assessment sends two image calls to hosted inference. Report estimated
  consumption as the sum of attempted front/side image calls, including failed or
  timed-out attempts where the call was dispatched. Actual billable usage depends on
  Roboflow's current pricing and configuration and is not guaranteed by this estimate.
- Keep any model provider response fields persisted to the minimum needed for
  explanation and audit. Do not store face embeddings, face identity, or unnecessary
  raw images in logs.
