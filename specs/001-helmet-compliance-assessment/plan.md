# Implementation Plan: Helmet Compliance Assessment

**Branch**: `001-helmet-compliance-assessment` | **Date**: 2026-12-19 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification plus the requested React/Vite, FastAPI, OpenCV,
Supabase, and hosted Roboflow model constraints.

## Summary

Deliver an authenticated web MVP for submitting front and side rider images,
returning an explainable three-state assessment, and reviewing private scan history.
Use Supabase Auth, PostgreSQL, and private Storage, with a React/Vite client and
FastAPI service. A replaceable detector adapter calls the pinned Roboflow
`motorcycle-helmet-q0wmd` version 1 hosted model. The current model's Helmet and
No Helmet object detections are evidence candidates only: neither helmet fit nor
wearing is inferred from a Helmet detection, and the chin-strap check always returns
Unable to Verify until a separate capability passes validation. The overall result
therefore cannot be Correct in this MVP.

## Technical Context

**Language/Version**: TypeScript with React/Vite; Python 3.11+ for the API and
inference integration.

**Primary Dependencies**: React, Vite, FastAPI, Pydantic, OpenCV headless,
Supabase Auth/PostgreSQL/Storage client, HTTPX or the Roboflow inference client
configured for header-only API-key transport. Pin compatible dependency versions
when application scaffolding is created.

**Storage**: Supabase PostgreSQL for assessment metadata and Supabase private Storage
for images. Supabase Auth owns user identities.

**Testing**: pytest for backend unit/integration/contract tests; Vitest and React
Testing Library for frontend tests; OpenAPI schema validation and Supabase policy
integration tests. Model quality evaluation uses a separately governed, labeled,
held-out dataset.

**Target Platform**: Current mobile and desktop browsers with camera support where
available; Python API host with outbound HTTPS access to Supabase and Roboflow.

**Project Type**: Web application with separate frontend and backend projects.

**Performance Goals**: Meet the specification target of a result within 30 seconds
for at least 95% of accepted image pairs under documented operating conditions.
Bound image decoding and hosted inference time; do not require local GPU inference
or training.

**Constraints**: Maximum 10 MB per JPEG/PNG image as specified; reject invalid,
undecodable, or excessive-dimension images. The backend performs bounded,
single-assessment processing to suit an 8 GB development laptop. Both image calls
are sent to Roboflow only after the backend validates the active disclosure version
and persists a server-generated UTC acknowledgment time. Per-user rate limits, daily
assessment quotas, maximum image size, and inference timeout are backend environment
settings. Hosted inference transmits submitted image bytes to Roboflow; provider
terms, region, retention, and processing settings must be reviewed before enabling
the integration for real riders. No credentials, real images, or datasets are
committed.

**Scale/Scope**: MVP for individual authenticated riders; two images per assessment;
history and deletion for the authenticated owner. No queue, training system, CCTV,
enforcement, face recognition, hardware, or social features.

## Constitution Check

### Pre-Design Gate

- **Safety-first and evidence-based outcomes**: PASS. A model detection is not a
  finding that a helmet is worn; insufficient evidence maps to Unable to Verify.
- **Three-state classification and explainability**: PASS. Keep the three defined
  states and provide per-check reasons and confidence information.
- **Multiple perspectives and modular vision**: PASS. Require separate front and
  side images and isolate the Roboflow integration behind a detector interface.
- **Privacy and restricted access**: PASS. Use private storage, owner-scoped access,
  server-only secrets, image retention/deletion, versioned external-processing
  disclosure, and a backend-generated acknowledgment timestamp before inference.
- **Authorization and RLS**: PASS. Authenticated users get owner-scoped reads only;
  results and ownership are not directly writable. Fixed backend operations enforce
  verified owner and lifecycle transitions.
- **Usage controls**: PASS. Atomic per-user rate and daily quotas are checked before
  inference; each assessment is limited to two bounded image calls.
- **Cloud-first separated architecture**: PASS. Use the specified React, FastAPI,
  and Supabase components without introducing alternate persistence.
- **MVP, validation, and testing**: PASS. No local GPU training; fail closed until
  model capability is validated; test contracts, error handling, and privacy policy.

### Post-Design Gate

