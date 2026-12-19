import type { Assessment } from "../../types/assessment";

interface AssessmentResultProps {
  assessment: Assessment;
}

function confidenceText(score: number): string {
  return `${score.toFixed(3)} (model confidence, not a probability of rider safety)`;
}

function boundingBoxText(prediction: Assessment["view_results"][number]["predictions"][number]) {
  if (
    prediction.x === null
    || prediction.y === null
    || prediction.width === null
    || prediction.height === null
  ) {
    return null;
  }
  return `Bounding box: x=${prediction.x}, y=${prediction.y}, width=${prediction.width}, height=${prediction.height}`;
}

export function AssessmentResult({ assessment }: AssessmentResultProps) {
  return (
    <section className="assessment-result" aria-labelledby="result-heading" aria-live="polite">
      <h2 id="result-heading">Object-detection result</h2>
      <p className="inference-mode-notice" role="status">
        {assessment.inference_mode === "mock"
          ? "Simulated result: no AI model was run. Mock labels are not evidence about the rider."
          : "Roboflow hosted AI inference was used. This reports helmet-object classes only; it does not verify wearing, fit, or rider safety."}
      </p>
      <p className="overall-state">{assessment.detection_result}</p>
      {assessment.detected_class && (
        <p>Detected class: <strong>{assessment.detected_class}</strong></p>
      )}
      {assessment.confidence_score !== null && (
        <p>Confidence: {confidenceText(assessment.confidence_score)}</p>
      )}
      <p>{assessment.reason}</p>
      <p>
        Compliance verification: <strong>{assessment.overall_state}</strong>. Object
        detection alone cannot establish that a helmet is worn correctly, fits, or
        guarantees safety.
      </p>

      <h3>Front and side image results</h3>
      {assessment.view_results.length === 0 ? (
        <p>Per-image prediction details are not retained with this assessment.</p>
      ) : (
        <ul className="check-list">
          {assessment.view_results.map((view) => (
            <li key={view.perspective}>
              <h4>{view.perspective === "front" ? "Front view" : "Side view"}</h4>
              <p>
                {assessment.inference_mode === "mock"
                  ? "Simulated output; not an AI prediction."
                  : `Object-detection result: ${view.detection_result}`}
              </p>
              {view.detected_class && (
                <p>Detected class: <strong>{view.detected_class}</strong></p>
              )}
              {view.confidence_score !== null && (
                <p>Confidence: {confidenceText(view.confidence_score)}</p>
              )}
              {view.predictions.length === 0 ? (
                <p>No predictions were returned; this does not prove that a helmet is absent.</p>
              ) : (
                <ul>
                  {view.predictions.map((prediction, index) => (
                    <li key={`${view.perspective}-${index}`}>
                      <p>Class: {prediction.class_name}</p>
                      {prediction.confidence_score !== null && (
                        <p>Confidence: {confidenceText(prediction.confidence_score)}</p>
                      )}
                      {boundingBoxText(prediction) && <p>{boundingBoxText(prediction)}</p>}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}

      <h3>Safety guidance</h3>
      <p>
        Wear a properly fitted helmet according to the manufacturer&apos;s instructions.
        If the object-detection result is unclear, retake the front and side images
        with the helmet visible and in focus.
      </p>
    </section>
  );
}
