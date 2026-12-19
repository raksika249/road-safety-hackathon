<!--
Sync Impact Report
Version change: Unversioned template → 1.0.0
Modified principles: Template placeholders → Principles I–X (initial definitions)
Added sections: Security and Architecture; Engineering Workflow and Acceptance Criteria
Removed sections: None
Follow-up TODOs: None
-->

# HelmetCheck Constitution

## Core Principles

### I. Safety-First Design
The application MUST prioritize rider safety and give clear, actionable corrective
guidance when non-compliance is observed. An assessment describes visible helmet
compliance only; it MUST NOT be presented as a guarantee of overall safety or protection.

### II. Evidence-Based Assessment
Every compliance conclusion MUST be supported by sufficient, relevant visual evidence.
The system MUST NOT infer that a helmet or chin strap is correctly worn from an
unobserved, obscured, or uncertain condition. Insufficient evidence MUST result in
Unable to Verify, never a successful compliance result.

### III. Three-State Classification
Every completed assessment MUST return exactly one state: Correct, Incorrect, or Unable
to Verify. Correct requires affirmative evidence for all required checks; Incorrect
requires visible evidence of a specific non-compliance; and Unable to Verify applies
when evidence is missing, ambiguous, obscured, or below validated confidence criteria.
The API, persistence model, and user interface MUST preserve these meanings consistently.

### IV. Modular Computer Vision
Image processing, object detection, and compliance decision logic MUST be implemented
as separable components with explicit inputs and outputs. A model detection MUST NOT
be treated as proof of chin-strap fastening unless that capability has been validated
against representative evidence and documented acceptance criteria.

### V. Multiple Image Perspectives
The MVP MUST support front and side image perspectives for chin-strap assessment.
The assessment MUST identify which required evidence is missing when an expected view
is absent or unusable. A single view MUST NOT be treated as sufficient for a check
that requires a different or additional perspective.

### VI. Privacy and Restricted Access
Images and assessment records MUST use restricted, least-privilege access. Supabase
Storage buckets containing rider images MUST be private, and access MUST be mediated
by authorized application flows. Image retention and deletion controls MUST be defined
and enforced; images MUST NOT be exposed through public URLs or retained indefinitely
by default. Secrets and service-role credentials MUST remain server-side.

### VII. Cloud-First Data Platform
Supabase PostgreSQL MUST be the system of record for application data, and Supabase
Storage MUST hold assessment images. Access to records MUST be scoped to authorized
users and enforced server-side, including appropriate database row-level security.
The MVP MUST NOT add alternate persistence or cloud platforms without an approved
constitutional amendment.

### VIII. Separated Application Architecture
The application MUST keep the React frontend, FastAPI backend, and computer-vision
inference components modular, with documented and validated contracts between them.
The frontend MUST call the backend for privileged operations; model inference and
database or storage service credentials MUST NOT be exposed to the client.

### IX. Explainable Assessments
Every assessment MUST include a concise reason and confidence information tied to
the evidence and checks performed. Confidence MUST be represented as model/system
confidence, not as a probability that a rider is safe. Confidence thresholds used
for classification MUST be validated and documented; low-confidence or obscured
detections MUST NOT produce Correct.

### X. MVP, Maintainability, and Validation
Development MUST deliver a functional MVP before optional enhancements. Changes MUST
use modular, readable code, validated API inputs and outputs, explicit error handling,
and automated tests. The project MUST avoid unnecessary features and infrastructure,
must not introduce hardware dependencies, and MUST NOT assume unvalidated pretrained
models reliably detect chin-strap fastening.

## Security and Architecture

- The FastAPI backend MUST authenticate and authorize protected operations, validate
  request data, and return errors without leaking credentials, private image URLs,
  stack traces, or unnecessary personal data.
- Supabase policies MUST restrict access to each user's authorized records and images.
  Any temporary image access mechanism MUST expire and be issued only after
  authorization.
- Image upload and processing flows MUST enforce documented file type and size limits,
  reject invalid inputs safely, and avoid logging image contents or sensitive tokens.
- Frontend, backend, and inference boundaries MUST use explicit schemas. Changes to
  stored assessment states or API contracts MUST keep all dependent components
  consistent.
- The architecture MUST remain cloud-first and software-only for the MVP. Additional
  services, queues, devices, or infrastructure require a demonstrated MVP need and
  approval through the amendment process.

## Engineering Workflow and Acceptance Criteria

- Each feature MUST state its observable behavior and evidence requirements before
  implementation. Pull requests MUST describe relevant principle compliance and
  include focused tests for introduced or changed behavior.
- Automated tests MUST cover API validation and error behavior, all three assessment
  states, and the rule that missing, obscured, or low-confidence evidence cannot yield
  Correct. Integration tests MUST cover the frontend/backend contract and relevant
  Supabase access policies or their approved test equivalents.
- Computer-vision changes MUST be evaluated against labeled, representative validation
  data for the intended views and conditions. Reports MUST distinguish unsupported
  cases and limitations; model confidence thresholds MUST NOT be selected solely to
  maximize successful classifications.
- An MVP release is acceptable only when an authorized user can submit front and side
  images, receive exactly one defined state with a reason and confidence information,
  and access the resulting assessment under enforced privacy controls. Inadequate
  evidence MUST be demonstrated to return Unable to Verify.
- Before release, tests MUST pass, API contracts MUST be validated, errors MUST be
  handled explicitly, and image access and retention controls MUST be verified. No
  release may claim chin-strap detection reliability without documented validation.

## Governance

This constitution governs product and engineering decisions for HelmetCheck. When a
feature plan or implementation conflicts with it, the constitution takes precedence.
Amendments require a documented rationale, review and approval by the project
maintainer(s), an impact assessment for affected code and project artifacts, and
updates to dependent guidance where needed.

Constitution versions use semantic versioning: MAJOR for incompatible principle
removals or redefinitions, MINOR for new principles or materially expanded
requirements, and PATCH for clarifications and non-semantic refinements. Every
amendment MUST update the version and amendment date. Feature specifications,
implementation plans, and code reviews MUST assess compliance with applicable
principles; exceptions require an explicit, approved amendment rather than an
undocumented deviation.

**Version**: 1.0.0 | **Ratified**: 2026-12-17 | **Last Amended**: 2026-12-17
