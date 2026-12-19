# Quickstart: Helmet Compliance Assessment

This guide covers the implemented Setup, Foundational, and User Story 1 phases.
Authenticated riders can submit front and side images, receive evidence-limited
assessment results from mocked inference, and review the current disclosure. History
and image deletion are not implemented. Roboflow inference remains disabled by default.

## Prerequisites

- Node.js LTS and npm.
- Python 3.11+ and pip.
- Supabase CLI and Docker Desktop for the local Auth, PostgreSQL, and Storage stack.
- No Roboflow key, GPU, model weights, dataset, or rider images are needed.

## Local setup

From the repository root in PowerShell:

```powershell
Copy-Item .env.example .env
Copy-Item frontend\.env.example frontend\.env
npm --prefix frontend install
python -m pip install -e "backend[dev]"
supabase start
supabase db reset
supabase status -o env
```

Use the local Supabase CLI output to fill the backend values in root `.env`, including
the local API URL, anon key, service-role key, and JWT secret. Put only the local API
URL and public anon key in `frontend/.env`; Vite loads the frontend-local env file.
Keep both `.env` files ignored and never paste credentials into source control or
documentation. Do not put backend secrets in `frontend/.env` or any `VITE_` variable.
Ordinary development uses mocked inference with `ROBOFLOW_INFERENCE_ENABLED=false`.
Only after privacy review and active disclosure approval, an operator may put
`ROBOFLOW_API_KEY` in root `.env` and explicitly set
`ROBOFLOW_INFERENCE_ENABLED=true`; keep the configured project, version, and
`INFERENCE_TIMEOUT_SECONDS` bounded. Restart the backend after changing settings.
No live Roboflow request is used by the automated test suite.

Run the API and frontend in separate terminals from the repository root:

```powershell
python -m uvicorn app.main:app --app-dir backend --reload
npm --prefix frontend run dev
```

The API health check is at `http://127.0.0.1:8000/api/v1/health`. Open the Vite URL
shown in the frontend terminal to sign up or sign in through local Supabase Auth. The
assessment configuration endpoint reports the active disclosure version and inference
mode. In the default local mode, both images are processed by a deterministic mock and
are not transmitted to Roboflow or another external inference provider.

## Validation scenarios

The following assessment scenarios become runnable when their user-story tasks are
implemented. They are retained as acceptance guidance, not claims about current
behavior.

### 1. Submit an evidence-limited assessment

- Sign in, read the external-processing disclosure, acknowledge its current version,
  and capture or upload one front image and one side image.
- The mock detector provides deterministic development-only detections; these are not
  model evidence or proof of helmet compliance.
- Expected: one completed assessment with exactly one overall state of Unable to
  Verify, both disclosure fields persisted, and an acknowledgment timestamp generated
  by the backend/database in UTC. The helmet reason does not equate an object
  detection with wearing. The chin-strap check is Unable to Verify. No Correct result
  is possible.

### 2. Verify disclosure enforcement

- Submit without the acknowledgment, with it set false, with no disclosure version,
  and with an outdated version.
- Expected: each request is rejected before hosted inference and no acknowledgment
  timestamp is accepted from a client field. A valid acknowledgment stores the
  configured version and server-generated UTC time before any provider call.

### 3. Verify model limitations and weak evidence

- Submit mock fixtures for Helmet object detection, No Helmet object detection,
  empty detections, low confidence, occlusion, and unusable perspectives.
- Expected: the interface states that the selected model detects Helmet/No Helmet
  objects but cannot establish wearing or fit; chin-strap fastening always returns
  Unable to Verify; overall Correct is unreachable. Unvalidated or inconclusive
  model output returns Unable to Verify with an understandable reason. No detection
  is not treated as proof of absence.

### 4. Verify owner-scoped RLS and protected writes

- Create assessments for two test accounts. Attempt cross-account assessment,
  image metadata, check, and Storage access.
- Expected: each account can read only its own assessment and child records;
  cross-account and anonymous Storage requests fail. Direct authenticated attempts to
  change assessment owner, state, prediction, reason, confidence, or consent fields
  fail because no user write policy is present.
- Upload is allowed only for a matching owner path on a processing assessment.
  Browser object read/update/delete is denied. Owner deletion through the backend
  removes stored objects before reporting metadata deletion as complete.

### 5. Verify quotas and idempotency

- Set a small per-user rolling limit and daily quota in backend test configuration.
- Exhaust each limit, then submit another new assessment. Expected: clear quota
  response before storage upload or inference.
- Submit one valid request twice with the same user and idempotency key, including
  concurrent retries and retries after a simulated provider failure.
- Expected: only the first admission can start inference; replay returns the prior
  status/result, does not consume quota again, and makes no additional provider
  image call. A new user-initiated assessment uses a fresh key.
- Verify usage estimates count attempted image calls: two for a complete two-view
  inference, fewer when a call was never dispatched. Do not assert a monetary price.

### 6. Verify provider errors and usage bounds

- Run backend unit and contract tests with mocked Roboflow responses for expected
  classes, empty detections, malformed payloads, rate limit, 5xx, timeout, and
  unavailable response.
- Expected: calls never exceed two images per admitted assessment or the configured
  timeout; provider throttling is distinguishable from the user's quota response;
  failures never create a fabricated completed result or automatic duplicate call.

### 7. Verify image validation and history

- Submit fixture cases with a missing perspective, corrupt image, unsupported type,
  over-limit file, obscured detail, and low-confidence detection.
- Expected: invalid files receive actionable validation errors; accepted but
  inconclusive evidence returns Unable to Verify. History is owner-scoped, and
  expired-image cleanup leaves only permitted metadata with no accessible object.

## Planned validation commands

These project-local commands run against the mock detector by default:

```text
python -m pytest backend/tests
npm --prefix frontend test
npm --prefix frontend run build
```

Run database migration and RLS integration checks with `supabase db reset` against
the local, non-production stack. Ordinary development must use the mocked detector.
Live Roboflow inference must remain disabled until provider privacy review and
disclosure approval are complete. Hosted mode requires server-side configuration of
the provider key; do not use real credentials for ordinary development, and never put
credentials in the frontend bundle or `.env.example`. Do not use production or
personal rider imagery for validation.
