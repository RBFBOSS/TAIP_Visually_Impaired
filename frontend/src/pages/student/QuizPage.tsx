import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type MouseEvent,
  type ReactNode,
} from "react";
import { Link, useLocation, useParams } from "react-router";
import {
  fetchLessonDocument,
  fetchNextQuizCard,
  fetchOpenQuiz,
  fetchQuizProgress,
  QuizConflictError,
  QuizIntervalsChangedError,
  skipQuizCard,
  startQuizSession,
  submitQuizReview,
  type OpenQuiz,
  type QuizActivity,
  type QuizCard,
  type QuizProgress,
  type QuizRating,
} from "../../api/lessons";
import { usePageTitle } from "../../hooks/usePageTitle";
import { useRouteFocus } from "../../hooks/useRouteFocus";

const RATINGS: { value: QuizRating; label: string }[] = [
  { value: "AGAIN", label: "Again" },
  { value: "HARD", label: "Hard" },
  { value: "GOOD", label: "Good" },
  { value: "EASY", label: "Easy" },
];

type ProgressSnapshot = { stats: QuizProgress; checkedAt: number };

type QuizRun = QuizActivity & { sessionId: string };

type ShownCard = { card: QuizCard; position: string; status: string };

type ProgressUpdate = {
  snapshot: ProgressSnapshot | null;
  error: string | null;
};
type QuizError = { message: string; recovery?: "next-card" | "reload" };

const relativeTime = new Intl.RelativeTimeFormat("en", { numeric: "always" });
const dateTime = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

function relativeInterval(seconds: number): string {
  const sign = seconds < 0 ? -1 : 1;
  const length = Math.abs(seconds);
  if (length < 3600)
    return relativeTime.format(
      sign * Math.max(1, Math.round(length / 60)),
      "minute",
    );
  if (length < 86400)
    return relativeTime.format(sign * Math.round(length / 3600), "hour");
  if (length < 30 * 86400)
    return relativeTime.format(sign * Math.round(length / 86400), "day");
  return relativeTime.format(sign * Math.round(length / (30 * 86400)), "month");
}

function reviewTime(dueAt: string, checkedAt: number): string {
  const seconds = (Date.parse(dueAt) - checkedAt) / 1000;
  return seconds <= 0 ? "due now" : relativeInterval(seconds);
}

function lastSavedTime(quiz: OpenQuiz, checkedAt: number): string {
  const lastReview = quiz.reviews.reduce(
    (latest, review) => Math.max(latest, Date.parse(review.reviewed_at)),
    0,
  );
  const lastSkip = quiz.skips.reduce(
    (latest, skip) => Math.max(latest, Date.parse(skip.skipped_at)),
    0,
  );
  const elapsed = (checkedAt - Math.max(lastReview, lastSkip)) / 1000;
  return elapsed < 60 ? "just now" : relativeInterval(-elapsed);
}

function restoreRun(quiz: OpenQuiz): QuizRun {
  const run: QuizRun = {
    sessionId: quiz.session.id,
    total: quiz.total,
    reviewed: quiz.reviews.length,
    skipped: quiz.skips.length,
    rating_counts: {},
    thinking_time_ms: 0,
    time_spent_ms: 0,
  };
  for (const review of quiz.reviews) {
    run.rating_counts[review.rating] =
      (run.rating_counts[review.rating] ?? 0) + 1;
    run.thinking_time_ms += review.response_latency_ms;
    run.time_spent_ms += review.time_spent_ms ?? 0;
  }
  for (const skip of quiz.skips) run.time_spent_ms += skip.time_spent_ms;
  return run;
}

function cardStatus(card: QuizCard, checkedAt: number): string {
  if (card.state === "NEW" || !card.due_at) return "New card";
  return Date.parse(card.due_at) <= checkedAt
    ? "Due for review"
    : `Not due yet: due ${reviewTime(card.due_at, checkedAt)}`;
}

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

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "Unable to continue the quiz.";
}

