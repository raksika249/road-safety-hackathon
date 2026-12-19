# Feature Specification: Helmet Compliance Assessment

**Feature Branch**: `001-helmet-compliance-assessment`

**Created**: 2026-12-17

**Status**: Draft

**Input**: User description: "Build a demonstrable HelmetCheck MVP for authenticated Indian two-wheeler riders to submit front and side images, receive an evidence-based helmet and chin-strap assessment, and review prior scans."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Submit a Helmet Assessment (Priority: P1)

An authenticated rider starts an assessment, reads the external-processing disclosure,
and captures or uploads a front view and a side view. HelmetCheck sends the two images
to the configured hosted detector only after the rider acknowledges the current
disclosure. The rider receives evidence-limited results, reasons, confidence
information, and clear corrective or recapture guidance.

**Why this priority**: This is HelmetCheck's core safety value and must work before
history or optional enhancements can make the MVP useful.

**Independent Test**: Submit representative front and side image pairs, plus missing
and outdated disclosure acknowledgments. Verify consent is validated before inference,
the model limitations are communicated, the current MVP never returns Correct, and
the result includes per-check reasons, confidence information, and appropriate
guidance.

**Acceptance Scenarios**:

1. **Given** an authenticated rider and usable front and side images, **When** they
   acknowledge the current external-processing disclosure and submit, **Then** the
   system records the acknowledgment time on the server before inference and returns
   evidence-limited check results with reasons and confidence information.
2. **Given** an image containing a detected Helmet object, **When** the MVP displays
   the assessment, **Then** it explains that object detection does not prove the
   helmet is worn or correctly fitted.
3. **Given** any assessment in the current MVP, **When** the result is displayed,
   **Then** chin-strap state is Unable to Verify and overall Correct is not offered.
4. **Given** a missing acknowledgment or disclosure version that is not currently
   active, **When** the rider submits, **Then** the request is rejected before either
   image is sent to hosted inference.
5. **Given** a camera permission denial or unavailable camera, **When** the rider
   chooses to provide images, **Then** the rider can upload the required views instead.
6. **Given** an invalid file or an image that does not provide a usable required view,
   **When** the rider selects or submits it, **Then** the application explains the
   issue and how to provide a usable replacement without recording a successful
   assessment.
7. **Given** a duplicate submission with the same idempotency key, **When** the
   request is retried, **Then** the prior result or status is returned without a
   duplicate inference call.

---

### User Story 2 - Review Scan History (Priority: P2)

An authenticated rider views prior assessments and can identify the result, the date,
and the checks and guidance for each scan. A rider can access only their own records.

**Why this priority**: History makes the service useful across repeated scans, while
the initial MVP's primary value is the current evidence-based assessment.

**Independent Test**: Complete assessments for two separate accounts. Confirm each
account sees its own assessment metadata and cannot list or open the other account's
records or images.

**Acceptance Scenarios**:

1. **Given** an authenticated rider with previous assessments, **When** they open scan
   history, **Then** their assessments are listed with date and overall state.
2. **Given** an authenticated rider with no previous assessments, **When** they open
   scan history, **Then** they see a clear empty state and a way to start an assessment.
3. **Given** an authenticated rider, **When** they request another user's assessment
   or image, **Then** access is denied and no other user's data is disclosed.
4. **Given** an assessment whose images have expired or been deleted, **When** the
   rider opens its history entry, **Then** available assessment metadata remains
   viewable and the application does not imply the images are still available.

---

### User Story 3 - Manage Assessment Images (Priority: P3)

An authenticated rider is informed how their images are used and retained. The rider
can delete an assessment and its associated images; images are also removed when the
defined retention period expires.

**Why this priority**: Clear control of sensitive imagery is necessary for privacy,
though the assessment flow is the first demonstrable product outcome.

**Independent Test**: Create an assessment, delete it as its owner, and verify its
images are no longer accessible. Verify the retention policy also removes images
after its configured period while preserving permitted history metadata.

**Acceptance Scenarios**:

1. **Given** a rider viewing their assessment, **When** they request deletion and
   confirm, **Then** the assessment's images are deleted and the application confirms
   the outcome.
2. **Given** images that have reached the retention limit, **When** the retention
   process runs, **Then** those images become inaccessible and are deleted, while
   only permitted assessment metadata remains.
3. **Given** an unauthorized user, **When** they attempt to delete another rider's
   assessment, **Then** the request is denied and the assessment is unchanged.

### Edge Cases

- The front or side image is missing, duplicated, mislabeled, corrupted, or cannot be
  decoded.
- Images pass file checks but are too dark, blurred, distant, low-resolution, or
  incorrectly framed to show the required evidence.
- The helmet is visible but the rider's wearing position cannot be determined.
- The chin strap is present but its fastening point is outside the frame, obscured, or
  visually ambiguous.