- **No false Correct path in the current capability**: PASS. Chin-strap state is
  always Unable to Verify, so the overall state cannot be Correct. The aggregation
  rule supports Correct only after all required checks are validated and enabled.
- **Hosted model limitations**: PASS. Helmet detections remain candidate evidence;
  an empty result never proves absence, and a Helmet object never proves it is worn.
- **User-specific access and secrets**: PASS. RLS and Storage policies scope data to
  the owner; browser roles have no protected-result write policies, and privileged
  operations stay on the backend outside `VITE_` variables.
- **Consent and privacy lifecycle**: PASS. Version validation and server-side UTC
  acknowledgment persistence precede either provider call; private images are
  owner-scoped, deletable by the backend workflow, and purged within 30 days.
- **Quota and idempotency**: PASS. Duplicate keys replay the stored operation without
  another provider call; per-user limits and daily quota are reserved atomically
  before inference.
- **No unnecessary infrastructure**: PASS. Synchronous request/response processing
  avoids a queue or worker platform. A scheduled retention invocation is required
  using the eventual deployment's existing scheduler.

No constitutional violations or exceptions are required.

## Architecture and Project Structure

The browser uses Supabase Auth for sign-in and obtains a user access token. Before
submission it displays the versioned external-processing disclosure. It sends that
token, an explicit acknowledgment and disclosure version, and the two images to
FastAPI. The API validates the token, acknowledgment, active version, image bytes,
and quotas before creating a processing record. The database server records the
acknowledgment timestamp in UTC. Only then does the backend upload accepted images
to the private bucket and pass image bytes through a `Detector` interface to the
Roboflow adapter. The decision service applies conservative evidence gates, persists
checks and state, and returns a stable response. If acknowledgment is absent or
stale, neither image is sent to Roboflow.

Authenticated browser roles read only rows owned by their JWT subject. They cannot
insert, update, or delete assessment, check, image-metadata, or usage rows directly.
Owner image uploads use the user's JWT and a Storage `INSERT` policy constrained to
an existing processing assessment and the exact owner/path. This MVP has no
browser-facing image preview, so no client Storage `SELECT` policy is granted.

The backend uses fixed, reviewed Postgres procedures for assessment creation,
finalization/failure, usage accounting, and metadata deletion. It validates the
user token at the API boundary, derives the owner only from that verified token, and
never exposes a generic database proxy. A server-only Supabase service-role
credential is required for these procedures and Storage deletion because it bypasses
RLS. Its exact purposes are the controlled write lifecycle and retention cleanup of
expired image paths. Keep it in backend secret storage, never send it to the browser,
limit access to the API/cleanup process, and audit/rotate it. Normal reads and image
uploads remain user-JWT scoped. History returns assessment metadata, not public
object URLs.

```text
specs/001-helmet-compliance-assessment/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
└── contracts/
    └── openapi.yaml

frontend/
├── src/
│   ├── auth/
│   ├── components/
│   │   └── capture/
│   ├── pages/
│   └── services/
└── tests/
    ├── component/
    └── contract/

backend/
├── app/
│   ├── api/v1/
│   ├── auth/
│   ├── cv/
│   │   ├── providers/
│   │   └── decision.py
│   ├── db/
│   ├── schemas/
│   ├── services/
│   └── settings.py
└── tests/
    ├── contract/
    ├── integration/
    └── unit/
```

**Structure Decision**: Separate `frontend/` and `backend/` projects, matching the
constitution's architecture boundary. Keep provider code, decision logic, API
contracts, and persistence concerns distinct. The repository currently contains
planning artifacts only; this tree is proposed for the later implementation phase.

## RLS and Authorization Policies

- **`assessments`**: authenticated users receive `SELECT` only with
  `user_id = auth.uid()`. There are no authenticated `INSERT`, `UPDATE`, or `DELETE`
  policies or grants. This protects owner IDs, overall state, reasons, model metadata,
  confidence, and consent audit fields from client changes.
- **`assessment_images`**: authenticated users receive `SELECT` only when the image's
  owner matches `auth.uid()` and an `EXISTS` lookup confirms the parent assessment is
  owned by the same user. No authenticated write policies or grants are defined.
- **`assessment_checks`**: authenticated users receive `SELECT` only through an
  `EXISTS` lookup confirming the parent assessment belongs to `auth.uid()`. There are
  no authenticated write policies or grants.
