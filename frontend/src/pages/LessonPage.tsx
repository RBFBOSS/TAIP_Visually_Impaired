import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import {
  fetchLessonDocument,
  fetchLessonFlashcards,
  fetchLessonSummary,
  type FlashcardResponse,
} from "../api/lessons";
import { usePageTitle } from "../hooks/usePageTitle";
import { useRouteFocus } from "../hooks/useRouteFocus";

type ViewMode = "menu" | "summary" | "flashcards";

const POLL_INTERVAL_MS = 1500;
const MAX_POLL_ATTEMPTS = 40;

function parseViewMode(raw: string | null): ViewMode {
  if (raw === "summary" || raw === "flashcards") {
    return raw;
  }
  return "menu";
}

function stripPdfExtension(filename: string): string {
  return filename.replace(/\.pdf$/i, "");
}

function sleep(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }

    const timer = window.setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);

    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };

    signal.addEventListener("abort", onAbort, { once: true });
  });
}

export default function LessonPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();

  const mode = parseViewMode(searchParams.get("mode"));

  const [title, setTitle] = useState<string>("");
  const [filename, setFilename] = useState<string>("");
  const [pageCount, setPageCount] = useState<number | null>(null);
  const [summaryText, setSummaryText] = useState<string | null>(null);
  const [flashcards, setFlashcards] = useState<FlashcardResponse[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [statusMessage, setStatusMessage] = useState<string>("Loading lesson…");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const heading = errorMsg ? "Unable to display lesson" : title || "Lesson";

  usePageTitle(`${errorMsg ? "Error: " : ""}${heading} – EVIS`);
  useRouteFocus("lesson-heading");

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;

    async function loadLessonData() {
      if (!documentId) {
        if (!signal.aborted) {
          setTitle("");
          setFilename("");
          setSummaryText(null);
          setFlashcards([]);
          setErrorMsg("Missing lesson identifier.");
          setLoading(false);
        }
        return;
      }

      if (!signal.aborted) {
        setLoading(true);
        setStatusMessage("Loading lesson…");
        setErrorMsg(null);
      }

      try {
        let doc = await fetchLessonDocument(documentId, signal);
        if (signal.aborted) {
          return;
        }

        const resolvedTitle = stripPdfExtension(doc.filename) || doc.filename;
        setFilename(doc.filename);
        setTitle(resolvedTitle);
        setPageCount(doc.page_count ?? null);

        let attempts = 0;
        while (
          doc.status !== "COMPLETED" &&
          doc.status !== "FAILED" &&
          attempts < MAX_POLL_ATTEMPTS
        ) {
          setStatusMessage(
            "Generating summary and flashcards. Please wait…",
          );
          await sleep(POLL_INTERVAL_MS, signal);
          if (signal.aborted) {
            return;
          }
          attempts += 1;
          doc = await fetchLessonDocument(documentId, signal);
          if (signal.aborted) {
            return;
          }
        }

        if (doc.status === "FAILED") {
          setErrorMsg(
            doc.error_message ||
              "Processing failed for this document. Please try uploading it again.",
          );
          setLoading(false);
          return;
        }

        if (doc.status !== "COMPLETED") {
          setErrorMsg(
            "Study material generation is taking longer than expected. Please try again.",
          );
          setLoading(false);
          return;
        }

        setStatusMessage("Loading summary and flashcards…");

        const [summaryResult, flashcardsResult] = await Promise.allSettled([
          fetchLessonSummary(documentId, signal),
          fetchLessonFlashcards(documentId, signal),
        ]);

        if (signal.aborted) {
          return;
        }

        setSummaryText(
          summaryResult.status === "fulfilled" ? summaryResult.value : null,
        );
        setFlashcards(
          flashcardsResult.status === "fulfilled" ? flashcardsResult.value : [],
        );
        setLoading(false);
      } catch (err) {
        if (signal.aborted) {
          return;
        }
        setErrorMsg(
          err instanceof Error ? err.message : "Failed to load the lesson.",
        );
        setLoading(false);
      }
    }

    void loadLessonData();

    return () => {
      controller.abort();
    };
  }, [documentId]);

  const handleSelectMode = (nextMode: ViewMode) => {
    if (nextMode === "menu") {
      setSearchParams({});
    } else {
      setSearchParams({ mode: nextMode });
    }
  };

  const ready = !loading && !errorMsg;
  const approvedCards = flashcards.filter((card) => card.status === "APPROVED");
  const approvedCount = approvedCards.length;
  const recommendedCount = pageCount != null ? pageCount * 2 : null;
  const needsDrafts =
    approvedCount === 0 || (recommendedCount != null && approvedCount < recommendedCount);
  const visibleFlashcards =
    flashcards.length === 0
      ? []
      : needsDrafts
        ? flashcards.filter((card) => (card.status ?? "DRAFT") !== "REJECTED")
        : approvedCards;
  const flashcardsWarning =
    visibleFlashcards.length === 0
      ? null
      : approvedCount === 0
        ? "This document has no validated flashcards. You will be tested with a set of unvalidated flashcards."
        : recommendedCount != null && approvedCount < recommendedCount
          ? `This document has ${approvedCount} validated flashcards; ${recommendedCount} are recommended for ${pageCount} pages.`
          : null;

  return (
    <main id="main-content" className="container" tabIndex={-1}>
      <p className="hint">
        <Link to="/studyroom">Back to Study Room</Link>
      </p>

      <h1 id="lesson-heading" tabIndex={-1}>
        {heading}
      </h1>
      {loading && <p role="status">{statusMessage}</p>}
      {errorMsg && (
        <div className="error-summary" role="alert">
          <p className="error-message">{errorMsg}</p>
        </div>
      )}
      {ready && <p className="hint">Source file: {filename}</p>}

      {ready && (
        <section
          className="document-section"
          aria-label="Choose how to study this lesson"
        >
          <h2>What would you like to view?</h2>
          <div className="button-group">
            <button
              type="button"
              className={`button ${
                mode === "summary" ? "button--primary" : "button--secondary"
              }`}
              aria-pressed={mode === "summary"}
              onClick={() => handleSelectMode("summary")}
            >
              Summary
            </button>

            <button
              type="button"
              className={`button ${
                mode === "flashcards" ? "button--primary" : "button--secondary"
              }`}
              aria-pressed={mode === "flashcards"}
              onClick={() => handleSelectMode("flashcards")}
            >
              Flashcards
            </button>

            {documentId && (
              <Link
                to={`/studyroom/${documentId}/quiz`}
                state={{ lessonTitle: title }}
                className="button button--secondary"
              >
                Quiz
              </Link>
            )}
          </div>
        </section>
      )}

      {ready && mode === "summary" && (
        <section className="document-section" aria-label="Lesson summary">
          <h2>Summary</h2>
          {summaryText ? (
            <pre
              style={{
                whiteSpace: "pre-wrap",
                font: "inherit",
                border: "2px solid var(--border)",
                padding: "1rem",
                margin: 0,
              }}
            >
              {summaryText}
            </pre>
          ) : (
            <p className="hint">No summary available for this lesson yet.</p>
          )}
        </section>
      )}

      {ready && mode === "flashcards" && (
        <section className="document-section" aria-label="Lesson flashcards">
          <h2>Flashcards</h2>
          {flashcardsWarning && (
            <div className="warning-banner" role="status" aria-live="polite">
              <p>{flashcardsWarning}</p>
            </div>
          )}
          {visibleFlashcards.length === 0 ? (
            <p className="hint">No flashcards available for this lesson yet.</p>
          ) : (
            <pre
              style={{
                whiteSpace: "pre-wrap",
                font: "inherit",
                border: "2px solid var(--border)",
                padding: "1rem",
                margin: 0,
              }}
            >
              {visibleFlashcards
                .map((card, idx) => {
                  const statusLabel =
                    card.status === "APPROVED" ? "Validated" : "Unvalidated yet";
                  return `Card ${idx + 1} (${statusLabel})\nQuestion: ${card.question}\nAnswer: ${card.answer}`;
                })
                .join("\n\n---\n\n")}
            </pre>
          )}
        </section>
      )}
    </main>
  );
}