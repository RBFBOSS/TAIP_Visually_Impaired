import { authHeaders } from "../../auth/apiAuthService";
import {
  useId,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";

const MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024; // 25 MB
const DEFAULT_UPLOAD_ERROR = "The PDF could not be uploaded. Try again.";

export interface UploadedLessonData {
  id: string;
  title: string;
  originalFilename: string;
  sizeBytes: number;
  uploadedAt: string;
}

interface PdfUploaderProps {
  disabled?: boolean;
  onUploadSuccess: (lesson: UploadedLessonData) => void;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const kilobytes = bytes / 1024;
  if (kilobytes < 1024) {
    return `${kilobytes.toFixed(1)} KB`;
  }
  return `${(kilobytes / 1024).toFixed(1)} MB`;
}

function stripPdfExtension(filename: string): string {
  return filename.replace(/\.pdf$/i, "");
}

function validatePdfFile(file: File | null): string | null {
  if (!file) {
    return "Choose a PDF file before uploading.";
  }
  const isPdfMime = file.type === "application/pdf";
  const isPdfExtension = file.name.toLowerCase().endsWith(".pdf");
  if (!isPdfMime && !isPdfExtension) {
    return "The selected file must be a PDF (.pdf).";
  }
  if (file.size === 0) {
    return "The selected PDF file is empty.";
  }
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return "The selected PDF file must be 25 MB or smaller.";
  }
  return null;
}

function focusAfterRender(element: HTMLElement | null) {
  requestAnimationFrame(() => {
    element?.focus();
  });
}

export default function PdfUploader({
  disabled = false,
  onUploadSuccess,
}: PdfUploaderProps) {
  const fileInputId = useId();
  const fileHintId = useId();
  const fileErrorId = useId();
  const selectedFileStatusId = useId();

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const triggerButtonRef = useRef<HTMLButtonElement | null>(null);
  const errorSummaryRef = useRef<HTMLDivElement | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [statusAnnouncement, setStatusAnnouncement] = useState("");

  const isInteractionDisabled = uploading || disabled;

  function reportFileError(message: string, clearSelection = false) {
    if (clearSelection) {
      setSelectedFile(null);
    }
    setFileError(message);
    setStatusAnnouncement(`Error: ${message}`);
    focusAfterRender(errorSummaryRef.current);
  }

  function handleChooseFileClick() {
    if (isInteractionDisabled) {
      return;
    }
    fileInputRef.current?.click();
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const nextFile = event.target.files?.[0] ?? null;

    if (!nextFile) {
      setSelectedFile(null);
      setFileError(null);
      setStatusAnnouncement("No file selected.");
      return;
    }

    const validationError = validatePdfFile(nextFile);
    if (validationError) {
      event.target.value = "";
      reportFileError(validationError, true);
      return;
    }

    setFileError(null);
    setSelectedFile(nextFile);
    setStatusAnnouncement(
      `Selected PDF file ${nextFile.name}, size ${formatFileSize(nextFile.size)}.`,
    );
  }

  async function handleUploadSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isInteractionDisabled) {
      return;
    }

    const validationError = validatePdfFile(selectedFile);
    if (validationError || !selectedFile) {
      reportFileError(validationError ?? "Choose a PDF file before uploading.");
      return;
    }

    setFileError(null);
    setUploading(true);
    setStatusAnnouncement(`Uploading ${selectedFile.name}. Please wait.`);

    try {
      const defaultTitle = stripPdfExtension(selectedFile.name);
      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append("title", defaultTitle);

      const apiBaseUrl =
        import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ??
        "http://localhost:8000";

      const response = await fetch(`${apiBaseUrl}/documents/upload`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders(),
        body: formData,
      });

      if (!response.ok) {
        const body = await response.json().catch(() => null);
        const message =
          typeof body?.detail === "string" ? body.detail : DEFAULT_UPLOAD_ERROR;
        throw new Error(message);
      }

      const uploaded = (await response.json()) as {
        id?: string;
        document_id?: string;
        title?: string;
        original_filename?: string;
        size_bytes?: number;
        created_at?: string;
      };

      const newLesson: UploadedLessonData = {
        id: uploaded.id ?? uploaded.document_id ?? crypto.randomUUID(),
        title: uploaded.title ?? defaultTitle,
        originalFilename: uploaded.original_filename ?? selectedFile.name,
        sizeBytes: uploaded.size_bytes ?? selectedFile.size,
        uploadedAt: uploaded.created_at ?? new Date().toISOString(),
      };

      setSelectedFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }

      onUploadSuccess(newLesson);
    } catch (error) {
      const message =
        error instanceof Error ? error.message : DEFAULT_UPLOAD_ERROR;
      reportFileError(message);
    } finally {
      setUploading(false);
    }
  }

  const describedByIds = [
    fileHintId,
    selectedFile ? selectedFileStatusId : null,
    fileError ? fileErrorId : null,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <>
      <div
        className="visually-hidden"
        role="status"
        aria-live="polite"
        aria-atomic="true"
      >
        {statusAnnouncement}
      </div>

      {fileError ? (
        <div
          ref={errorSummaryRef}
          className="error-summary"
          role="alert"
          tabIndex={-1}
          aria-labelledby="upload-error-summary-heading"
        >
          <h2 id="upload-error-summary-heading">
            There is a problem with your upload
          </h2>
          <ul>
            <li>
              <a
                href={`#${fileInputId}`}
                onClick={(e) => {
                  e.preventDefault();
                  triggerButtonRef.current?.focus();
                }}
              >
                {fileError}
              </a>
            </li>
          </ul>
        </div>
      ) : null}

      <section
        aria-labelledby="upload-section-heading"
        className="document-section"
      >
        <h2 id="upload-section-heading">Create a new lesson</h2>

        <form onSubmit={handleUploadSubmit} noValidate>
          <div className={`form-group${fileError ? " form-group--error" : ""}`}>
            <label htmlFor={fileInputId}>PDF file</label>
            <p id={fileHintId} className="hint">
              Select a single PDF file (.pdf), up to 25 MB. After uploading, you
              will go straight to the generated lesson page.
            </p>

            {fileError ? (
              <p id={fileErrorId} className="error-message">
                <span className="visually-hidden">Error: </span>
                {fileError}
              </p>
            ) : null}

            <input
              ref={fileInputRef}
              id={fileInputId}
              name="file"
              type="file"
              accept="application/pdf,.pdf"
              className="visually-hidden"
              tabIndex={-1}
              aria-invalid={fileError ? true : undefined}
              aria-describedby={describedByIds}
              onChange={handleFileChange}
            />

            <div className="button-group">
              <button
                ref={triggerButtonRef}
                type="button"
                className="button button--secondary"
                aria-describedby={describedByIds}
                aria-disabled={isInteractionDisabled || undefined}
                onClick={handleChooseFileClick}
              >
                {selectedFile
                  ? "Choose a different PDF file"
                  : "Choose PDF file"}
              </button>

              <button
                type="submit"
                className="button button--primary"
                aria-disabled={
                  !selectedFile || isInteractionDisabled || undefined
                }
              >
                {uploading ? "Uploading PDF…" : "Upload PDF and create lesson"}
              </button>
            </div>

            <p id={selectedFileStatusId} className="selected-file-status">
              {selectedFile
                ? `Selected file: ${selectedFile.name} (${formatFileSize(selectedFile.size)})`
                : "No PDF file selected."}
            </p>
          </div>
        </form>
      </section>
    </>
  );
}
