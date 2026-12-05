<<<<<<< HEAD
import axios from "axios";
import { authHeaders } from "../auth/apiAuthService";

const apiClient = axios.create({
  baseURL:
    import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ??
    "http://localhost:8000",
  withCredentials: true,
});

apiClient.interceptors.request.use((config) => {
  const token = authHeaders().Authorization;
  if (token) config.headers.set("Authorization", token);
  return config;
});

export interface LessonDocumentDetail {
  id: string;
  title: string;
  filename: string;
  status: string;
  uploaded_at: string;
  page_count: number | null;
  preview?: string | null;
  error_message?: string | null;
}

export interface DocumentListItem {
  id: string;
  title: string;
  filename: string;
  status: string;
  uploaded_at: string;
  page_count: number | null;
}

export interface SummaryResponse {
  document_id: string;
  summary: string;
}

export interface FlashcardCitation {
  id: string;
  page_number: number | null;
  source_excerpt: string;
}

export interface FlashcardResponse {
  id: string;
  document_id: string;
  question: string;
  answer: string;
  status?: "DRAFT" | "APPROVED" | "REJECTED";
  validated_by?: string | null;
  validated_at?: string | null;
  citations?: FlashcardCitation[];
}

export interface QuizSession {
  id: string;
  document_id: string;
  status: "ACTIVE" | "COMPLETED" | "INTERRUPTED";
  started_at: string;
  ended_at: string | null;
}

export type QuizRating = "AGAIN" | "HARD" | "GOOD" | "EASY";
type QuizIntervals = Record<QuizRating, number>;

export interface QuizCard {
  flashcard_id: string;
  question: string;
  answer: string;
  state: "NEW" | "LEARNING" | "REVIEW" | "RELEARNING";
  due_at: string | null;
  review_in_seconds: QuizIntervals;
  status: "DRAFT" | "APPROVED" | "REJECTED";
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
  warning: string | null;
  warning_audience: string | null;
  uses_unvalidated_flashcards: boolean;
  card_warning: string | null;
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

type QuizReview = Pick<QuizCard, "flashcard_id" | "state"> & { due_at: string };

interface QuizReviewRequest {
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

function getErrorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string" && detail.trim().length > 0) {
      return detail;
    }
    if (typeof error.message === "string" && error.message.trim().length > 0) {
      return error.message;
    }
  }
  if (error instanceof Error && error.message.trim().length > 0) {
    return error.message;
  }
  return fallback;
}

function quizActionError(error: unknown, fallback: string): Error {
  const message = getErrorMessage(error, fallback);
  return axios.isAxiosError(error) && error.response?.status === 409
    ? new QuizConflictError(message, { cause: error })
    : new Error(message, { cause: error });
}

export async function fetchLessonDocument(
  documentId: string,
  signal?: AbortSignal,
): Promise<LessonDocumentDetail> {
  try {
    const { data } = await apiClient.get<LessonDocumentDetail>(
      `/documents/${documentId}`,
      { signal },
    );
    return data;
  } catch (error) {
    throw new Error(
      getErrorMessage(error, "Unable to load lesson document details."),
      { cause: error },
    );
  }
}

export async function fetchDocuments(
  signal?: AbortSignal,
): Promise<DocumentListItem[]> {
  try {
    const { data } = await apiClient.get<DocumentListItem[]>("/documents", {
      signal,
    });
    return data;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Failed to load documents."), {
      cause: error,
    });
  }
}

export async function fetchLessonSummary(
  documentId: string,
  signal?: AbortSignal,
): Promise<string> {
  try {
    const { data } = await apiClient.get<SummaryResponse>(
      `/materials/summary/${documentId}`,
      { signal },
    );
    return data.summary;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Failed to load summary."), {
      cause: error,
    });
  }
}

export async function fetchLessonFlashcards(
  documentId: string,
  signal?: AbortSignal,
): Promise<FlashcardResponse[]> {
  try {
    const { data } = await apiClient.get<FlashcardResponse[]>(
      `/materials/flashcards/${documentId}`,
      { signal },
    );
    return data;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Failed to load flashcards."), {
      cause: error,
    });
  }
}

export async function fetchQuizProgress(
  documentId: string,
  signal: AbortSignal,
): Promise<QuizProgress> {
  try {
    const { data } = await apiClient.get<QuizProgress>(
      `/quiz/documents/${documentId}/progress`,
      { signal },
    );
    return data;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Unable to load lesson progress."), {
      cause: error,
    });
  }
}

export async function startQuizSession(
  documentId: string,
  signal: AbortSignal,
): Promise<QuizSession> {
  try {
    const { data } = await apiClient.post<QuizSession>(
      "/quiz/sessions",
      { document_id: documentId },
      { signal },
    );
    return data;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Unable to start the quiz."), {
      cause: error,
    });
  }
}

export async function fetchOpenQuiz(
  documentId: string,
  signal: AbortSignal,
): Promise<OpenQuiz | null> {
  try {
    const { data } = await apiClient.get<OpenQuiz | null>(
      `/quiz/documents/${documentId}/open-session`,
      { signal },
    );
    return data;
  } catch (error) {
    throw new Error(
      getErrorMessage(error, "Unable to check for an unfinished quiz."),
      { cause: error },
    );
  }
}

export async function fetchNextQuizCard(
  sessionId: string,
  signal: AbortSignal,
): Promise<QuizNextCard> {
  try {
    const { data } = await apiClient.get<QuizNextCard>(
      `/quiz/sessions/${sessionId}/next-card`,
      { signal },
    );
    return data;
  } catch (error) {
    throw quizActionError(error, "Unable to load the next card.");
  }
}

export async function submitQuizReview(
  sessionId: string,
  review: QuizReviewRequest,
  signal: AbortSignal,
): Promise<QuizReview> {
  try {
    const { data } = await apiClient.post<QuizReview>(
      `/quiz/sessions/${sessionId}/reviews`,
      review,
      { signal },
    );
    return data;
  } catch (error) {
    if (
      axios.isAxiosError<{
        detail?: { message: string; review_in_seconds: QuizIntervals };
      }>(error)
    ) {
      const detail = error.response?.data?.detail;
      if (error.response?.status === 409 && detail?.review_in_seconds) {
        throw new QuizIntervalsChangedError(
          detail.message,
          detail.review_in_seconds,
        );
      }
    }
    throw quizActionError(error, "Unable to save the review.");
  }
}

export async function skipQuizCard(
  sessionId: string,
  flashcardId: string,
  timeSpentMs: number,
  signal: AbortSignal,
): Promise<void> {
  try {
    await apiClient.post(
      `/quiz/sessions/${sessionId}/skips`,
      {
        flashcard_id: flashcardId,
        time_spent_ms: timeSpentMs,
      },
      { signal },
    );
  } catch (error) {
    throw quizActionError(error, "Unable to skip the card.");
  }
}
=======
export * from "./documents";
export * from "./materials";
export * from "./quiz";
>>>>>>> 5dd1b4b (Refactored frontend and made the pdf file visible in the lesson page + added my AI assistance reports)
