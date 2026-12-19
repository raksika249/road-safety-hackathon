import { useEffect, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import type { Perspective } from "../../types/assessment";

const MAX_IMAGE_BYTES = 10_000_000;
const ACCEPTED_TYPES = new Set(["image/jpeg", "image/png"]);

interface ImageCaptureProps {
  perspective: Perspective;
  file: File | null;
  onFileChange: (file: File | null) => void;
}

const VIEW_GUIDANCE: Record<Perspective, string> = {
  front: "Face the camera. Keep the rider's face and helmet visible, in focus, and evenly lit.",
  side: "Turn sideways. Keep the helmet profile visible, in focus, and unobstructed.",
};

export function ImageCapture({ perspective, file, onFileChange }: ImageCaptureProps) {
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [cameraActive, setCameraActive] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const inputId = `${perspective}-image`;

  function stopCamera() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setCameraActive(false);
  }

  useEffect(() => stopCamera, []);

  async function startCamera() {
    setCameraError(null);
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("Camera access is unavailable in this browser.");
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: perspective === "front" ? "user" : "environment" },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraActive(true);
    } catch {
      stopCamera();
      setCameraError("Unable to access the camera. You can upload an image instead.");
    }
  }

  async function capturePhoto() {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0 || video.videoHeight === 0) {
      setCameraError("The camera image is not ready. Wait a moment and try again.");
      return;
    }

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) {
      setCameraError("Unable to capture an image. You can upload an image instead.");
      return;
    }
    context.drawImage(video, 0, 0);
    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/jpeg", 0.92),
    );
    if (!blob) {
      setCameraError("Unable to capture an image. You can upload an image instead.");
      return;
    }

    onFileChange(new File([blob], `${perspective}-capture.jpg`, { type: "image/jpeg" }));
    stopCamera();
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const nextFile = event.currentTarget.files?.[0] ?? null;
    setFileError(null);
    if (!nextFile) return;
    if (!ACCEPTED_TYPES.has(nextFile.type)) {
      setFileError("Choose a JPEG or PNG image.");
      event.currentTarget.value = "";
      return;
    }
    if (nextFile.size <= 0 || nextFile.size > MAX_IMAGE_BYTES) {
      setFileError("Choose a non-empty image no larger than 10 MB.");
      event.currentTarget.value = "";
      return;
    }
    onFileChange(nextFile);
  }

  return (
    <fieldset className="image-capture">
      <legend>{perspective === "front" ? "Front view" : "Side view"}</legend>
      <p>{VIEW_GUIDANCE[perspective]}</p>
      <label htmlFor={inputId}>
        {perspective === "front" ? "Front view image" : "Side view image"}
      </label>
      <input
        accept="image/jpeg,image/png"
        capture={perspective === "front" ? "user" : "environment"}
        id={inputId}
        onChange={handleFileChange}
        type="file"
      />
      {file && <p role="status">Selected: {file.name}</p>}
      {fileError && <p role="alert">{fileError}</p>}
      {!cameraActive ? (
        <button onClick={() => void startCamera()} type="button">
          Use camera
        </button>
      ) : (
        <div className="camera-preview">
          <video aria-label={`${perspective} camera preview`} muted playsInline ref={videoRef} />
          <button onClick={() => void capturePhoto()} type="button">
            Capture photo
          </button>
          <button onClick={stopCamera} type="button">
            Cancel camera
          </button>
        </div>
      )}
      {cameraError && <p role="alert">{cameraError}</p>}
    </fieldset>
  );
}
