import { Link } from "react-router";
import { QuizCardView } from "../../../components/student/quiz/QuizCardView";
import { QuizOverview } from "../../../components/student/quiz/QuizOverview";
import { QuizProgressBar } from "../../../components/student/quiz/QuizProgressBar";
import { QuizSummary } from "../../../components/student/quiz/QuizSummary";
import { UnfinishedQuiz } from "../../../components/student/quiz/UnfinishedQuiz";
import { usePageTitle } from "../../../hooks/usePageTitle";
import { useQuizSession } from "../../../hooks/useQuizSession";
import { useQuizVoice } from "../../../hooks/useQuizVoice";
import { useRouteFocus } from "../../../hooks/useRouteFocus";

export function LessonQuiz({
  documentId,
  initialTitle,
}: {
  documentId: string;
  initialTitle: string;
}) {
  const quiz = useQuizSession(documentId);
  const {
    lesson,
    stats,
    run,
    shown,
    result,
    thinkingMs,
    quizWarning,
    cardWarning,
    progress,
    progressError,
    error,
    working,
    busy,
    status,
    reviewed,
    skipped,
    left,
    quizHeading,
    question,
    answer,
    errorSummary,
    startQuiz,
    continueQuiz,
    reloadQuiz,
    revealAnswer,
    rateCard,
    skipCard,
    endQuiz,
    retryNextCard,
    retryProgress,
  } = quiz;
  const lessonTitle = lesson?.title || initialTitle;
  const heading = lessonTitle ? `Quiz: ${lessonTitle}` : "Quiz";
  usePageTitle(
    `${error || (result && progressError) ? "Error: " : ""}${heading} – EVIS`,
  );
  useRouteFocus("quiz-heading");
  useQuizVoice(heading, quiz);

  return (
    <div className="quiz-page">
      <h1 ref={quizHeading} id="quiz-heading" tabIndex={-1}>
        {heading}
      </h1>
      {error && (
        <div
          className="error-summary"
          ref={errorSummary}
          role="alert"
          tabIndex={-1}
          aria-labelledby="quiz-error-heading"
          aria-describedby="quiz-error-message"
        >
          <h2 id="quiz-error-heading">There is a problem</h2>
          <p className="error-message" id="quiz-error-message">
            {error.message}
          </p>
        </div>
      )}
      <p className="quiz-status" role="status">
        {status}
      </p>

      {((!run && !lesson && error) || error?.recovery === "reload") && (
        <button
          type="button"
          className="button button--primary"
          onClick={reloadQuiz}
        >
          {lesson ? "Reload quiz" : "Try loading the quiz again"}
        </button>
      )}
      {!run && lesson?.openQuiz && (
        <UnfinishedQuiz
          openQuiz={lesson.openQuiz}
          checkedAt={lesson.checkedAt}
          busy={busy}
          continueQuiz={continueQuiz}
          startQuiz={startQuiz}
        />
      )}
      {!run && stats && lesson && (
        <QuizOverview lesson={lesson} busy={busy} startQuiz={startQuiz} />
      )}
      {run && !result && (
        <>
          {quizWarning && (
            <p
              className="warning-banner warning-message"
              role="status"
              aria-live="polite"
            >
              {quizWarning}
            </p>
          )}
          <QuizProgressBar
            total={run.total}
            reviewed={reviewed}
            skipped={skipped}
            left={left}
          />
          {shown && (
            <QuizCardView
              shown={shown}
              cardWarning={cardWarning}
              thinkingMs={thinkingMs}
              busy={busy}
              question={question}
              answer={answer}
              revealAnswer={revealAnswer}
              rateCard={rateCard}
            />
          )}
          <div className="button-group">
            {shown && (
              <button
                type="button"
                className="button button--secondary"
                aria-disabled={busy}
                onClick={skipCard}
              >
                Skip card
              </button>
            )}
            {!shown && error?.recovery === "next-card" && (
              <button
                type="button"
                className="button button--primary"
                aria-disabled={busy}
                onClick={retryNextCard}
              >
                Load next card
              </button>
            )}
            <button
              type="button"
              className="button button--secondary"
              aria-disabled={working !== null || error?.recovery === "reload"}
              onClick={endQuiz}
            >
              End quiz
            </button>
          </div>
        </>
      )}

      {run && result && (
        <QuizSummary
          run={run}
          complete={result === "complete"}
          progress={progress}
          progressError={progressError}
          busy={busy}
          onContinue={continueQuiz}
          onStart={startQuiz}
          onRetryProgress={retryProgress}
        />
      )}
      <p className="quiz-return">
        <Link to={`/studyroom/${documentId}`}>Back to lesson</Link>
      </p>
    </div>
  );
}
