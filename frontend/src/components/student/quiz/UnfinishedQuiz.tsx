import type { OpenQuiz } from "../../../types/student/quizTypes";
import { lastSavedTime } from "../../../utils/quizUtils";

export function UnfinishedQuiz({
  openQuiz,
  checkedAt,
  busy,
  continueQuiz,
  startQuiz,
}: {
  openQuiz: OpenQuiz;
  checkedAt: number;
  busy: boolean;
  continueQuiz: () => void;
  startQuiz: () => void;
}) {
  return (
    <section className="quiz-overview" aria-labelledby="open-quiz-heading">
      <h2 id="open-quiz-heading">Unfinished quiz</h2>
      <p>
        You reviewed {openQuiz.reviews.length} of {openQuiz.total} cards
        {openQuiz.skips.length > 0
          ? ` and skipped ${openQuiz.skips.length}`
          : ""}
        . Last saved {lastSavedTime(openQuiz, checkedAt)}.
      </p>
      <p>Starting a new quiz closes this one. Your saved answers are kept.</p>
      <div className="button-group">
        <button
          type="button"
          className="button button--primary"
          aria-disabled={busy}
          onClick={continueQuiz}
        >
          Continue quiz
        </button>
        <button
          type="button"
          className="button button--secondary"
          aria-disabled={busy}
          onClick={startQuiz}
        >
          Start a new quiz
        </button>
      </div>
    </section>
  );
}
