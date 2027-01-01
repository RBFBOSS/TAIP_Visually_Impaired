export interface QuizSession {
  id: string;
  document_id: string;
  status: "ACTIVE" | "COMPLETED" | "INTERRUPTED";
  started_at: string;
  ended_at: string | null;
}

export type QuizIntervals = Record<QuizRating, number>;

export interface QuizCard {
  flashcard_id: string;
  question: string;
  answer: string;
  state: "NEW" | "LEARNING" | "REVIEW" | "RELEARNING";
  due_at: string | null;
  review_in_seconds: QuizIntervals;
  status?: "DRAFT" | "APPROVED" | "REJECTED";
}

export interface QuizActivity {
  reviewed: number;
  skipped: number;
  total: number;
  rating_counts: Partial<Record<QuizRating, number>>;
  thinking_time_ms: number;
  time_spent_ms: number;
}

export interface QuizNextCard extends QuizActivity {
  card: QuizCard | null;
  warning?: string | null;
  warning_audience?: string | null;
  uses_unvalidated_flashcards?: boolean;
  card_warning?: string | null;
}

export interface OpenQuiz {
  session: QuizSession;
  total: number;
  reviews: {
    rating: QuizRating;
    response_latency_ms: number;
    time_spent_ms: number | null;
    reviewed_at: string;
  }[];
  skips: { time_spent_ms: number; skipped_at: string }[];
}

export interface QuizProgress {
  total_cards: number;
  new_cards: number;
  learning_cards: number;
  learned_cards: number;
  due_cards: number;
  next_due_at: string | null;
  approved_cards?: number;
  page_count?: number | null;
  warning?: string | null;
  warning_audience?: string | null;
  uses_unvalidated_flashcards?: boolean;
}

export type QuizReview = Pick<QuizCard, "flashcard_id" | "state"> & {
  due_at: string;
};

export interface QuizReviewRequest {
  flashcard_id: string;
  rating: QuizRating;
  response_latency_ms: number;
  time_spent_ms: number;
  expected_interval_seconds: number;
}

export class QuizConflictError extends Error {}

export class QuizIntervalsChangedError extends Error {
  readonly intervals: QuizIntervals;

  constructor(message: string, intervals: QuizIntervals) {
    super(message);
    this.intervals = intervals;
  }
}

export type ProgressSnapshot = { stats: QuizProgress; checkedAt: number };

export type QuizRun = QuizActivity & { sessionId: string };

export type ShownCard = { card: QuizCard; position: string; status: string };

export type ProgressUpdate = {
  snapshot: ProgressSnapshot | null;
  error: string | null;
};

export type QuizError = { message: string; recovery?: "next-card" | "reload" };

export type QuizRating = "AGAIN" | "HARD" | "GOOD" | "EASY";
