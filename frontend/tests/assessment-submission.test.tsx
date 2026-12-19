import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AssessmentResult } from "../src/components/assessment/AssessmentResult";
import { AssessmentPage } from "../src/pages/AssessmentPage";
import {
  getAssessmentConfiguration,
  submitAssessment,
} from "../src/services/assessmentSubmissionApi";
import type { Assessment } from "../src/types/assessment";

vi.mock("../src/services/assessmentSubmissionApi", () => ({
  getAssessmentConfiguration: vi.fn(),
  submitAssessment: vi.fn(),
}));

afterEach(() => cleanup());

function createImageFile(name: string, type = "image/jpeg") {
  return new File(["test image bytes"], name, { type });
}

function resultForMode(inference_mode: "mock" | "hosted"): Assessment {
  const isHosted = inference_mode === "hosted";
  return {
    id: "assessment-id",
    created_at: "2026-12-19T00:00:00Z",
    completed_at: "2026-12-19T00:00:01Z",
    status: "completed",
    inference_mode,
    overall_state: "Unable to Verify",
    reason: isHosted
      ? "This result reports helmet-object classes only."
      : "This is simulated mock output; no AI model was run.",
    detection_result: isHosted ? "Helmet Detected" : "Unable to Verify",
    detected_class: isHosted ? "helmet" : null,
    confidence_score: isHosted ? 0.837555 : null,
    view_results: [
      {
        perspective: "front",
        detection_result: isHosted ? "Helmet Detected" : "Unable to Verify",
        detected_class: isHosted ? "helmet" : null,
        confidence_score: isHosted ? 0.837555 : null,
        predictions: [
          {
            class_name: "helmet",
            confidence_score: 0.837555,
            x: 729,
            y: 350,
            width: 808,
            height: 688,
          },
        ],
      },
      {
        perspective: "side",
        detection_result: isHosted ? "No Helmet Detected" : "Unable to Verify",
        detected_class: isHosted ? "No Helmet" : null,
        confidence_score: isHosted ? 0.81 : null,
        predictions: [
          {
            class_name: "No Helmet",
            confidence_score: 0.81,
            x: 10,
            y: 20,
            width: 30,
            height: 40,
          },
        ],
      },
    ],
    external_inference_acknowledged_at: "2026-12-19T00:00:00Z",
    external_inference_disclosure_version: "helmetcheck-v1",
    checks: [
      {
        check_type: "helmet",
        state: "Unable to Verify",
        reason_code: isHosted ? "helmet_detected" : "mock_detection_unavailable",
        reason: isHosted
          ? "Object detection does not verify that a helmet is worn."
          : "No AI model was run.",
        confidence_score: isHosted ? 0.837555 : null,
        confidence_status: "not_validated",
      },
    ],
  };
}

