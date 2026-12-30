import { apiClient, getErrorMessage } from "./client";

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