- **`assessment_usage_events`**: RLS is enabled with no browser-role policy or table
  grants; quota and idempotency procedures are the only access path.
- **Private Storage bucket**: keep it non-public. Permit authenticated `INSERT` only
  for the caller's first path segment and an exact image metadata path linked to that
  caller's processing assessment. Define no browser `SELECT`, `UPDATE`, or `DELETE`
  policies. Cross-owner paths and objects not referenced by an authorized assessment
  are denied.
- Grant `EXECUTE` on fixed backend procedures only to the backend server role;
  explicitly revoke `PUBLIC`, `anon`, and `authenticated`. Fix procedure
  `search_path`, qualify objects, validate lifecycle transitions, and validate every
  owner against the user ID derived from the verified bearer token. Do not accept
  client-supplied result fields, confidence, owner IDs, or consent timestamps.
- The service-role key bypasses RLS; it is a narrowly used server-side exception,
  not a substitute for user authorization. It is restricted to fixed procedure calls
  for admitted assessment creation/result persistence, explicit owner-verified
  deletion, and scheduled expired-image cleanup. No endpoint may proxy arbitrary
  SQL, storage paths, or service-role operations. All object deletion happens after
  the backend confirms ownership; metadata deletion is finalized only after object
  deletion succeeds.

## API and Processing Design

The API is versioned under `/api/v1`. The bearer token is a Supabase user access
token; FastAPI MUST validate its signature, issuer, audience, and expiry before using
the subject as `user_id`. The browser never supplies an authoritative owner ID.
Detailed request/response schemas and error codes are in [contracts/openapi.yaml](./contracts/openapi.yaml).

`POST /assessments` accepts `front_image`, `side_image`,
`external_inference_acknowledged=true`, and `external_inference_disclosure_version`
as multipart fields. The backend compares the version to the active
`EXTERNAL_INFERENCE_DISCLOSURE_VERSION`; it rejects missing/false acknowledgment or
version mismatch before any provider call. It ignores/rejects any client timestamp
field. On admission, the database server generates the UTC
`external_inference_acknowledged_at`; both audit fields are persisted before hosted
inference.

Validate file count, allowed JPEG/PNG types, actual decoded format, per-image size,
decoded dimensions/pixel count, and basic quality before admission or inference. Set
`MAX_IMAGE_BYTES` no higher than 10,000,000 bytes and enforce a bounded total request
size. Generate storage paths server-side as
`{user_id}/{assessment_id}/{perspective}`; never use a client filename as an object
key. Upload each validated object under the user's JWT and the restricted Storage
insert policy. Send at most two separate image requests, one for each perspective,
through the hosted detector. `INFERENCE_TIMEOUT_SECONDS` bounds each request and
must leave room for the 30-second end-to-end success target.

### Consent and Idempotency

- The frontend shows the disclosure text and its version before image submission.
  Submit remains unavailable until the rider acknowledges it. The API revalidates
  the required true acknowledgment and exact active version independently.
- The server checks an existing `(user_id, Idempotency-Key)` before quota admission.
  A completed/failed duplicate returns the stored outcome; an in-progress duplicate
  returns its current status. It never invokes the provider again. A new user
  submission gets a fresh key. Idempotency records are retained for at least 30 days.
  If the assessment was deleted but its usage record remains, return a consumed-key
  conflict without reprocessing.
- Same-key retries do not consume additional quota or inference calls. New admitted
  attempts consume quota even if a later provider call fails, preventing retry loops
  from bypassing limits.

### Request Limits and Inference Usage

- Load and validate these backend-only environment settings at startup:
  `ASSESSMENT_RATE_LIMIT_COUNT`, `ASSESSMENT_RATE_LIMIT_WINDOW_SECONDS`,
  `DAILY_ASSESSMENT_QUOTA`, `MAX_IMAGE_BYTES`, `INFERENCE_TIMEOUT_SECONDS`,
  `EXTERNAL_INFERENCE_DISCLOSURE_VERSION`, and `ROBOFLOW_INFERENCE_ENABLED`.
  Require positive numeric limits, cap image size at 10,000,000 bytes, and reject
  invalid configuration rather than silently defaulting to unlimited use.