- One check shows visible non-compliance while the other cannot be verified.
- A detection has low confidence, conflicting evidence, or falls outside validated
  model conditions.
- Camera access is refused, unavailable, interrupted, or revoked during capture.
- Submission or assessment processing fails, times out, or is repeated.
- The external inference acknowledgment is missing, false, or uses an outdated
  disclosure version.
- A per-user request limit or UTC daily assessment quota is exhausted.
- The hosted provider returns a rate limit, timeout, or unavailable response.
- A retry reuses an idempotency key while another request is still processing.
- The user signs out, loses authorization, or attempts to access another user's scan.
- Image deletion or retention cleanup fails; the application must not report deletion
  as successful until the outcome is confirmed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST allow a person to create an account, sign in, and sign
  out before accessing assessment and history data.
- **FR-002**: The system MUST guide the user to provide two distinct perspectives: a
  front view showing the helmet and rider's face, and a side view showing the helmet
  and chin-strap area.
- **FR-003**: The system MUST support camera capture when the user's device and browser
  permit it, and MUST provide image upload as an alternative.
- **FR-004**: The system MUST explain how to frame each view, including lighting,
  distance, focus, visibility of the helmet, and visibility of the chin-strap area.
- **FR-005**: The system MUST validate image type, file size, decodability, and
  suitability of each view before assessment. It MUST give a specific corrective
  message when an image is rejected.
- **FR-006**: The system MUST assess helmet evidence as Incorrect, Correct, or Unable
  to Verify only when the relevant capability and class semantics are validated.
  Helmet and No Helmet object detections alone MUST NOT prove that a helmet is worn,
  correctly fitted, or absent; unvalidated or ambiguous evidence MUST return Unable
  to Verify.
- **FR-007**: The system MUST assess the chin strap as appearing fastened, appearing
  unfastened, or unable to verify, using visible side-view evidence. An invisible or
  obscured strap MUST NOT be classified as fastened. In the current MVP the
  chin-strap check MUST always return Unable to Verify.
- **FR-008**: Each individual helmet and chin-strap check MUST provide its state, a
  concise reason tied to observed or missing evidence, and confidence information.
- **FR-009**: Each completed assessment MUST return exactly one overall state:
  Correct, Incorrect, or Unable to Verify. Correct requires affirmative, sufficiently
  confident evidence for both checks. Any visible non-compliance makes the overall
  state Incorrect, even if the other check cannot be verified. Otherwise, any
  unverified check makes the overall state Unable to Verify.
- **FR-010**: Low-confidence, obscured, ambiguous, conflicting, or out-of-validated-
  scope evidence MUST NOT produce Correct. If an appropriate validated assessment
  capability is unavailable, the affected check MUST be Unable to Verify.
- **FR-011**: The result MUST provide actionable corrective safety guidance for
  visible non-compliance and explain what image or evidence is needed when a check
  cannot be verified. It MUST NOT claim guaranteed crash protection or overall safety.
- **FR-012**: The system MUST communicate model/system confidence as evidence
  confidence, not as the probability that a rider is safe.
- **FR-013**: Chin-strap assessment MUST NOT be enabled to return fastened or
  unfastened classifications until validated against representative, labeled,
  held-out data that includes relevant views, lighting, occlusion, helmet types, and
  real-world image variation. Validation MUST report per-class performance,
  false-Correct outcomes, unsupported conditions, and the approved confidence
  thresholds. Until the documented acceptance thresholds are met, chin-strap results
  MUST be Unable to Verify.
- **FR-014**: The system MUST persist assessment metadata, individual check results,
  reasons, confidence information, timestamps, and image references, associated with
  the authenticated owner.
- **FR-015**: Authenticated users MUST be able to list and view only their own
  assessment history and MUST NOT access another user's records or images.
- **FR-016**: Uploaded images MUST be stored privately and accessed only through
  authorized application flows. Client-visible application code MUST NOT contain
  privileged storage or database credentials.
- **FR-017**: The system MUST disclose image retention behavior, allow an owner to
  delete an assessment and its images, and remove images automatically at the end of
  the retention period. Deletion failures MUST be surfaced and MUST NOT be reported
  as successful.
- **FR-018**: The system MUST retain no images longer than 30 days after assessment
  completion unless a shorter period is configured. User-requested deletion MUST
  remove images without waiting for the retention period. Assessment metadata may
  remain after image deletion only as described to the user and permitted by the
  product's data policy.
- **FR-019**: The system MUST report processing and service errors in clear,
  non-sensitive language, allow safe retry where appropriate, and MUST NOT create a
  success-shaped result when assessment processing fails.
- **FR-020**: The MVP MUST exclude live CCTV integration, traffic-police enforcement,
  hardware-based helmet sensors, face recognition, identity verification, social
  networking, leaderboards, and claims of guaranteed crash protection.
