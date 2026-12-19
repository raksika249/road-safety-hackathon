export type AssessmentState = "Correct" | "Incorrect" | "Unable to Verify";
export type DetectionResult = "Helmet Detected" | "No Helmet Detected" | "Unable to Verify";
export type AssessmentStatus = "processing" | "completed" | "failed";
export type AssessmentCheckType = "helmet";
export type ConfidenceStatus = "available" | "low" | "unavailable" | "not_validated";
export type Perspective = "front" | "side";
export type ImageMediaType = "image/jpeg" | "image/png";

export interface DetectionPrediction {
  class_name: string;
  confidence_score: number | null;
  x: number | null;
  y: number | null;
  width: number | null;
  height: number | null;
}

export interface ImageDetectionResult {
  perspective: Perspective;
  detection_result: DetectionResult;
  detected_class: string | null;
  confidence_score: number | null;
  predictions: DetectionPrediction[];
}

export interface AssessmentCheck {
  check_type: AssessmentCheckType;
  state: AssessmentState;
  reason_code: string;
  reason: string;
  confidence_score: number | null;
  confidence_status: ConfidenceStatus;
}

export interface AssessmentImageMetadata {
  perspective: Perspective;
  media_type: ImageMediaType;
  byte_size: number;
  deleted: boolean;
}

export interface Assessment {
  id: string;
  created_at: string;
  completed_at: string | null;
  status: AssessmentStatus;
  inference_mode: "mock" | "hosted";
  overall_state: AssessmentState | null;
  reason: string | null;
  detection_result: DetectionResult;
  detected_class: string | null;
  confidence_score: number | null;
  view_results: ImageDetectionResult[];
  external_inference_acknowledged_at: string;
  external_inference_disclosure_version: string;
  checks: AssessmentCheck[];
  images?: AssessmentImageMetadata[];
}

export interface ApiError {
  code: string;
  message: string;
  request_id: string;
}
