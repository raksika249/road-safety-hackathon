export function assessmentLimitations(mode: "mock" | "hosted" | null): string[] {
  const inferenceLimitation = mode === "mock"
    ? "Mock mode generates simulated Helmet and No Helmet labels; no AI model is run."
    : mode === "hosted"
      ? "The hosted Roboflow model detects Helmet and No Helmet objects only."
      : "The inference mode is not available yet; no assessment can be submitted.";

  return [
    inferenceLimitation,
    "A detected helmet object does not prove that a helmet is worn or correctly fitted.",
    "The final result uses the front view; side-view detections are supplementary.",
    "Compliance and rider safety are not verified by object detection.",
    "Object detection does not guarantee rider safety or crash protection.",
  ];
}

export function inferenceDisclosureText(mode: "mock" | "hosted" | null): string {
  if (mode === "mock") {
    return (
      "This development environment uses mocked inference. Your images are not "
      + "transmitted to Roboflow or another external inference provider. A hosted "
      + "deployment may send both front and side images to Roboflow; those images can "
      + "include your face."
    );
  }
  if (mode === "hosted") {
    return (
      "Both your front and side images will be sent to Roboflow for hosted image "
      + "processing. Images may include your face. Do not submit images unless you "
      + "agree to this external processing."
    );
  }
  return "Checking the active assessment configuration. Submission is unavailable until the disclosure is loaded.";
}

export function inferenceAcknowledgmentLabel(mode: "mock" | "hosted" | null): string {
  return mode === "hosted"
    ? "I agree to the external image processing described above."
    : "I acknowledge the assessment processing disclosure above.";
}
