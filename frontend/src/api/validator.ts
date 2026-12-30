import { apiRequest } from "../auth/apiAuthService";

export type FlashcardStatus = "DRAFT" | "APPROVED" | "REJECTED";
export type ValidationState =
  | "NO_FLASHCARDS"
  | "UNVALIDATED"
  | "INSUFFICIENT"
  | "VALIDATED";

export interface ValidatorCitation {
  id: string;
  page_number: number | null;
  source_excerpt: string;
}

export interface ValidatorFlashcard {
  id: string;
  document_id: string;
  question: string;
  answer: string;
  status: FlashcardStatus;
  validated_by: string | null;
  validated_by_name: string | null;
  validated_at: string | null;
  citations: ValidatorCitation[];
}

export interface ValidatorDocumentSummary {
  id: string;
  title: string;
  filename: string;
  status: string;
  page_count: number | null;
  uploaded_at: string;
  student_id: string;
  student_name: string | null;
  student_email: string | null;
  managed_by_validator_id: string | null;
  is_assigned_student: boolean;
  total_flashcards: number;
  approved_count: number;
  rejected_count: number;
  draft_count: number;
  recommended_approved_count: number;
  validation_state: ValidationState;
  policy_warning: string | null;
}

export interface ValidatorDocumentDetail extends ValidatorDocumentSummary {
  summary: string | null;
  summary_citation: ValidatorCitation | null;
  flashcards: ValidatorFlashcard[];
}

export interface ValidatorStudent {
  id: string;
  full_name: string | null;
  email: string | null;
  status: "PENDING" | "ACTIVE" | "SUSPENDED";
  mentorship_status: "PENDING" | "ACTIVE" | "REJECTED" | "REMOVED" | null;
  document_count: number;
  unvalidated_documents_count: number;
}

export interface ValidatorOverview {
  total_documents: number;
  unvalidated_documents: number;
  insufficient_documents: number;
  validated_documents: number;
  pending_flashcards: number;
  approved_flashcards: number;
  rejected_flashcards: number;
  assigned_students: number;
}

export function fetchValidatorOverview(
  signal?: AbortSignal,
): Promise<ValidatorOverview> {
  return apiRequest<ValidatorOverview>("/validator/overview", { signal });
}

export function fetchValidatorDocuments(
  assignedOnly = false,
  signal?: AbortSignal,
): Promise<ValidatorDocumentSummary[]> {
  const query = assignedOnly ? "?assigned_only=true" : "";
  return apiRequest<ValidatorDocumentSummary[]>(
    `/validator/documents${query}`,
    { signal },
  );
}

export function fetchValidatorDocumentDetail(
  documentId: string,
  signal?: AbortSignal,
): Promise<ValidatorDocumentDetail> {
  return apiRequest<ValidatorDocumentDetail>(
    `/validator/documents/${documentId}`,
    { signal },
  );
}

export function validateFlashcardStatus(
  documentId: string,
  flashcardId: string,
  status: "APPROVED" | "REJECTED",
): Promise<ValidatorFlashcard> {
  return apiRequest<ValidatorFlashcard>(
    `/validator/documents/${documentId}/flashcards/${flashcardId}`,
    {
      method: "PATCH",
      body: JSON.stringify({ status }),
    },
  );
}

export interface ValidatorRegenerateResponse {
  document_id: string;
  job_id: string;
  status: string;
}

export function regenerateDocumentFlashcards(
  documentId: string,
): Promise<ValidatorRegenerateResponse> {
  return apiRequest<ValidatorRegenerateResponse>(
    `/validator/documents/${documentId}/regenerate`,
    {
      method: "POST",
    },
  );
}

export function fetchValidatorStudents(
  signal?: AbortSignal,
): Promise<ValidatorStudent[]> {
  return apiRequest<ValidatorStudent[]>("/validator/students", { signal });
}

export function assignStudentToValidator(
  studentId: string,
): Promise<ValidatorStudent> {
  return apiRequest<ValidatorStudent>(
    `/validator/students/${studentId}/assign`,
    {
      method: "POST",
    },
  );
}

export function unassignStudentFromValidator(studentId: string): Promise<void> {
  return apiRequest<void>(`/validator/students/${studentId}/assign`, {
    method: "DELETE",
  });
}
