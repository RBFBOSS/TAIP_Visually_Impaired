import { useLayoutEffect, useRef } from "react";
import { StatsTable } from "./StatsTable";
import type { QuizRun, ProgressSnapshot, QuizRating } from "../../../types/student/quizTypes";
import { reviewTime } from "../../../utils/quizUtils"; 

const RATINGS: { value: QuizRating; label: string }[] = [
  { value: "AGAIN", label: "Again" },
  { value: "HARD", label: "Hard" },
  { value: "GOOD", label: "Good" },
  { value: "EASY", label: "Easy" },
];

const dateTime = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

function duration(milliseconds: number): string {
  const seconds = Math.max(0, Math.round(milliseconds / 1000));
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  const remainder = seconds % 60;
  const unit = (n: number, label: string) =>
    `${n} ${label}${n === 1 ? "" : "s"}`;
  return [
    hours ? unit(hours, "hour") : "",
    minutes ? unit(minutes, "minute") : "",
    remainder || seconds === 0 ? unit(remainder, "second") : "",
  ]
    .filter(Boolean)
    .join(" ");
}

export function QuizSummary({
  run,
  complete,
  progress,
  progressError,
  busy,
  onContinue,
  onStart,
  onRetryProgress,
}: {
  run: QuizRun;
  complete: boolean;
  progress: ProgressSnapshot | null;
  progressError: string | null;
  busy: boolean;
  onContinue: () => void;
  onStart: () => void;
  onRetryProgress: () => void;
}) {
  const banner = useRef<HTMLElement>(null);
  useLayoutEffect(() => banner.current?.focus(), []);

  const { reviewed, skipped } = run;
  const dueAt = progress?.stats.next_due_at;
  const nextReview =
    progress && dueAt ? reviewTime(dueAt, progress.checkedAt) : null;

  return (
    <>
      <section
        ref={banner}
        className="success-banner"
        tabIndex={-1}
        aria-labelledby="quiz-result"
        aria-describedby="quiz-result-details"
      >
        <h2 id="quiz-result">{complete ? "Quiz complete" : "Quiz ended"}</h2>
        <p id="quiz-result-details">
          You reviewed {reviewed} of {run.total} cards
          {skipped > 0 ? ` and skipped ${skipped}` : ""}.{" "}
          {complete
            ? nextReview
              ? `Next review: ${nextReview}.`
              : progress
                ? "No review scheduled yet."
                : ""
            : reviewed || skipped
              ? "Your answers are saved. You can continue this quiz now or later."
              : "No ratings or skips were saved. You can continue this quiz now."}
        </p>
      </section>
      <StatsTable
        id="quiz-stats-heading"
        title="This quiz"
        rows={[
          ["Cards reviewed", reviewed],
          ["Cards skipped", skipped],
          ...RATINGS.map(({ value, label }): [string, number] => [
            label,
            run.rating_counts[value] ?? 0,
          ]),
          [
            "Average thinking time",
            reviewed
              ? duration(run.thinking_time_ms / reviewed)
              : "No cards reviewed",
          ],
          ["Time spent on cards", duration(run.time_spent_ms)],
        ]}
      />
      {progress ? (
        <StatsTable
          id="quiz-lesson-progress"
          title="Lesson progress"
          rows={[
            ["Learned", progress.stats.learned_cards],
            ["Still learning", progress.stats.learning_cards],
            ["Not studied yet", progress.stats.new_cards],
            ["Due now", progress.stats.due_cards],
            [
              "Next review",
              dueAt && nextReview ? (
                <>
                  {nextReview}
                  <br />
                  <time dateTime={dueAt}>
                    {dateTime.format(Date.parse(dueAt))}
                  </time>
                </>
              ) : (
                "Not scheduled yet"
              ),
            ],
          ]}
        />
      ) : (
        <section
          className="document-section"
          aria-labelledby="quiz-lesson-progress"
        >
          <h2 id="quiz-lesson-progress">Lesson progress</h2>
          {progressError ? (
            <>
              <p className="error-message" role="alert">
                {progressError}
              </p>
              <button
                type="button"
                className="button button--secondary"
                aria-disabled={busy}
                onClick={onRetryProgress}
              >
                Retry lesson progress
              </button>
            </>
          ) : (
            <p role="status">Loading lesson progress…</p>
          )}
        </section>
      )}
      <div className="button-group">
        {!complete && (
          <button
            type="button"
            className="button button--primary"
            aria-disabled={busy}
            onClick={onContinue}
          >
            Continue quiz
          </button>
        )}
        <button
          type="button"
          className={`button ${complete ? "button--primary" : "button--secondary"}`}
          aria-disabled={busy}
          onClick={onStart}
        >
          Start a new quiz
        </button>
      </div>
    </>
  );
}