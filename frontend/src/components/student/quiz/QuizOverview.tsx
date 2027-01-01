import type { Lesson } from "../../../hooks/useQuizSession";
import { reviewTime } from "../../../utils/quizUtils";

export function QuizOverview({
  lesson,
  busy,
  startQuiz,
}: {
  lesson: Lesson;
  busy: boolean;
  startQuiz: () => void;
}) {
  const { stats } = lesson;
  return (
    <>
      {stats.warning && (
        <div className="warning-banner" role="status" aria-live="polite">
          <h2>Flashcard validation notice</h2>
          <p>{stats.warning}</p>
        </div>
      )}
      <section
        className="quiz-overview"
        aria-labelledby="quiz-overview-heading"
      >
        <h2 id="quiz-overview-heading">
          {stats.total_cards}{" "}
          {stats.total_cards === 1 ? "flashcard" : "flashcards"} in this lesson
        </h2>
        {stats.total_cards === 0 ? (
          <p>There are no flashcards to quiz on yet.</p>
        ) : (
          <>
            <dl className="quiz-facts">
              <div>
                <dt>Due now</dt>
                <dd>{stats.due_cards}</dd>
              </div>
              <div>
                <dt>Not studied yet</dt>
                <dd>{stats.new_cards}</dd>
              </div>
              <div>
                <dt>Still learning</dt>
                <dd>{stats.learning_cards}</dd>
              </div>
              <div>
                <dt>Learned</dt>
                <dd>{stats.learned_cards}</dd>
              </div>
            </dl>
            {!stats.due_cards && !stats.new_cards && (
              <p>
                No cards are due.{" "}
                {stats.next_due_at &&
                  `Next review: ${reviewTime(stats.next_due_at, lesson.checkedAt)}. `}
                You can still practise all of them.
              </p>
            )}
          </>
        )}
      </section>
      {stats.total_cards > 0 && (
        <section
          className="document-section"
          aria-labelledby="quiz-instructions"
        >
          <h2 id="quiz-instructions">How the quiz works</h2>
          <p>Nothing on this page changes until you press a button.</p>
          <ol>
            <li>Try to recall the answer, then use Show answer to check it.</li>
            <li>
              Choose a rating. It saves your review and sets the next review
              time.
            </li>
            <li>
              You can skip a card without rating it, or end the quiz at any
              time.
            </li>
          </ol>
          <p>
            Your ratings and skips are saved as you go, so you can end the quiz
            or leave and continue later.
          </p>
          {!lesson?.openQuiz && (
            <button
              type="button"
              className="button button--primary"
              aria-disabled={busy}
              onClick={startQuiz}
            >
              Start quiz
            </button>
          )}
        </section>
      )}
    </>
  );
}
