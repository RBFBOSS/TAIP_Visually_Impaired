import { apiClient, getErrorMessage } from "./client";

export interface LessonDocumentDetail {
  id: string;
  title: string;
  filename: string;
  status: string;
  uploaded_at: string;
  page_count: number | null;
  preview?: string | null;
  error_message?: string | null;
  file_url?: string | null;
  text?: string | null;
}

export interface DocumentListItem {
  id: string;
  title: string;
  filename: string;
  size_bytes?: number;
  status: string;
  uploaded_at: string;
  page_count: number | null;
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

export async function fetchDocumentFileUrl(
  documentId: string,
  signal?: AbortSignal,
): Promise<string> {
  try {
    const { data } = await apiClient.get<{ url: string }>(
      `/documents/${documentId}/file-url`,
      { signal },
    );
    return data.url;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Unable to load uploaded file."), {
      cause: error,
    });
  }
}

export async function fetchLessonText(
  documentId: string,
  signal?: AbortSignal,
): Promise<string> {
  try {
    const { data } = await apiClient.get<{ text: string }>(
      `/documents/${documentId}/text`,
      { signal },
    );
    return data.text;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Unable to load document text."), {
      cause: error,
    });
  }
}