- Atomically serialize admission per authenticated user, check the configured
  rolling request window and UTC daily quota, and record one usage event before
  inference. Reject exhausted limits with HTTP 429 and a stable, understandable
  error code; do not upload images or call the provider after quota rejection.
- Record two images per admitted assessment and increment an image-call attempt
  immediately before each hosted request. Estimate inference usage by summing
  attempted image calls, not assessment count alone. One complete assessment
  normally means two image calls; a partial failure may mean fewer. Do not convert
  estimates into a monetary amount. Actual consumption depends on Roboflow's current
  pricing and configuration.
- Map Roboflow throttling to a safe provider-rate-limit/unavailable error, preserve
  a safe `Retry-After` hint if supplied, and never retry an ambiguous timeout
  automatically. Distinguish provider throttling from the user's own 429 quota
  exhaustion.
- Enforce idempotency at the persisted admission boundary. Concurrent submissions
  with the same user/key serialize so at most one starts the two provider calls.

### Detector Adapter and Decision Rules

- The Roboflow adapter is configured for model project `motorcycle-helmet-q0wmd`,
  version `1`, and sends each image to
  `https://serverless.roboflow.com/infer/object_detection` as a JSON base64 image
  with `model_id=project/version`. Keep the API key in a backend-only environment
  variable and send it as a Bearer authorization header; never place it in a query
  string, URL, frontend variable, or log.
- Normalize provider responses into class label, score, bounding box, image
  dimensions, and provider/model version. Keep provider-specific payloads and errors
  inside the adapter. An empty detection list is not proof of no helmet.
- Until validation approves the Helmet/No Helmet classes and thresholds for rider
  images, detections are diagnostic evidence only and the helmet check is Unable to
  Verify. After validation, a supported, high-confidence No Helmet result may be
  Incorrect only when its class semantics and rider-scene behavior are confirmed.
- A Helmet object detection does not prove that the helmet is worn correctly or even
  worn by the pictured rider. That result remains Unable to Verify for the wearing
  check. Low-confidence, conflicting, occluded, or out-of-scope predictions are
  Unable to Verify.
- The chin-strap check always returns Unable to Verify in this MVP. Do not infer
  fastening from helmet detections, image proximity, or a generic model.
- Overall aggregation is deterministic: any evidence-backed Incorrect check makes
  the overall result Incorrect; otherwise any Unable to Verify check makes it Unable
  to Verify; Correct is possible only when every required check has separately
  validated affirmative evidence. Given the MVP chin-strap rule, Correct is
  unreachable.
- Each check returns a reason code, human-readable evidence explanation, and its
  model confidence score when available. A missing score is explicitly unavailable;
  scores are not probabilities of rider safety. Do not invent a combined safety
  confidence.

### Privacy, Retention, and Failure Handling

Before submitting images to hosted inference, the UI MUST tell the rider that both
views are transmitted to Roboflow for processing and obtain the product's required
acknowledgment against the active disclosure version. Confirm provider processing terms, region, retention, and
active-learning/training settings before real-user deployment. If the review is not
complete or the provider cannot meet the applicable privacy requirements, keep
hosted inference disabled and return Unable to Verify; a private Supabase bucket does
not make the external transfer private.

The assessment screen and each result MUST label this as an evidence-limited MVP,
not a validated helmet-compliance detector. State that the selected model detects
Helmet and No Helmet objects; a detected helmet does not prove that the rider is
wearing it or that fit is correct; chin-strap fastening cannot currently be verified;
the chin-strap check always returns Unable to Verify; and overall Correct is
unreachable. Provide the reason for each unavailable check and do not imply that
object detection guarantees rider safety.

Store images in a non-public Supabase bucket with per-user Storage policies and no
permanent public URLs. Keep images for no more than 30 days after assessment
completion, delete sooner on owner request, and keep only disclosed assessment
metadata after normal image expiry. A retention job uses the deployment's existing
scheduler to remove expired objects and mark image references deleted. User-requested
deletion removes images and the assessment; confirm success only after storage
deletion succeeds. Never log image bytes, auth tokens, provider keys, signed URLs, or
raw provider request headers.

## Testing Strategy

- **Decision unit tests**: exercise all overall states and combinations; prove that
  absent detections, helmet-object detections, low confidence, unvalidated model
  status, and every chin-strap result cannot create Correct. Test Incorrect only
  from explicit, validated evidence.
