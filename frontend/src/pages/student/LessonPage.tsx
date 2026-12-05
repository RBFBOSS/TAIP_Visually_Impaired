import { Link, useParams, useSearchParams } from "react-router";
import { LessonModeButtons, type ViewMode } from "../../components/student/LessonModeButtons";
import { LessonPanels } from "../../components/student/LessonPanels";
import { useLessonData } from "../../hooks/useLessonData";
import { usePageTitle } from "../../hooks/usePageTitle";
import { useRouteFocus } from "../../hooks/useRouteFocus";

function parseViewMode(raw: string | null): ViewMode {
  if (raw === "summary" || raw === "flashcards" || raw === "file") {
    return raw;
  }
  return "menu";
}

export default function LessonPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const mode = parseViewMode(searchParams.get("mode"));

  const {
    title,
    filename,
    summaryText,
    flashcards,
    fileUrl,
    extractedText,
    loading,
    statusMessage,
    errorMsg,
  } = useLessonData(documentId);

  const heading = errorMsg ? "Unable to display lesson" : title || "Lesson";

  usePageTitle(`${errorMsg ? "Error: " : ""}${heading} – EVIS`);
  useRouteFocus("lesson-heading");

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
        <LessonModeButtons
          documentId={documentId}
          title={title}
          mode={mode}
          onSelectMode={handleSelectMode}
        />
      )}

      {ready && (
        <LessonPanels
          mode={mode}
          filename={filename}
          summaryText={summaryText}
          flashcards={flashcards}
          fileUrl={fileUrl}
          extractedText={extractedText}
        />
      )}
    </main>
  );
}