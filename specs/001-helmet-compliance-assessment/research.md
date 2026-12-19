# Research: Helmet Compliance Assessment

## Decisions

### Hosted model integration

- **Decision**: Call the configured Roboflow Serverless API for
  `motorcycle-helmet-q0wmd` version `1` behind a backend-only detector adapter.
  Use `https://serverless.roboflow.com/infer/object_detection` with
  `model_id=project/version` and a JSON base64 image value. Configure API-key
  transport in an `Authorization: Bearer` header, not a query string. Normalize the
  response to a provider-independent detection shape.
- **Rationale**: The user selected hosted inference and cannot assume downloadable
  weights are available. An adapter keeps hosted inference replaceable by a later
  local runtime without changing assessment policy.
- **Alternatives considered**: Downloading model weights or training locally is out
  of scope, unsupported as an assumption, and unsuitable for the 8 GB laptop. Direct
  provider calls from the browser are rejected because that exposes the model key.
- **Source**: [Roboflow Serverless API](https://docs.roboflow.com/deployment/roboflow-cloud/serverless-api);
  [Serverless API REST schema](https://docs.roboflow.com/assets/deployment/.gitbook/assets/serverless-api.json);
  [Inference SDK configuration](https://docs.roboflow.com/reference/inference/inference-sdk/configuration).

### Evidence and state decisions

- **Decision**: Treat Helmet/No Helmet outputs as candidate detections, not proof of
  fit, wearing, or absence. An empty detection is not evidence that no helmet is
  present. Keep the helmet classification gate disabled until class semantics,
  thresholds, and performance are validated on representative held-out rider images.
  Chin-strap state is Unable to Verify for every MVP assessment.
- **Rationale**: The chosen model detects helmet-related objects only; it is not
  validated for helmet wearing or motorcycle chin-strap fastening. Fail-safe results
  preserve the constitutional three-state rules.
- **Alternatives considered**: Treating a Helmet box as Correct or an empty result as
  Incorrect is rejected because neither inference is supported. A new
  motorcycle-specific chin-strap model may be considered only after separate
  validation and approval.
- **Validation**: Build a permissioned labeled set reflecting intended front/side
  views, riders, helmet styles, lighting, occlusion, and capture quality. Split by
  rider/scene; report per-class precision and recall, calibration, out-of-scope
  behavior, and false-Correct outcomes. Set numerical acceptance thresholds before
  held-out evaluation. Do not enable a decision rule until reviewed results meet
  approved thresholds. Keep all datasets and private images outside Git.

### Identity and data authorization

- **Decision**: The React client uses Supabase Auth. It sends its access token to
  FastAPI, which validates signature, issuer, audience, and expiry. Authenticated
  users have owner-scoped read policies only for assessment data. The API uses the
  user JWT for eligible Storage uploads and fixed server-side procedures for
  protected assessment writes.
- **Rationale**: The user identity must come from verified credentials, not request
  fields. Row policies keep reads owner-scoped, while no direct user write policy
  allows clients to forge results, confidence, or ownership.
- **Alternatives considered**: Trusting a decoded, unverified JWT or accepting a
  client-supplied user ID is rejected. Broad authenticated `INSERT`, `UPDATE`, or
  `DELETE` policies are rejected. Because controlled result persistence and deletion
  require protected writes, a server-only service role is used only by fixed
  owner-checked procedures and retention cleanup; it is never exposed to the browser
  and no generic database proxy is allowed.
- **Sources**: [Supabase JWTs](https://supabase.com/docs/guides/auth/jwts);
  [Postgres RLS](https://supabase.com/docs/guides/database/postgres/row-level-security);
  [Storage access control](https://supabase.com/docs/guides/storage/security/access-control);
  [Storage ownership](https://supabase.com/docs/guides/storage/security/ownership).

### Assessment table and Storage policies

- **Decision**: Enable RLS on assessments, image metadata, checks, and usage events.
  Authenticated users get `SELECT` only for assessments where `user_id = auth.uid()`;
  child image/check reads require an `EXISTS` owner check on the parent. Browser roles
  receive no protected assessment/result insert, update, or delete policies or grants.
  The private bucket has only an authenticated insert policy for the user's exact
  object path linked to that user's processing assessment; no browser object read,
  update, or delete is granted because image preview is out of MVP scope.
- **Rationale**: Child rows and objects must not become an indirect path to another
  user's assessment. With no client write policy, prediction, confidence, owner, and
  disclosure audit fields cannot be changed through the public database API.
- **Privileged-operation boundary**: A backend-only service role bypasses RLS. Use it
  only for fixed Postgres procedures that create/finalize/fail assessments and
  maintain quota/idempotency records, owner-verified image/metadata deletion, and
  scheduled removal of expired objects. Revoke procedure execution from `PUBLIC`,
  `anon`, and `authenticated`; use a fixed `search_path`, explicit state/owner
  validation, secret storage, auditing, and no arbitrary SQL/Storage proxy. The
  FastAPI layer derives the owner from a verified token before invoking a procedure.
- **Alternatives considered**: Direct user table writes with broad RLS policies are
  rejected because users could forge results or mutate ownership. Service-role
  access for reads or arbitrary operations is rejected.

### Versioned external-inference acknowledgment

- **Decision**: The frontend displays the current Roboflow image-processing
  disclosure and submits a true acknowledgment plus the disclosure version.
  FastAPI compares the submitted version with
  `EXTERNAL_INFERENCE_DISCLOSURE_VERSION`; it rejects missing, false, or outdated
  acknowledgment before provider invocation. The database server creates and stores
  `external_inference_acknowledged_at` in UTC along with
  `external_inference_disclosure_version` before any image is transmitted. Do not
  accept a timestamp from the client.
- **Rationale**: Version binding makes the audit record identify the exact disclosure
  the rider accepted. Server-side time cannot be forged by a modified browser.
- **Alternatives considered**: A client-only checkbox, accepting arbitrary disclosure
  versions, or trusting a client timestamp are rejected. No image may be sent to
  Roboflow when version validation fails.

### Image upload and storage

- **Decision**: Accept multipart uploads at FastAPI; enforce per-file and total size,
  JPEG/PNG allowlist, decoded-format checks, and decoded-dimension limits. Decode
  with OpenCV, use generated object paths in a private Supabase bucket, and associate
  each image with its assessment and owner. Use an application limit below the
  provider's documented upload maximum.
- **Rationale**: MIME type and client filename are not trustworthy. Decoding and
  dimension checks constrain malformed files and memory use; private storage
  supports history and retention without public URLs.
- **Alternatives considered**: Public buckets and user-provided object names are
  rejected. Direct client-to-provider inference is rejected because it exposes
  credentials and bypasses server-side validation.
- **Sources**: [FastAPI file uploads](https://fastapi.tiangolo.com/tutorial/request-files/);
  [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html);
  [Supabase private downloads](https://supabase.com/docs/guides/storage/serving/downloads).

### External inference privacy

- **Decision**: Disclose before submission that submitted images are sent to Roboflow
  hosted inference. Confirm provider processing terms, region, retention, and
  active-learning/training settings before enabling real-user assessments. Transfer
  bytes from the server; do not expose a public Storage URL. Keep inference disabled
  if required privacy review is incomplete.
- **Rationale**: Supabase private storage does not constrain the separate provider
  that receives image bytes. Front images can include identifiable faces even though
  the application does not perform face recognition.
- **Alternatives considered**: Assuming all hosted-provider data is immediately
  deleted or remains within Supabase is rejected. Self-hosting could avoid that
  transfer later but requires model/runtime availability and is not the selected
  prototype.
- **Sources**: [Roboflow deployment choices](https://docs.roboflow.com/deployment/choosing-a-deployment);
  [Roboflow inference configuration](https://docs.roboflow.com/reference/inference/inference-sdk/configuration).

### Timeouts, errors, and retries

- **Decision**: Use bounded connection/read/write timeouts with headroom for hosted
  cold starts. Return explicit provider timeout/unavailable errors and do not
  automatically retry ambiguous inference timeouts. Enforce application idempotency
  to prevent duplicate database assessments on client retry.
- **Rationale**: Inference may be billable and an ambiguous timeout does not establish
  whether the provider processed the request. Avoiding blind retry prevents
  duplicate cost and prevents errors from becoming success-shaped results.
- **Alternatives considered**: Unbounded waits and automatic retry of all errors are
  rejected. A later operational review may permit a capped retry for known
  rate-limit/transient responses if latency and provider billing behavior are
  understood.
- **Sources**: [Roboflow production checklist](https://docs.roboflow.com/deployment/production-checklist);
  [HTTPX timeouts](https://www.python-httpx.org/advanced/timeouts).

### Request quotas and usage estimation

- **Decision**: Configure the per-user rolling request limit, its window, the UTC
  daily assessment quota, maximum image size, and per-image inference timeout through
  validated backend environment settings. Enforce limits atomically at assessment
  admission before hosted calls. A newly admitted assessment sends two image calls;
  track attempted image calls separately to estimate provider usage.
- **Rationale**: Quota checks prevent uncontrolled use while preserving the requested
  two-view workflow. Tracking image calls reflects provider usage more closely than
  counting assessments when one of the two calls fails.
- **Idempotency**: Look up a user's idempotency key before quota admission. A replay
  returns the prior status/result and never starts another provider request or
  consumes quota again. Keep the key and usage event long enough for the daily quota
  and replay window.
- **Provider throttling**: A provider 429 is an upstream rate-limit error, distinct
  from HelmetCheck's user quota 429. Return a clear safe provider-unavailable error,
  preserve a safe retry hint if present, and do not automatically repeat ambiguous
  inference. An application quota exhaustion causes no image provider call.
- **Cost statement**: Report attempted image-request counts, not currency. No provider
  price is assumed; actual consumption depends on Roboflow's current pricing and
  configuration.
- **Alternatives considered**: Unbounded calls, fixed unconfigurable quotas, and
  guessed monetary costs are rejected. No queue or extra infrastructure is added.

### Browser/API boundary

- **Decision**: Restrict FastAPI CORS to configured frontend origins and explicitly
  allow authorization and idempotency headers. Keep CORS separate from
  authentication and authorization.
- **Rationale**: Cross-origin access is needed for separate frontend/backend origins;
  CORS does not protect API routes from unauthorized requests.
- **Source**: [FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/).

## Configuration and Security Notes

- Supabase project URL and public publishable/anon key may be exposed to the browser
  only with RLS enabled. Supabase service-role and Roboflow API keys are backend-only.
- Configure the Roboflow SDK for header-only key transport; its documented
  configuration describes a legacy transport mode. Never put keys in URLs, committed
  files, logs, or `VITE_` variables.
- A key included in an untrusted request or chat should be treated as exposed and
  rotated before use; it is not recorded in these artifacts.
- Signed Storage URLs are bearer credentials until expiry. This MVP does not require
  historical image preview; do not issue image URLs unless a later requirement needs
  them.
- The result UI must identify the detector as evidence-limited: the model detects
  Helmet and No Helmet objects but does not establish that the rider wears a detected
  helmet or that fit is correct. The chin-strap assessment always returns Unable to
  Verify, so overall Correct is unreachable in this MVP. Explain unavailable results
  plainly and never imply safety from an object detection.
