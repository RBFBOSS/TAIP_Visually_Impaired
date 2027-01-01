import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import {
  fetchLessonDocument,
  fetchDocumentFileUrl,
  fetchLessonSummary,
} from "../../api/lessons";
import { usePageTitle } from "../../hooks/usePageTitle";
import { useRouteFocus } from "../../hooks/useRouteFocus";

type ViewMode = "menu" | "summary";

const POLL_INTERVAL_MS = 1500;
const MAX_POLL_ATTEMPTS = 40;

function parseViewMode(raw: string | null): ViewMode {
  if (raw === "summary") {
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

  const navigate = useNavigate();

  const mode = parseViewMode(searchParams.get("mode"));

  const [title, setTitle] = useState<string>("");
  // const [filename, setFilename] = useState<string>("");
  const [summaryText, setSummaryText] = useState<string | null>(null);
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
          // setFilename("");
          setSummaryText(null);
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
        // setFilename(doc.filename);
        setTitle(resolvedTitle);

        let attempts = 0;
        while (
          doc.status !== "COMPLETED" &&
          doc.status !== "FAILED" &&
          attempts < MAX_POLL_ATTEMPTS
        ) {
          setStatusMessage("Generating summary and flashcards. Please wait…");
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

        setStatusMessage("Loading summary…");

        const summary = await fetchLessonSummary(documentId, signal).catch(
          () => null,
        );

        if (signal.aborted) {
          return;
        }

        setSummaryText(summary);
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

  useEffect(() => {
    function readSummary() {
      setSearchParams({ mode: "summary" });
      window.speechSynthesis.cancel();
      const text = summaryText || "No summary available.";
      // Sentence by sentence, because Chrome can cut off long speech
      for (const part of text.match(/[^.!?]+[.!?]*/g) ?? []) {
        window.speechSynthesis.speak(new SpeechSynthesisUtterance(part));
      }
    }
    window.addEventListener("evis:read-summary", readSummary);
    return () => window.removeEventListener("evis:read-summary", readSummary);
  }, [summaryText, setSearchParams]);

  // Stop reading when leaving the lesson
  useEffect(() => () => window.speechSynthesis.cancel(), [documentId]);

  useEffect(() => {
    const open = () => navigate(`/studyroom/${documentId}/flashcards`);
    window.addEventListener("evis:open-flashcards", open);
    return () => window.removeEventListener("evis:open-flashcards", open);
  }, [documentId, navigate]);

  useEffect(() => {
    const openQuiz = () =>
      navigate(`/studyroom/${documentId}/quiz`, {
        state: { lessonTitle: title, readIntro: true },
      });
    window.addEventListener("evis:open-quiz", openQuiz);
    return () => window.removeEventListener("evis:open-quiz", openQuiz);
  }, [documentId, title, navigate]);

  const handleViewPdf = async () => {
    if (!documentId) return;
    // Open the tab during the click so it is not blocked as a popup.
    const tab = window.open("", "_blank");
    try {
      const url = await fetchDocumentFileUrl(documentId);
      if (tab) {
        tab.opener = null;
        tab.location.href = url;
      } else {
        window.location.assign(url);
      }
    } catch {
      tab?.close();
      window.alert("Could not open the PDF.");
    }
  };

  useEffect(() => {
    const openPdf = () => void handleViewPdf();
    window.addEventListener("evis:open-pdf", openPdf);
    return () => window.removeEventListener("evis:open-pdf", openPdf);
  });

  const handleSelectMode = (nextMode: ViewMode) => {
    if (nextMode === "menu") {
      setSearchParams({});
    } else {
      setSearchParams({ mode: nextMode });
    }
  };

  const ready = !loading && !errorMsg;
  return (
    <main id="main-content" className="container" tabIndex={-1}>
      <p className="hint">
        <Link to="/studyroom">Back to Study Room</Link>
      </p>

      <h1
        id="lesson-heading"
        tabIndex={-1}
        style={{ margin: "1.5rem 0", textAlign: "center" }}
      >
        {heading}
      </h1>

      {loading && <p role="status">{statusMessage}</p>}
      {errorMsg && (
        <div className="error-summary" role="alert">
          <p className="error-message">{errorMsg}</p>
        </div>
      )}
      {/* {ready && <p className="hint">Source file: {filename}</p>} */}

      {ready && (
        <section
          className="document-section"
          aria-label="Choose how to study this lesson"
        >
          {/* <h2>What would you like to view?</h2> */}
          <div className="button-group button-group--stacked">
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
              className="button button--secondary"
              onClick={() => navigate(`/studyroom/${documentId}/flashcards`)}
            >
              Flashcards
            </button>

            {documentId && (
              <button
                type="button"
                className="button button--secondary"
                onClick={() =>
                  navigate(`/studyroom/${documentId}/quiz`, {
                    state: { lessonTitle: title },
                  })
                }
              >
                Quiz
              </button>
            )}

            <button
              type="button"
              className="button button--secondary"
              onClick={() => void handleViewPdf()}
            >
              View PDF (NEW TAB)
            </button>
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
    </main>
  );
}