- **FR-021**: Before submission, the frontend MUST display the external image-processing
  disclosure and require an explicit acknowledgment. The request MUST include the
  acknowledgment and disclosure version; the backend MUST compare that version with
  the active server-configured version. The backend MUST generate and persist the
  acknowledgment timestamp in UTC and MUST NOT accept a client timestamp. Neither
  image may be transmitted to Roboflow unless acknowledgment is true and the version
  matches the active version.
- **FR-022**: The MVP interface MUST state that the selected pretrained model detects
  Helmet and No Helmet objects; object detection does not establish that a helmet is
  worn or correctly fitted; chin-strap fastening cannot currently be verified; the
  chin-strap check always returns Unable to Verify; and overall Correct is unreachable
  in the current MVP. The interface MUST give understandable reasons for unavailable
  checks and MUST NOT imply that an object detection guarantees rider safety.
- **FR-023**: The system MUST enforce configurable per-user request limits and a
  configurable daily assessment quota before hosted inference. Quota exhaustion MUST
  return a clear message and MUST NOT call the provider. A repeated idempotency key
  MUST NOT create another assessment or inference call.

### Key Entities

- **User Account**: An authenticated person who submits assessments and owns their
  assessment records and images.
- **Assessment**: A dated assessment owned by one user, with exactly one overall
  state, result explanation, confidence information, processing outcome, and
  server-recorded external inference disclosure acknowledgment and version.
- **Perspective Image**: A submitted front or side image linked to one assessment,
  with its view role, validation outcome, storage reference, and retention/deletion
  state.
- **Assessment Check**: An individual helmet or chin-strap result with a state,
  evidence-based reason, and confidence information.
- **Usage Event**: A minimal, time-bounded record of one admitted assessment attempt,
  its authenticated owner, idempotency key, and number of image inference attempts,
  used for quotas and usage estimation rather than a user-facing feature.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: At least 90% of first-time test users can submit both required views and
  reach an assessment result without assistance.
- **SC-002**: In all acceptance tests with missing, obscured, ambiguous, low-confidence,
  or unvalidated evidence for either required check, zero assessments are classified
  Correct.
- **SC-003**: 100% of completed assessments display exactly one overall state, both
  individual check outcomes, a reason, and confidence information.
- **SC-004**: At least 95% of assessments using accepted image pairs display a result
  within 30 seconds of submission under the MVP's documented operating conditions.
- **SC-005**: 100% of cross-account access tests deny access to another user's
  assessment metadata and images.
- **SC-006**: 100% of image deletion and retention acceptance tests confirm images are
  inaccessible after successful deletion or expiry; no image remains beyond the
  30-day maximum retention period.
- **SC-007**: User testing confirms that guidance explains both how to correct visible
  non-compliance and how to recapture an image when evidence is insufficient.
- **SC-008**: All tests with missing or outdated external inference acknowledgment
  confirm that no image is transmitted to the hosted provider; all quota-exhaustion
  tests confirm that no inference call occurs.
- **SC-009**: Replaying an admitted submission with the same idempotency key results
  in no additional provider image call, including after a provider failure.
- **SC-010**: All frontend acceptance tests show the model limitations before
  submission and verify that users can identify why helmet wearing, helmet fit, and
  chin-strap fastening are not verified in the current MVP.

## Assumptions

- The initial experience is for individual authenticated riders using a web browser;
  supported devices provide a camera where available, with upload as fallback.
- JPEG and PNG images up to 10 MB per view are accepted. Images must be sufficiently
  clear and framed to show the requested evidence; user-facing capture guidance and
  validation messages communicate the specific failure.
- Images are retained for at most 30 days after assessment completion, unless a
  shorter retention period is configured. An owner can request deletion sooner.
  Assessment metadata may remain after image deletion only under a disclosed data
  policy.
- The project's mandated technology constraints are React with Vite, Python with
  FastAPI, OpenCV with a validated computer-vision model, Supabase PostgreSQL,
  Supabase Storage, and Supabase Auth. This specification defines product behavior;
  detailed component design and model selection belong in planning.
- A generic pretrained model is not presumed capable of classifying chin-strap
  fastening. Until a model and thresholds meet the documented validation criteria,
  the chin-strap check returns Unable to Verify.
- The hosted provider's current data-processing, region, retention, and training
  settings must pass privacy review before real-user inference is enabled. The
  disclosure has a server-configured active version; the backend records the accepted
  version and its own UTC acknowledgment time before any provider call.
- Per-user rate and daily quota values are set through backend environment settings
  for each deployment; no provider monetary pricing is assumed.
- Success criteria are MVP acceptance targets measured under documented test
  conditions, not claims of clinical, legal, or crash-protection performance.
