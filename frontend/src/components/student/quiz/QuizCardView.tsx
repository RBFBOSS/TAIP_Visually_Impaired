import type { MouseEvent, RefObject } from "react";
import type { QuizRating, ShownCard } from "../../../types/student/quizTypes";
import { RATINGS, relativeInterval } from "../../../utils/quizUtils";

export function QuizCardView({
  shown,
  cardWarning,
  thinkingMs,
  busy,
  question,
  answer,
  revealAnswer,
  rateCard,
}: {
  shown: ShownCard;
  cardWarning: string | null;
  thinkingMs: number | null;
  busy: boolean;
  question: RefObject<HTMLHeadingElement | null>;
  answer: RefObject<HTMLParagraphElement | null>;
  revealAnswer: (event: Pick<MouseEvent, "timeStamp">) => void;
  rateCard: (rating: QuizRating, clickedAt: number) => void;
}) {
  return (
    <section className="card" aria-labelledby="card-position">
      {cardWarning && (
        <p className="warning-message" role="status" aria-live="polite">
          {cardWarning}
        </p>
      )}
      <p className="card__position" id="card-position">
        {shown.position}
      </p>
      <p className="card__status" id="card-status">
        {shown.status}
      </p>
      <p className="card__label">Question</p>
      <h2
        ref={question}
        className="card__question"
        tabIndex={-1}
        aria-describedby="card-position card-status"
      >
        {shown.card.question}
      </h2>
      <div className="card__actions">
        <button
          type="button"
          className="button button--secondary"
          onClick={() => question.current?.focus()}
        >
          Repeat question
        </button>
        <button
          type="button"
          className="button button--primary"
          aria-disabled={thinkingMs !== null || busy}
          onClick={revealAnswer}
        >
          Show answer
        </button>
      </div>
      {thinkingMs !== null && (
        <div className="card__answer">
          <p className="card__label">Answer</p>
          <p
            ref={answer}
            className="card__answer-text"
            tabIndex={-1}
            aria-describedby="card-position"
          >
            {shown.card.answer}
          </p>
          <button
            type="button"
            className="button button--secondary"
            onClick={() => answer.current?.focus()}
          >
            Repeat answer
          </button>
          <p className="card__grade-label" id="card-grade-label">
            How well did you remember this card?
          </p>
          <div
            className="card__grades"
            role="group"
            aria-labelledby="card-grade-label"
          >
            {RATINGS.map(({ value, label }) => (
              <button
                key={value}
                type="button"
                className="button button--secondary button--grade"
                aria-disabled={busy}
                onClick={(event) => rateCard(value, event.timeStamp)}
              >
                {label}{" "}
                <span className="button__interval">
                  Review {relativeInterval(shown.card.review_in_seconds[value])}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
