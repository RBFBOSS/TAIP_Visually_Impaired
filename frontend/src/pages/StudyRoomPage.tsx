import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useAuth } from '../auth/useAuth'
import {
  type UploadedLessonData,
} from '../components/PdfUploader'
import { usePageTitle } from '../hooks/usePageTitle'
import { useRouteFocus } from '../hooks/useRouteFocus'
import PdfUploader from '../components/PdfUploader'

export default function StudyRoomPage() {
  const { session, busy } = useAuth()
  const navigate = useNavigate()

  usePageTitle('Study Room – EVIS')
  useRouteFocus('studyroom-heading')

  const [lessons, setLessons] = useState<UploadedLessonData[]>([])

  if (session === null) {
    return null
  }

  function handleUploadSuccess(newLesson: UploadedLessonData) {
    setLessons((prev) => [newLesson, ...prev])
    navigate(`/studyroom/${newLesson.id}`)
  }

  return (
    <>
      <h1 id="studyroom-heading" tabIndex={-1}>
        Study Room
      </h1>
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

        {lessons.length === 0 ? (
          <p className="hint">
            You have not created any lessons yet. Use the upload form above to
            create your first lesson.
          </p>
        ) : (
          <ul className="document-list">
            {lessons.map((lesson) => (
              <li key={lesson.id} className="document-list__item">
                <h3>
                  <Link to={`/studyroom/${lesson.id}`}>{lesson.title}</Link>
                </h3>
                <p className="hint">Source file: {lesson.originalFilename}</p>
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
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}