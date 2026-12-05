import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useAuth } from '../../auth/useAuth'
import { fetchDocuments, type DocumentListItem } from '../../api/lessons'
import { type UploadedLessonData } from '../../components/student/PdfUploader'
import { usePageTitle } from '../../hooks/usePageTitle'
import { useRouteFocus } from '../../hooks/useRouteFocus'
import PdfUploader from '../../components/student/PdfUploader'

const uploadedDate = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

function describeLesson(lesson: DocumentListItem): string {
  const parts = [
    `Source file: ${lesson.filename}`,
    `uploaded ${uploadedDate.format(new Date(lesson.uploaded_at))}`,
  ]
  if (lesson.page_count != null) {
    parts.push(`${lesson.page_count} ${lesson.page_count === 1 ? 'page' : 'pages'}`)
  }
  return parts.join(' · ')
}

export default function StudyRoomPage() {
  const { session, busy, signOut } = useAuth()
  const navigate = useNavigate()

  usePageTitle('Study Room – EVIS')
  useRouteFocus('studyroom-heading')

  const [lessons, setLessons] = useState<DocumentListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [reloadCount, setReloadCount] = useState(0)

  useEffect(() => {
    const request = new AbortController()
    fetchDocuments(request.signal)
      .then((list) => {
        if (!request.signal.aborted) {
          setLessons(list)
          setLoading(false)
        }
      })
      .catch((error: unknown) => {
        if (!request.signal.aborted) {
          setLoadError(
            error instanceof Error ? error.message : 'Failed to load your lessons.',
          )
          setLoading(false)
        }
      })
    return () => request.abort()
  }, [reloadCount])

  if (session === null) {
    return null
  }

  function handleUploadSuccess(newLesson: UploadedLessonData) {
    setLessons((prev) => [
      {
        id: newLesson.id,
        title: newLesson.title,
        filename: newLesson.originalFilename,
        status: 'UPLOADED',
        uploaded_at: newLesson.uploadedAt,
        page_count: null,
      },
      ...prev,
    ])
    navigate(`/studyroom/${newLesson.id}`)
  }

  function handleRetry() {
    setLoadError(null)
    setLoading(true)
    setReloadCount((count) => count + 1)
  }

  return (
    <>
      <h1 id="studyroom-heading" tabIndex={-1}>
        Study Room
      </h1>
      <button className="button" onClick={async () => { try { await signOut() } finally { navigate('/sign-in?signed-out=1') } }}>Sign out</button>
      <p className="hint">
        Upload a PDF file to create a new lesson, or open one of your existing
        lessons below.
      </p>

      {/* 1. FIRST ELEMENT: Reusable PDF upload component */}
      <PdfUploader
        disabled={busy}
        onUploadSuccess={handleUploadSuccess}
      />

      <hr />

      {/* 2. SECOND ELEMENT: All generated lessons */}
      <section
        aria-labelledby="lessons-list-heading"
        className="document-section"
      >
        <h2 id="lessons-list-heading">Your lessons</h2>

        {loading ? (
          <p role="status">Loading your lessons…</p>
        ) : loadError ? (
          <div className="error-summary" role="alert">
            <h2>Unable to load your lessons</h2>
            <p className="error-message">{loadError}</p>
            <button
              type="button"
              className="button button--secondary"
              onClick={handleRetry}
            >
              Try again
            </button>
          </div>
        ) : lessons.length === 0 ? (
          <p className="hint">
            You have not created any lessons yet. Use the upload form above to
            create your first lesson.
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
                <p className="hint">{describeLesson(lesson)}</p>
                <div className="button-group">
                  <Link
                    to={`/studyroom/${lesson.id}?mode=summary`}
                    className="button button--secondary"
                  >
                    Summary
                  </Link>
                  <Link
                    to={`/studyroom/${lesson.id}?mode=flashcards`}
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
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}