describe("assessment submission UI", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getAssessmentConfiguration).mockResolvedValue({
      inference_mode: "mock",
      disclosure_version: "helmetcheck-v1",
    });
  });

  it("shows external processing disclosure and limitations before submission", async () => {
    render(<AssessmentPage accessToken="test-access-token" />);

    expect(await screen.findByText(/mocked inference/i)).toBeInTheDocument();
    expect(screen.getByText(/not transmitted to Roboflow/i)).toBeInTheDocument();
    expect(screen.getByText(/mock mode generates simulated Helmet and No Helmet labels/i))
      .toBeInTheDocument();
    expect(screen.getByText(/does not prove.*worn/i)).toBeInTheDocument();
    expect(screen.getByText(/side-view detections are supplementary/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /submit for assessment/i })).toBeDisabled();
  });

  it("discloses hosted image transfer when hosted inference is active", async () => {
    vi.mocked(getAssessmentConfiguration).mockResolvedValueOnce({
      inference_mode: "hosted",
      disclosure_version: "helmetcheck-v1",
    });
    render(<AssessmentPage accessToken="test-access-token" />);

    expect(await screen.findByText(/both your front and side images will be sent to Roboflow/i))
      .toBeInTheDocument();
    expect(
      screen.getByRole("checkbox", { name: /i agree to the external image processing/i }),
    ).toBeEnabled();
  });

  it("requires both image perspectives and explicit disclosure acknowledgment", async () => {
    const user = userEvent.setup();
    render(<AssessmentPage accessToken="test-access-token" />);

    const frontInput = screen.getByLabelText(/front view image/i);
    const sideInput = screen.getByLabelText(/side view image/i);
    await user.upload(frontInput, createImageFile("front.jpg"));
    await user.upload(sideInput, createImageFile("side.jpg"));

    const submit = screen.getByRole("button", { name: /submit for assessment/i });
    expect(submit).toBeDisabled();

    await user.click(
      screen.getByRole("checkbox", { name: /i acknowledge the assessment processing disclosure/i }),
    );
    expect(submit).toBeEnabled();
  });

  it("explains an unsupported upload and allows a corrective replacement", async () => {
    const user = userEvent.setup();
    render(<AssessmentPage accessToken="test-access-token" />);

    fireEvent.change(screen.getByLabelText(/front view image/i), {
      target: { files: [createImageFile("front.gif", "image/gif")] },
    });

    expect(screen.getByText(/JPEG or PNG/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/front view image/i), {
      target: { files: [createImageFile("front.png", "image/png")] },
    });
    expect(screen.queryByText(/JPEG or PNG/i)).not.toBeInTheDocument();
  });

  it("submits only after acknowledgment and displays evidence-limited result", async () => {
    const user = userEvent.setup();
    vi.mocked(submitAssessment).mockResolvedValue(resultForMode("mock"));
    render(<AssessmentPage accessToken="test-access-token" />);

    await user.upload(
      screen.getByLabelText(/front view image/i),
      createImageFile("front.jpg"),
    );
    await user.upload(
      screen.getByLabelText(/side view image/i),
      createImageFile("side.jpg"),
    );
    await user.click(
      screen.getByRole("checkbox", { name: /i acknowledge the assessment processing disclosure/i }),
    );
    await user.click(screen.getByRole("button", { name: /submit for assessment/i }));

    await waitFor(() => {
      expect(submitAssessment).toHaveBeenCalledWith(
        expect.objectContaining({
          accessToken: "test-access-token",
          externalInferenceAcknowledged: true,
          disclosureVersion: "helmetcheck-v1",
          idempotencyKey: expect.any(String),
        }),
      );
    });
    expect(
      await screen.findByText("Unable to Verify", { selector: "p.overall-state" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/compliance verification:/i)).toHaveTextContent("Unable to Verify");
    expect(screen.queryByText(/^Correct$/)).not.toBeInTheDocument();
    expect(screen.getByText(/simulated result.*no ai model was run/i)).toBeInTheDocument();
    expect(screen.queryByText(/chin[- ]strap/i)).not.toBeInTheDocument();
  });

  it("distinguishes simulated results from hosted Roboflow inference", () => {
    const { rerender } = render(
      <AssessmentResult assessment={resultForMode("mock")} />,
    );

    expect(screen.getByText(/simulated result.*no ai model was run/i)).toBeInTheDocument();
    expect(screen.queryByText(/roboflow hosted ai inference was used/i)).not.toBeInTheDocument();

    rerender(<AssessmentResult assessment={resultForMode("hosted")} />);

    expect(screen.getByText(/roboflow hosted ai inference was used/i)).toBeInTheDocument();
    expect(screen.queryByText(/simulated result/i)).not.toBeInTheDocument();
  });

  it("shows front-primary detection, raw class, confidence, and supplementary side output", () => {
    render(<AssessmentResult assessment={resultForMode("hosted")} />);

    expect(screen.getByText("Helmet Detected", { selector: "p.overall-state" }))
      .toBeInTheDocument();
    expect(screen.getAllByText("helmet", { selector: "strong" }).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/0.838 \(model confidence/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Object-detection result: No Helmet Detected/i))
      .toBeInTheDocument();
    expect(screen.getByText(/Bounding box: x=729, y=350, width=808, height=688/))
      .toBeInTheDocument();
    expect(screen.queryByText(/chin[- ]strap/i)).not.toBeInTheDocument();
  });

  it("shows an explicit No Helmet class result when per-view details are not retained", () => {
    const assessment = resultForMode("hosted");
    assessment.detection_result = "No Helmet Detected";
    assessment.detected_class = "no helmet";
    assessment.confidence_score = 0.81;
    assessment.view_results = [];

    render(<AssessmentResult assessment={assessment} />);

    expect(screen.getByText("No Helmet Detected", { selector: "p.overall-state" }))
      .toBeInTheDocument();
    expect(screen.getByText("no helmet", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByText(/Per-image prediction details are not retained/i))
      .toBeInTheDocument();
  });

  it("keeps image upload available when camera access is denied", async () => {
    const user = userEvent.setup();
    const getUserMedia = vi.fn().mockRejectedValue(new Error("Permission denied"));
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia },
    });

    render(<AssessmentPage accessToken="test-access-token" />);
    await user.click(screen.getAllByRole("button", { name: /use camera/i })[0]);

    expect(await screen.findByText(/camera access.*denied|unable to access the camera/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/front view image/i)).toBeInTheDocument();
  });
});
