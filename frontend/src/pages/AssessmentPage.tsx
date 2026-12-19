import { useEffect, useState } from "react";
import { AssessmentResult } from "../components/assessment/AssessmentResult";
import { ExternalInferenceDisclosure } from "../components/assessment/ExternalInferenceDisclosure";
import { ImageCapture } from "../components/capture/ImageCapture";
import {
  AssessmentSubmissionError,
  getAssessmentConfiguration,
  submitAssessment,
  type AssessmentConfiguration,
} from "../services/assessmentSubmissionApi";
import type { Assessment, Perspective } from "../types/assessment";

interface AssessmentPageProps {
  accessToken: string;
  onSignOut?: () => Promise<void>;
}

export function AssessmentPage({ accessToken, onSignOut }: AssessmentPageProps) {
  const [frontImage, setFrontImage] = useState<File | null>(null);
  const [sideImage, setSideImage] = useState<File | null>(null);
  const [acknowledged, setAcknowledged] = useState(false);
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  const [configuration, setConfiguration] = useState<AssessmentConfiguration | null>(null);
  const [configurationError, setConfigurationError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void getAssessmentConfiguration()
      .then((result) => {
        if (active) setConfiguration(result);
      })
      .catch((cause: unknown) => {
        if (active) {
          setConfigurationError(
            cause instanceof Error
              ? cause.message
              : "The current assessment disclosure could not be loaded.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const images: Record<Perspective, File | null> = {
    front: frontImage,
    side: sideImage,
  };
  const updateImage = (perspective: Perspective, file: File | null) => {
    if (perspective === "front") setFrontImage(file);
    else setSideImage(file);
    setAssessment(null);
    setError(null);
  };
  const canSubmit = Boolean(
    frontImage
      && sideImage
      && acknowledged
      && configuration
      && configuration.disclosure_version
      && !submitting,
  );

  async function handleSubmit() {
    if (
      !frontImage
      || !sideImage
      || !acknowledged
      || !configuration?.disclosure_version
      || submitting
    ) {
      return;
    }
    setError(null);
    setAssessment(null);
    setSubmitting(true);
    try {
      const result = await submitAssessment({
        accessToken,
        frontImage,
        sideImage,
        externalInferenceAcknowledged: true,
        disclosureVersion: configuration.disclosure_version,
        idempotencyKey: crypto.randomUUID(),
      });
      setAssessment(result);
    } catch (cause) {
      setError(
        cause instanceof AssessmentSubmissionError
          ? cause.message
          : cause instanceof Error
            ? cause.message
            : "The assessment could not be completed. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="shell">
      <div className="assessment-shell">
        <header className="assessment-header">
          <div>
            <p className="eyebrow">HelmetCheck</p>
            <h1>Helmet assessment</h1>
          </div>
          {onSignOut && (
            <button onClick={() => {
              setSignOutError(null);
              void onSignOut().catch(() => setSignOutError("Unable to sign out. Try again."));
            }} type="button">
              Sign out
            </button>
          )}
        </header>
        {signOutError && <p role="alert">{signOutError}</p>}

        <section className="capture-guidance">
          <h2>Provide two views</h2>
          <p>
            Use good lighting, keep the rider and helmet in focus, and hold the camera
            steady. The front view is the primary view for the final object-detection
            result; the side view provides supplementary helmet-object information.
            Upload is available if camera access is unavailable.
          </p>
        </section>

        {configurationError && <p role="alert">{configurationError}</p>}
        {!configuration && !configurationError && (
          <p role="status">Loading the current assessment disclosure...</p>
        )}

        <div className="image-grid">
          {(["front", "side"] as const).map((perspective) => (
            <ImageCapture
              file={images[perspective]}
              key={perspective}
              onFileChange={(file) => updateImage(perspective, file)}
              perspective={perspective}
            />
          ))}
        </div>

        <ExternalInferenceDisclosure
          acknowledged={acknowledged}
          inferenceMode={configuration?.inference_mode ?? null}
          onAcknowledgedChange={(value) => {
            setAcknowledged(value);
            setAssessment(null);
            setError(null);
          }}
          version={configuration?.disclosure_version ?? ""}
        />

        <button disabled={!canSubmit} onClick={() => void handleSubmit()} type="button">
          {submitting ? "Assessing images..." : "Submit for assessment"}
        </button>
        {error && <p role="alert">{error}</p>}
        {assessment && <AssessmentResult assessment={assessment} />}
      </div>
    </main>
  );
}