- **Image/API tests**: test JPEG/PNG acceptance; spoofed MIME, wrong perspective,
  malformed and oversized files, excessive dimensions, blur/quality failure,
  missing image, and safe user-facing errors.
- **Provider adapter contract tests**: use mocked responses for the configured
  project/version, class names, malformed payloads, confidence bounds, timeouts,
  429s, and 5xx responses. Tests MUST not require or print a live API key.
- **Auth and data integration tests**: verify invalid/expired tokens fail, owner
  isolation holds for assessment rows and private Storage paths, service credentials
  are absent from browser bundles, and deletion/retention removes image access.
- **Consent tests**: missing/false acknowledgment and missing/outdated disclosure
  version are rejected before any Roboflow call or image transmission. Verify the
  persisted acknowledgment timestamp is generated by the database server in UTC,
  the accepted version is stored, and a client-supplied timestamp cannot override it.
- **RLS and protected-write tests**: authenticate as two users and prove each can
  read only their assessment and child records. Direct authenticated attempts to
  insert/update/delete assessment outcomes, model predictions, confidence, ownership,
  image metadata, checks, or usage rows must fail. Verify child records cannot be
  associated with another user's assessment.
- **Storage policy tests**: deny anonymous and cross-user object access; allow only
  the authenticated owner to upload to a matching processing assessment path. Verify
  browser reads/deletes are denied and backend deletion removes objects before
  metadata is reported deleted.
- **Quota and idempotency tests**: configure low per-user and daily limits; prove
  exhaustion returns a user-quota error before upload/inference. Concurrent duplicate
  keys and retries after completion or failure must not trigger extra image calls or
  consume quota twice.
- **Frontend tests**: verify two-view capture/upload guidance, camera-denial fallback,
  disclosure text/version shown before submit, submit blocked until acknowledgment,
  model limitations and unverified-state reasons, loading/error states, and
  history/deletion flows. It must state that overall Correct is unreachable in this
  MVP and never present the detector as fully validated.
- **Provider/quota error tests**: simulate provider 429, 5xx, timeout, and unavailable
  responses; confirm safe distinct errors, no fabricated completed result, and no
  automatic duplicate inference after an ambiguous failure.
- **Usage estimate tests**: a successful two-view submission records two attempted
  image calls; a one-view provider failure records the attempts actually dispatched.
  Do not assert or hard-code provider monetary prices.
- **Model validation gate**: maintain a labeled, permissioned, representative
  validation dataset outside the repository. Split by rider/scene to avoid leakage;
  report per-class precision/recall, confidence calibration, unsupported conditions,
  and false-Correct counts. Define acceptance thresholds before evaluating the
  held-out split. Keep decision outputs disabled until review approves the report.
- **End-to-end acceptance**: run the scenarios in [quickstart.md](./quickstart.md)
  against a non-production Supabase project and a mocked detector first. Live hosted
  inference is a separate opt-in check after privacy review and secret setup.

## Local Development Setup

The 8 GB laptop needs only the browser toolchain, Python API, OpenCV CPU processing,
and network access. No GPU, local model weights, training, datasets, or private image
fixtures are required. Use the mocked detector for ordinary development and
automated tests; mock front and side calls independently, including provider errors.
Live hosted inference is disabled by default and may be enabled only after privacy
review and explicit backend secret configuration. Configure developer-only secrets
using ignored `.env` files and provide a committed `.env.example` containing names
and non-secret examples only. Frontend variables may contain only the Supabase
project URL and public publishable/anon key; Supabase service-role and Roboflow keys
remain backend-only.

Set backend environment values for the active disclosure version, inference feature
gate, per-user window limit, daily assessment quota, image-size cap, and inference
timeout. Keep non-secret local values documented in `.env.example`; do not commit
actual credentials or any rotated provider key.

Set up Supabase Auth, a PostgreSQL schema with RLS, and a private Storage bucket in a
development project. The implementation phase must add documented migrations,
environment validation, and commands matching [quickstart.md](./quickstart.md).

## Complexity Tracking

No constitution violations. Separate frontend/backend projects, provider adapter,
and assessment tables are required boundaries for the specified product and security
model; no additional service or infrastructure is introduced.
