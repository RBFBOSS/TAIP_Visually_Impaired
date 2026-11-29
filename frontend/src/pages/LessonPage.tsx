import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import {
  fetchLessonDocument,
  fetchLessonFlashcards,
  fetchLessonSummary,
  type FlashcardResponse,
} from "../api/lessons";

type ViewMode = "menu" | "summary" | "flashcards";

function parseViewMode(raw: string | null): ViewMode {
  if (raw === "summary" || raw === "flashcards") {
    return raw;
  }
  return "menu";
}

function stripPdfExtension(filename: string): string {
  return filename.replace(/\.pdf$/i, "");
}

export default function LessonPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();

  const mode = parseViewMode(searchParams.get("mode"));

  const [title, setTitle] = useState<string>("");
  const [filename, setFilename] = useState<string>("");
  const [summaryText, setSummaryText] = useState<string | null>(null);
  const [flashcards, setFlashcards] = useState<FlashcardResponse[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function loadLessonData() {
      if (!documentId) {
        if (!cancelled) {
          setTitle("");
          setFilename("");
          setSummaryText(null);
          setFlashcards([]);
          setErrorMsg("Missing lesson identifier.");
          setLoading(false);
        }
        return;
      }

      if (!cancelled) {
        setLoading(true);
        setErrorMsg(null);
      }

      try {
        const doc = await fetchLessonDocument(documentId);

        const [summaryResult, flashcardsResult] = await Promise.allSettled([
          fetchLessonSummary(documentId),
          fetchLessonFlashcards(documentId),
        ]);

        if (cancelled) {
          return;
        }

        setFilename(doc.filename);
        setTitle(stripPdfExtension(doc.filename) || doc.filename);

        setSummaryText(
          summaryResult.status === "fulfilled" ? summaryResult.value : null
        );
        setFlashcards(
          flashcardsResult.status === "fulfilled" ? flashcardsResult.value : []
        );
        setLoading(false);
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(
            err instanceof Error ? err.message : "Failed to load the lesson."
          );
          setLoading(false);
        }
      }
    }

    void loadLessonData();

    return () => {
      cancelled = true;
    };
  }, [documentId]);

  const handleSelectMode = (nextMode: ViewMode) => {
    if (nextMode === "menu") {
      setSearchParams({});
    } else {
      setSearchParams({ mode: nextMode });
    }
  };

  if (loading) {
    return (
      <main id="main-content" className="container" tabIndex={-1}>
        <p aria-live="polite">Loading lesson...</p>
      </main>
    );
  }

  if (errorMsg) {
    return (
      <main id="main-content" className="container" tabIndex={-1}>
        <div className="error-summary" role="alert">
          <h2>Unable to display lesson</h2>
          <p className="error-message">{errorMsg}</p>
        </div>
        <Link to="/studyroom" className="button button--secondary">
          Back to Study Room
        </Link>
      </main>
    );
  }

  return (
    <main id="main-content" className="container" tabIndex={-1}>
      <p className="hint">
        <Link to="/studyroom">Back to Study Room</Link>
      </p>

      <h1>{title}</h1>
      <p className="hint">Source file: {filename}</p>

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
        </div>
      </section>

      {mode === "summary" && (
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

      {mode === "flashcards" && (
        <section className="document-section" aria-label="Lesson flashcards">
          <h2>Flashcards</h2>
          {flashcards.length === 0 ? (
            <p className="hint">No flashcards generated for this lesson yet.</p>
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
              {flashcards
                .map(
                  (card, idx) =>
                    `Card ${idx + 1}\nQuestion: ${card.question}\nAnswer: ${card.answer}`
                )
                .join("\n\n---\n\n")}
            </pre>
          )}
        </section>
      )}
    </main>
  );
}