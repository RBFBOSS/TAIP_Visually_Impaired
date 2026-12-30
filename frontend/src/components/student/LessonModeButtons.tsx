import { Link } from "react-router";

export type ViewMode = "menu" | "summary" | "flashcards" | "file";

interface LessonModeButtonsProps {
  documentId: string | undefined;
  title: string;
  mode: ViewMode;
  onSelectMode: (nextMode: ViewMode) => void;
}

export function LessonModeButtons({
  documentId,
  title,
  mode,
  onSelectMode,
}: LessonModeButtonsProps) {
  return (
    <section
      className="document-section"
      aria-label="Choose how to study this lesson"
    >
      <h2>What would you like to view?</h2>
      <div className="button-group">
        <button
          type="button"
          className={`button ${mode === "file" ? "button--primary" : "button--secondary"}`}
          aria-pressed={mode === "file"}
          onClick={() => onSelectMode(mode === "file" ? "menu" : "file")}
        >
          View PDF
        </button>

        <button
          type="button"
          className={`button ${mode === "summary" ? "button--primary" : "button--secondary"}`}
          aria-pressed={mode === "summary"}
          onClick={() => onSelectMode("summary")}
        >
          Summary
        </button>

        <button
          type="button"
          className={`button ${mode === "flashcards" ? "button--primary" : "button--secondary"}`}
          aria-pressed={mode === "flashcards"}
          onClick={() => onSelectMode("flashcards")}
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
  );
}