function StatsTable({
  id,
  title,
  rows,
}: {
  id: string;
  title: string;
  rows: [string, ReactNode][];
}) {
  return (
    <section className="document-section" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      <table className="quiz-stats" aria-labelledby={id}>
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function QuizSummary({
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

function LessonQuiz({
  documentId,
  initialTitle,
}: {
  documentId: string;
  initialTitle: string;
}) {
  const [lesson, setLesson] = useState<
    (ProgressSnapshot & { title: string; openQuiz: OpenQuiz | null }) | null
  >(null);
  const [lessonAttempt, setLessonAttempt] = useState(0);
  const [run, setRun] = useState<QuizRun | null>(null);
  const [shown, setShown] = useState<ShownCard | null>(null);
  const [quizWarning, setQuizWarning] = useState<string | null>(null);
  const [cardWarning, setCardWarning] = useState<string | null>(null);
  const [thinkingMs, setThinkingMs] = useState<number | null>(null);
  const [result, setResult] = useState<"complete" | "ended" | null>(null);
  const [latestProgress, setLatestProgress] = useState<ProgressUpdate | null>(
    null,
  );
  const [error, setError] = useState<QuizError | null>(null);
  const [working, setWorking] = useState<string | null>(null);
  const [loadingNext, setLoadingNext] = useState(false);

  const writeRequest = useRef<AbortController | null>(null);
  const nextRequest = useRef<AbortController | null>(null);
  const progressRequest = useRef<AbortController | null>(null);
  const questionShownAt = useRef(0);
  const quizHeading = useRef<HTMLHeadingElement>(null);
  const question = useRef<HTMLHeadingElement>(null);
  const answer = useRef<HTMLParagraphElement>(null);
  const errorSummary = useRef<HTMLDivElement>(null);

  const lessonTitle = lesson?.title || initialTitle;
  const heading = lessonTitle ? `Quiz: ${lessonTitle}` : "Quiz";
  const progress = latestProgress ? latestProgress.snapshot : lesson;
  const progressError = latestProgress?.error ?? null;
  usePageTitle(
    `${error || (result && progressError) ? "Error: " : ""}${heading} – EVIS`,
  );
  useRouteFocus("quiz-heading");

  useEffect(() => {
    const request = new AbortController();
    const { signal } = request;
    void Promise.all([
      fetchLessonDocument(documentId, signal),
      fetchQuizProgress(documentId, signal),
      fetchOpenQuiz(documentId, signal),
    ])
      .then(([doc, stats, openQuiz]) => {
        if (signal.aborted) return;
        setLesson({
          title: doc.filename.replace(/\.pdf$/i, "") || doc.filename,
          stats,
          checkedAt: Date.now(),
          openQuiz,
        });
      })
      .catch((error: unknown) => {
        if (!signal.aborted) setError({ message: errorMessage(error) });
      });
    return () => request.abort();
  }, [documentId, lessonAttempt]);

  useEffect(
    () => () => {
      writeRequest.current?.abort();
      nextRequest.current?.abort();
      progressRequest.current?.abort();
    },
    [],
  );

  const hasOpenQuiz = lesson?.openQuiz != null;
  useLayoutEffect(() => {
    if (hasOpenQuiz && document.activeElement === document.body)
      quizHeading.current?.focus();
  }, [hasOpenQuiz]);

  const cardId = shown?.card.flashcard_id;
  useLayoutEffect(() => {
    if (cardId) {
      questionShownAt.current = performance.now();
      question.current?.focus();
    }
  }, [cardId]);

  useLayoutEffect(() => {
    if (thinkingMs !== null) answer.current?.focus();
  }, [thinkingMs]);

  useLayoutEffect(() => {
    if (error) errorSummary.current?.focus();
  }, [error]);

  async function write(
    message: string,
    action: (signal: AbortSignal) => Promise<void>,
  ) {
    if (writeRequest.current) return;
    const request = new AbortController();
    writeRequest.current = request;
    setWorking(message);
    setError(null);
    try {
      await action(request.signal);
    } catch (error) {
      if (!request.signal.aborted) {
        if (error instanceof QuizConflictError) {
          setShown(null);
          setThinkingMs(null);
          setError({ message: error.message, recovery: "next-card" });
        } else {
          setError({ message: errorMessage(error) });
        }
      }
    } finally {
      writeRequest.current = null;
      if (!request.signal.aborted) setWorking(null);
    }
  }

  async function refreshLessonProgress() {
    progressRequest.current?.abort();
    const request = new AbortController();
    progressRequest.current = request;
    setLatestProgress({ snapshot: null, error: null });
    try {
      const snapshot = await fetchQuizProgress(documentId, request.signal).then(
        (stats) => ({ stats, checkedAt: Date.now() }),
      );
      if (!request.signal.aborted) setLatestProgress({ snapshot, error: null });
    } catch (error) {
      if (!request.signal.aborted)
        setLatestProgress({ snapshot: null, error: errorMessage(error) });
    } finally {
      if (progressRequest.current === request) progressRequest.current = null;
    }
  }

  async function loadNextCard(current: QuizRun, refreshProgress = false) {
    if (nextRequest.current) return;
    const request = new AbortController();
    nextRequest.current = request;
    setLoadingNext(true);
    setShown(null);
    setThinkingMs(null);
    setError(null);
    // Keep lesson progress ready so End quiz can show the summary without a request.
    if (refreshProgress) void refreshLessonProgress();
    try {
      const [next, checkedAt] = await fetchNextQuizCard(
        current.sessionId,
        request.signal,
      ).then((next) => [next, Date.now()] as const);
      if (request.signal.aborted) return;
      const { card, warning, card_warning, ...activity } = next;
      setQuizWarning(warning ?? null);
      setCardWarning(card_warning ?? null);
      setRun({ ...activity, sessionId: current.sessionId });
      if (card) {
        setShown({
          card,
          position: `Card ${activity.reviewed + activity.skipped + 1} of ${activity.total}`,
          status: cardStatus(card, checkedAt),
        });
      } else {
        setResult("complete");
        if (!refreshProgress) void refreshLessonProgress();
      }
    } catch (error) {
      if (!request.signal.aborted) {
        setError({
          message: errorMessage(error),
          recovery: error instanceof QuizConflictError ? "reload" : "next-card",
        });
      }
    } finally {
      if (nextRequest.current === request) {
        nextRequest.current = null;
        setLoadingNext(false);
      }
    }
  }

  function startQuiz() {
    const total = progress?.stats.total_cards ?? lesson?.stats.total_cards ?? 0;
    if (!total || nextRequest.current) return;
    void write("Starting the quiz…", async (signal) => {
      const session = await startQuizSession(documentId, signal);
      if (signal.aborted) return;
      const nextRun: QuizRun = {
        sessionId: session.id,
        total,
        reviewed: 0,
        skipped: 0,
        rating_counts: {},
        thinking_time_ms: 0,
        time_spent_ms: 0,
      };
      setRun(nextRun);
      setResult(null);
      void loadNextCard(nextRun);
    });
  }

  function continueQuiz() {
    if (writeRequest.current || nextRequest.current) return;
    const current =
      run ?? (lesson?.openQuiz ? restoreRun(lesson.openQuiz) : null);
    if (!current) return;
    setRun(current);
    setResult(null);
    void loadNextCard(current, true);
  }

  function reloadQuiz() {
    if (writeRequest.current || nextRequest.current) return;
    progressRequest.current?.abort();
    quizHeading.current?.focus();
    setRun(null);
    setLesson(null);
    setResult(null);
    setLatestProgress(null);
    setError(null);
    setLessonAttempt((attempt) => attempt + 1);
  }

  function timeOnCard(clickedAt: number) {
    return Math.max(
      0,
      Math.min(2 ** 31 - 1, Math.round(clickedAt - questionShownAt.current)),
    );
  }

  function revealAnswer(event: MouseEvent<HTMLButtonElement>) {
    if (writeRequest.current || nextRequest.current || thinkingMs !== null)
      return;
    setThinkingMs(timeOnCard(event.timeStamp));
  }

  function rateCard(rating: QuizRating, clickedAt: number) {
    if (!run || !shown || thinkingMs === null || nextRequest.current) return;
    const timeSpentMs = timeOnCard(clickedAt);
    void write("Saving your rating…", async (signal) => {
      const { card } = shown;
      try {
        await submitQuizReview(
          run.sessionId,
          {
            flashcard_id: card.flashcard_id,
            rating,
            response_latency_ms: thinkingMs,
            time_spent_ms: timeSpentMs,
            expected_interval_seconds: card.review_in_seconds[rating],
          },
          signal,
        );
      } catch (error) {
        if (!signal.aborted && error instanceof QuizIntervalsChangedError) {
          setShown({
            ...shown,
            card: { ...card, review_in_seconds: error.intervals },
          });
        }
        throw error;
      }
      if (signal.aborted) return;
      const updated = {
        ...run,
        reviewed: run.reviewed + 1,
        rating_counts: {
          ...run.rating_counts,
          [rating]: (run.rating_counts[rating] ?? 0) + 1,
        },
        thinking_time_ms: run.thinking_time_ms + thinkingMs,
        time_spent_ms: run.time_spent_ms + timeSpentMs,
      };
      setRun(updated);
      void loadNextCard(updated, true);
    });
  }

  function skipCard(event: MouseEvent<HTMLButtonElement>) {
    if (!run || !shown || nextRequest.current) return;
    const timeSpentMs = timeOnCard(event.timeStamp);
    void write("Saving your skip…", async (signal) => {
      await skipQuizCard(
        run.sessionId,
        shown.card.flashcard_id,
        timeSpentMs,
        signal,
      );
      if (signal.aborted) return;
      const updated = {
        ...run,
        skipped: run.skipped + 1,
        time_spent_ms: run.time_spent_ms + timeSpentMs,
      };
      setRun(updated);
      void loadNextCard(updated);
    });
  }

  function endQuiz() {
    if (writeRequest.current || error?.recovery === "reload") return;
    nextRequest.current?.abort();
    nextRequest.current = null;
    setLoadingNext(false);
    setShown(null);
    setThinkingMs(null);
    setError(null);
    setResult(left === 0 ? "complete" : "ended");
  }

  const busy = working !== null || loadingNext;
  const status =
    working ||
    (loadingNext
      ? "Loading next card…"
      : !lesson && !error
        ? "Loading the quiz…"
        : "");
  const reviewed = run?.reviewed ?? 0;
  const skipped = run?.skipped ?? 0;
  const left = run ? Math.max(0, run.total - reviewed - skipped) : 0;
  const stats = lesson?.stats;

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
        <section className="quiz-overview" aria-labelledby="open-quiz-heading">
          <h2 id="open-quiz-heading">Unfinished quiz</h2>
          <p>
            You reviewed {lesson.openQuiz.reviews.length} of{" "}
            {lesson.openQuiz.total} cards
            {lesson.openQuiz.skips.length > 0
              ? ` and skipped ${lesson.openQuiz.skips.length}`
              : ""}
            . Last saved {lastSavedTime(lesson.openQuiz, lesson.checkedAt)}.
          </p>
          <p>
            Starting a new quiz closes this one. Your saved answers are kept.
          </p>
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
      )}
      {!run && stats && (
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
              {stats.total_cards === 1 ? "flashcard" : "flashcards"} in this
              lesson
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
                      lesson &&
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
                <li>
                  Try to recall the answer, then use Show answer to check it.
                </li>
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
                Your ratings and skips are saved as you go, so you can end the
                quiz or leave and continue later.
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
          <div className="quiz-progress">
            <ul
              className="quiz-progress__counts"
              role="list"
              aria-label="Quiz progress"
            >
              <li>
                Reviewed <strong>{reviewed}</strong>
              </li>
              <li>
                Skipped <strong>{skipped}</strong>
              </li>
              <li>
                Left <strong>{left}</strong>
              </li>
            </ul>
            <div className="quiz-progress__track" aria-hidden="true">
              <span
                style={{
                  width: `${run.total ? (1 - left / run.total) * 100 : 0}%`,
                }}
              />
            </div>
          </div>
          {shown && (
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
                          Review{" "}
                          {relativeInterval(
                            shown.card.review_in_seconds[value],
                          )}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </section>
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
                onClick={() => {
                  if (!writeRequest.current) void loadNextCard(run);
                }}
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
          onRetryProgress={() => {
            if (!writeRequest.current) void refreshLessonProgress();
          }}
        />
      )}
      <p className="quiz-return">
        <Link to={`/studyroom/${documentId}`}>Back to lesson</Link>
      </p>
    </div>
  );
}

export default function QuizPage() {
  const { documentId = "" } = useParams<{ documentId: string }>();
  const { state } = useLocation();
  const initialTitle =
    typeof state?.lessonTitle === "string" ? state.lessonTitle : "";
  return (
    <LessonQuiz
      key={documentId}
      documentId={documentId}
      initialTitle={initialTitle}
    />
  );
}
