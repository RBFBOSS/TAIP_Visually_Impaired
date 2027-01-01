import axios from "axios";
import { apiClient, getErrorMessage } from "./client";
import { QuizConflictError, QuizIntervalsChangedError } from "../types/student/quizTypes";
import type { QuizProgress, QuizSession, OpenQuiz, QuizNextCard, QuizReviewRequest, QuizReview, QuizIntervals } from "../types/student/quizTypes";

function quizActionError(error: unknown, fallback: string): Error {
  const message = getErrorMessage(error, fallback);
  return axios.isAxiosError(error) && error.response?.status === 409
    ? new QuizConflictError(message, { cause: error })
    : new Error(message, { cause: error });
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
