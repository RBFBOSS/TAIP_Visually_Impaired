import type { FlashcardResponse } from "../../api/materials";
import type { ViewMode } from "./LessonModeButtons";

interface LessonPanelsProps {
  mode: ViewMode;
  filename: string;
  summaryText: string | null;
  flashcards: FlashcardResponse[];
  fileUrl: string | null;
  extractedText: string | null;
}

const boxStyle = {
  whiteSpace: "pre-wrap" as const,
  font: "inherit",
  border: "2px solid var(--border)",
  padding: "1rem",
  margin: 0,
};

export function LessonPanels({
  mode,
  filename,
  summaryText,
  flashcards,
  fileUrl,
}: LessonPanelsProps) {
  if (mode === "summary") {
    return (
      <section className="document-section" aria-label="Lesson summary">
        <h2>Summary</h2>
        {summaryText ? (
          <pre style={boxStyle}>{summaryText}</pre>
        ) : (
          <p className="hint">No summary available for this lesson yet.</p>
        )}
      </section>
    );
  }

  if (mode === "flashcards") {
    return (
      <section className="document-section" aria-label="Lesson flashcards">
        <h2>Flashcards</h2>
        {flashcards.length === 0 ? (
          <p className="hint">No flashcards generated for this lesson yet.</p>
        ) : (
          <pre style={boxStyle}>
            {flashcards
              .map(
                (card, idx) =>
                  `Card ${idx + 1}\nQuestion: ${card.question}\nAnswer: ${card.answer}`,
              )
              .join("\n\n---\n\n")}
          </pre>
        )}
      </section>
    );
  }

  if (mode === "file") {
    return (
      <section className="document-section" aria-label="PDF document">
        {/* <h2>PDF File</h2> */}
        {fileUrl ? (
          <iframe
            src={fileUrl}
            title={filename || "PDF document"}
            style={{
              width: "100%",
              height: "75vh",
              border: "2px solid var(--border)",
            }}
          />
        ) : (
          <p className="hint">
            PDF file URL is not available for {filename || "this document"}.
          </p>
        )}
      </section>
    );
  }

  return null;
}
