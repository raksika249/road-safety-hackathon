import {
  assessmentLimitations,
  inferenceAcknowledgmentLabel,
  inferenceDisclosureText,
} from "../../content/externalInferenceDisclosure";

interface ExternalInferenceDisclosureProps {
  version: string;
  inferenceMode: "mock" | "hosted" | null;
  acknowledged: boolean;
  onAcknowledgedChange: (acknowledged: boolean) => void;
}

export function ExternalInferenceDisclosure({
  version,
  inferenceMode,
  acknowledged,
  onAcknowledgedChange,
}: ExternalInferenceDisclosureProps) {
  return (
    <section className="disclosure" aria-labelledby="inference-disclosure-heading">
      <h2 id="inference-disclosure-heading">Before you submit</h2>
      <p role={inferenceMode === null ? "status" : undefined}>
        {inferenceDisclosureText(inferenceMode)}
      </p>
      <p>Disclosure version: {version}</p>
      <div className="model-limitations">
        <h3>Important assessment limitations</h3>
        <ul>
          {assessmentLimitations(inferenceMode).map((limitation) => (
            <li key={limitation}>{limitation}</li>
          ))}
        </ul>
      </div>
      <label className="acknowledgment">
        <input
          checked={acknowledged}
          disabled={!version}
          onChange={(event) => onAcknowledgedChange(event.currentTarget.checked)}
          type="checkbox"
        />
        {inferenceAcknowledgmentLabel(inferenceMode)}
      </label>
    </section>
  );
}
