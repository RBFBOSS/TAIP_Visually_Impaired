import axios from "axios";

const apiClient = axios.create({
  baseURL:
    import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ??
    "http://localhost:8000",
  withCredentials: true,
});

export interface UploadPdfResponse {
  id: string;
  student_id: string;
  title: string;
  original_filename: string;
  storage_path: string;
  size_bytes: number;
  status: string;
  download_url?: string | null;
  uploaded_at: string;
}

export interface LessonDocumentDetail {
  id: string;
  filename: string;
  status: string;
  uploadedAt: string;
  pageCount?: number | null;
  preview?: string | null;
}

export interface DocumentListItem {
  id: string;
  filename: string;
  status: string;
  uploadedAt: string;
}

export interface SummaryResponse {
  documentId: string;
  summary: string;
}

export interface FlashcardResponse {
  id: string;
  documentId: string;
  question: string;
  answer: string;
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

export async function uploadAndPrepareLesson(
  file: File,
  title: string
): Promise<{ documentId: string; title: string; filename: string }> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("title", title);

  try {
    // 1. Upload PDF to Supabase Storage via /pdf_upload/upload
    const { data: uploaded } = await apiClient.post<UploadPdfResponse>(
      "/pdf_upload/upload",
      formData
    );

    // 2. Extract / process PDF content
    await apiClient.post(`/documents/${uploaded.id}/process`);

    // 3. Generate summary and flashcards
    await apiClient.post(`/documents/${uploaded.id}/generate`);

    return {
      documentId: uploaded.id,
      title: uploaded.title,
      filename: uploaded.original_filename,
    };
  } catch (error) {
    throw new Error(
      getErrorMessage(error, "Failed to upload and generate the lesson."),
      { cause: error }
    );
  }
}

export async function fetchLessonDocument(
  documentId: string
): Promise<LessonDocumentDetail> {
  try {
    const { data } = await apiClient.get<LessonDocumentDetail>(
      `/documents/${documentId}`
    );
    return data;
  } catch (error) {
    throw new Error(
      getErrorMessage(error, "Unable to load lesson document details."),
      { cause: error }
    );
  }
}

export async function fetchDocuments(): Promise<DocumentListItem[]> {
  try {
    const { data } = await apiClient.get<DocumentListItem[]>("/documents");
    return data;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Failed to load documents."), {
      cause: error,
    });
  }
}

export async function fetchLessonSummary(documentId: string): Promise<string> {
  try {
    const { data } = await apiClient.get<SummaryResponse>(
      `/materials/summary/${documentId}`
    );
    return data.summary;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Failed to load summary."), {
      cause: error,
    });
  }
}

export async function fetchLessonFlashcards(
  documentId: string
): Promise<FlashcardResponse[]> {
  try {
    const { data } = await apiClient.get<FlashcardResponse[]>(
      `/materials/flashcards/${documentId}`
    );
    return data;
  } catch (error) {
    throw new Error(getErrorMessage(error, "Failed to load flashcards."), {
      cause: error,
    });
  }
}