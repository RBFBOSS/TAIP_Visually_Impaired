import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../../auth/useAuth";
import { fetchDocuments, type DocumentListItem } from "../../api/lessons";
import { type UploadedLessonData } from "../../components/student/PdfUploader";
import { usePageTitle } from "../../hooks/usePageTitle";
import { useRouteFocus } from "../../hooks/useRouteFocus";
import PdfUploader from "../../components/student/PdfUploader";
import "./StudyRoomPage.css";

const ERROR_VISIBLE_MS = 8000;

const uploadedDate = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
});

function describeLesson(lesson: DocumentListItem): string[] {
  const parts = [
    `File: ${lesson.filename}`,
    `Added: ${uploadedDate.format(new Date(lesson.uploaded_at))}`,
  ];
  if (lesson.page_count != null) {
    parts.push(`Pages: ${lesson.page_count}`);
  }
  return parts;
}

export default function StudyRoomPage() {
  const { session, busy, signOut } = useAuth();
  const navigate = useNavigate();

  usePageTitle("Study Room – EVIS");
  useRouteFocus("studyroom-heading");

  const [lessons, setLessons] = useState<DocumentListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadCount, setReloadCount] = useState(0);

  const [showError, setShowError] = useState(false);

  useEffect(() => {
    if (!showError) return;
    const timer = window.setTimeout(
      () => setShowError(false),
      ERROR_VISIBLE_MS,
    );
    return () => window.clearTimeout(timer);
  }, [showError]);

  const sessionId = session?.id ?? null;

  useEffect(() => {
    if (!sessionId) {
      return;
    }
    const request = new AbortController();
    fetchDocuments(request.signal)
      .then((list) => {
        if (!request.signal.aborted) {
          setLessons(list);
          setLoading(false);
        }
      })
      .catch((error: unknown) => {
        if (!request.signal.aborted) {
          setLoadError(
            error instanceof Error
              ? error.message
              : "Failed to load your lessons.",
          );
          setLoading(false);
          setShowError(true);
        }
      });
    return () => request.abort();
  }, [reloadCount, sessionId]);

  if (session === null) {
    return null;
  }

  function handleUploadSuccess(newLesson: UploadedLessonData) {
    setLessons((prev) => [
      {
        id: newLesson.id,
        title: newLesson.title,
        filename: newLesson.originalFilename,
        status: "UPLOADED",
        uploaded_at: newLesson.uploadedAt,
        page_count: null,
      },
      ...prev,
    ]);
    navigate(`/studyroom/${newLesson.id}`);
  }

  function handleRetry() {
    setLoadError(null);
    setShowError(false);
    setLoading(true);
    setReloadCount((count) => count + 1);
  }

  return (
    <div className="studyroom">
      <div className="studyroom__header">
        <h1 id="studyroom-heading" tabIndex={-1}>
          Study Room
        </h1>
      </div>
      <p className="hint">
        Add a PDF to start a new lesson, or pick up where you left off.
      </p>

      {/* 1. FIRST ELEMENT: Reusable PDF upload component */}
      <PdfUploader disabled={busy} onUploadSuccess={handleUploadSuccess} />

      {/* 2. SECOND ELEMENT: All generated lessons */}
      <section
        aria-labelledby="lessons-list-heading"
        className="document-section"
      >
        <h2 id="lessons-list-heading">My lessons</h2>

        {loading ? (
          <p role="status">Getting your lessons ready…</p>
        ) : loadError ? (
          <div>
            {showError && (
              <div className="studyroom__error" role="alert">
                <p>
                  <strong>We couldn’t load your lessons.</strong>
                </p>
                <p>{loadError}</p>
              </div>
            )}
            <button
              type="button"
              className="button button--secondary"
              onClick={handleRetry}
            >
              Reload my lessons
            </button>
          </div>
        ) : lessons.length === 0 ? (
          <p className="hint">
            No lessons yet. Add your first PDF above to get started.
          </p>
        ) : (
          <ul className="document-list">
            {lessons.map((lesson) => (
              <li key={lesson.id} className="document-list__item">
                <h3>
                  <Link to={`/studyroom/${lesson.id}`}>
                    {lesson.title || lesson.filename}
                  </Link>
                </h3>
                {describeLesson(lesson).map((line) => (
                  <p key={line} className="hint">
                    {line}
                  </p>
                ))}
                {/* Per-lesson buttons, disabled for now
                <div className="button-group">
                  <Link
                    to={`/studyroom/${lesson.id}?mode=summary`}
                    className="button button--secondary"
                  >
                    Summary
                  </Link>
                  <Link
                    to={`/studyroom/${lesson.id}/flashcards`}
                    className="button button--secondary"
                  >
                    Flashcards
                  </Link>
                  <Link
                    to={`/studyroom/${lesson.id}/quiz`}
                    state={{ lessonTitle: lesson.title || lesson.filename }}
                    className="button button--secondary"
                  >
                    Quiz
                  </Link>
                </div>
                */}
              </li>
            ))}
          </ul>
        )}
      </section>

      <button
        type="button"
        className="button button--secondary"
        onClick={async () => {
          try {
            await signOut();
          } finally {
            navigate("/sign-in?signed-out=1");
          }
        }}
      >
        Sign out
      </button>
    </div>
  );
}
