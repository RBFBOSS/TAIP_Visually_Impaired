import type {
  QuizRating,
  OpenQuiz,
  QuizRun,
  QuizCard,
} from "../types/student/quizTypes";

export const RATINGS: { value: QuizRating; label: string }[] = [
  { value: "AGAIN", label: "Again" },
  { value: "HARD", label: "Hard" },
  { value: "GOOD", label: "Good" },
  { value: "EASY", label: "Easy" },
];

export function relativeInterval(seconds: number): string {
  const sign = seconds < 0 ? -1 : 1;
  const length = Math.abs(seconds);
  const relativeTime = new Intl.RelativeTimeFormat("en", { numeric: "always" });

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

export function reviewTime(dueAt: string, checkedAt: number): string {
  const seconds = (Date.parse(dueAt) - checkedAt) / 1000;
  return seconds <= 0 ? "due now" : relativeInterval(seconds);
}

export function lastSavedTime(quiz: OpenQuiz, checkedAt: number): string {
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

export function restoreRun(quiz: OpenQuiz): QuizRun {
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

export function cardStatus(card: QuizCard, checkedAt: number): string {
  if (card.state === "NEW" || !card.due_at) return "New card";
  return Date.parse(card.due_at) <= checkedAt
    ? "Due for review"
    : `Not due yet: due ${reviewTime(card.due_at, checkedAt)}`;
}

export function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "Unable to continue the quiz.";
}
