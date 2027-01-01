import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type MouseEvent,
} from "react";
import {
  fetchLessonDocument,
  fetchNextQuizCard,
  fetchOpenQuiz,
  fetchQuizProgress,
  skipQuizCard,
  startQuizSession,
  submitQuizReview,
} from "../api/lessons";
import type {
  OpenQuiz,
  ProgressSnapshot,
  ProgressUpdate,
  QuizError,
  QuizRating,
  QuizRun,
  ShownCard,
} from "../types/student/quizTypes";
import {
  QuizConflictError,
  QuizIntervalsChangedError,
} from "../types/student/quizTypes";
import { cardStatus, errorMessage, restoreRun } from "../utils/quizUtils";

export type Lesson = ProgressSnapshot & {
  title: string;
  openQuiz: OpenQuiz | null;
};

export function useQuizSession(documentId: string) {
  const [lesson, setLesson] = useState<Lesson | null>(null);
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

  const progress = latestProgress ? latestProgress.snapshot : lesson;
  const progressError = latestProgress?.error ?? null;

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

  function revealAnswer(event: Pick<MouseEvent, "timeStamp">) {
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

  function skipCard(event: Pick<MouseEvent, "timeStamp">) {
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

  function retryNextCard() {
    if (run && !writeRequest.current) void loadNextCard(run);
  }

  function retryProgress() {
    if (!writeRequest.current) void refreshLessonProgress();
  }

  return {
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
  };
}
