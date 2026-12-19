import type { Assessment, ApiError, Perspective } from "../types/assessment";

export interface SubmitAssessmentInput {
  accessToken: string;
  frontImage: File;
  sideImage: File;
  externalInferenceAcknowledged: true;
  disclosureVersion: string;
  idempotencyKey: string;
}

export interface AssessmentConfiguration {
  inference_mode: "mock" | "hosted";
  disclosure_version: string;
}

export class AssessmentSubmissionError extends Error {
  readonly code: string;
  readonly requestId: string | null;
  readonly status: number;

  constructor(message: string, status: number, code: string, requestId: string | null) {
    super(message);
    this.name = "AssessmentSubmissionError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

function apiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim();
  const baseUrl = configured || "http://localhost:8000/api/v1";
  return baseUrl.replace(/\/$/, "");
}

function getErrorMessage(body: unknown, fallback: string): ApiError | null {
  if (
    typeof body !== "object"
    || body === null
    || !("code" in body)
    || !("message" in body)
    || typeof body.code !== "string"
    || typeof body.message !== "string"
  ) {
    return null;
  }
  return {
    code: body.code,
    message: body.message || fallback,
    request_id: "request_id" in body && typeof body.request_id === "string" ? body.request_id : "",
  };
}

export async function submitAssessment(input: SubmitAssessmentInput): Promise<Assessment> {
  const body = new FormData();
  body.set("front_image", input.frontImage);
  body.set("side_image", input.sideImage);
  body.set("external_inference_acknowledged", "true");
  body.set("external_inference_disclosure_version", input.disclosureVersion);

  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl()}/assessments`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${input.accessToken}`,
        "Idempotency-Key": input.idempotencyKey,
      },
      body,
    });
  } catch {
    throw new AssessmentSubmissionError(
      "The assessment service could not be reached. Check your connection and try again.",
      0,
      "network_error",
      null,
    );
  }

  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new AssessmentSubmissionError(
      "The assessment service returned an unreadable response. Please try again.",
      response.status,
      "invalid_response",
      response.headers.get("X-Request-ID"),
    );
  }

  if (!response.ok) {
    const error = getErrorMessage(payload, "The assessment could not be completed.");
    throw new AssessmentSubmissionError(
      error?.message ?? "The assessment could not be completed.",
      response.status,
      error?.code ?? "request_error",
      error?.request_id || response.headers.get("X-Request-ID"),
    );
  }

  if (!isAssessment(payload)) {
    throw new AssessmentSubmissionError(
      "The assessment service returned an invalid result. Please try again.",
      response.status,
      "invalid_response",
      response.headers.get("X-Request-ID"),
    );
  }
  return payload;
}

export async function getAssessmentConfiguration(): Promise<AssessmentConfiguration> {
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl()}/configuration`, { method: "GET" });
  } catch {
    throw new AssessmentSubmissionError(
      "The assessment service could not be reached. Check your connection and try again.",
      0,
      "network_error",
      null,
    );
  }

  if (!response.ok) {
    throw new AssessmentSubmissionError(
      "The current assessment disclosure could not be loaded.",
      response.status,
      "configuration_unavailable",
      response.headers.get("X-Request-ID"),
    );
  }

  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new AssessmentSubmissionError(
      "The assessment service returned an invalid configuration.",
      response.status,
      "invalid_configuration",
      response.headers.get("X-Request-ID"),
    );
  }

  if (
    typeof payload !== "object"
    || payload === null
    || !("inference_mode" in payload)
    || !("disclosure_version" in payload)
    || (payload.inference_mode !== "mock" && payload.inference_mode !== "hosted")
    || typeof payload.disclosure_version !== "string"
    || payload.disclosure_version.length === 0
  ) {
    throw new AssessmentSubmissionError(
      "The assessment service returned an invalid configuration.",
      response.status,
      "invalid_configuration",
      response.headers.get("X-Request-ID"),
    );
  }
  return payload as AssessmentConfiguration;
}

function isAssessment(value: unknown): value is Assessment {
  if (typeof value !== "object" || value === null || !("checks" in value)) return false;
  return Array.isArray(value.checks)
    && value.checks.length === 1
    && typeof value.checks[0] === "object"
    && value.checks[0] !== null
    && "check_type" in value.checks[0]
    && value.checks[0].check_type === "helmet"
    && "id" in value
    && typeof value.id === "string"
    && "inference_mode" in value
    && (value.inference_mode === "mock" || value.inference_mode === "hosted")
    && "overall_state" in value
    && (value.overall_state === "Correct"
      || value.overall_state === "Incorrect"
      || value.overall_state === "Unable to Verify")
    && "detection_result" in value
    && isDetectionResult(value.detection_result)
    && "detected_class" in value
    && (typeof value.detected_class === "string" || value.detected_class === null)
    && "confidence_score" in value
    && (typeof value.confidence_score === "number" || value.confidence_score === null)
    && "view_results" in value
    && Array.isArray(value.view_results)
    && value.view_results.every(isImageDetectionResult);
}

function isDetectionResult(value: unknown): boolean {
  return value === "Helmet Detected"
    || value === "No Helmet Detected"
    || value === "Unable to Verify";
}

function isImageDetectionResult(value: unknown): boolean {
  return typeof value === "object"
    && value !== null
    && "perspective" in value
    && (value.perspective === "front" || value.perspective === "side")
    && "detection_result" in value
    && isDetectionResult(value.detection_result)
    && "predictions" in value
    && Array.isArray(value.predictions);
}

export const REQUIRED_PERSPECTIVES: Perspective[] = ["front", "side"];
