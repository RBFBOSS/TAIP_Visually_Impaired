import { useEffect, useState } from "react";
import {
  fetchDocumentFileUrl,
  fetchLessonDocument,
  fetchLessonFlashcards,
  fetchLessonSummary,
  type FlashcardResponse,
} from "../api/lessons";

const POLL_INTERVAL_MS = 1500;
const MAX_POLL_ATTEMPTS = 40;

function stripPdfExtension(filename: string): string {
  return filename.replace(/\.pdf$/i, "");
}

function sleep(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = window.setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

async function resolveFileUrl(
  docFileUrl: string | null | undefined,
  documentId: string,
  signal: AbortSignal,
): Promise<string | null> {
  if (docFileUrl) {
    return docFileUrl;
  }
  try {
    return await fetchDocumentFileUrl(documentId, signal);
  } catch {
    return null;
  }
}

export function useLessonData(documentId: string | undefined) {
  const [title, setTitle] = useState("");
  const [filename, setFilename] = useState("");
  const [summaryText, setSummaryText] = useState<string | null>(null);
  const [flashcards, setFlashcards] = useState<FlashcardResponse[]>([]);
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const [extractedText, setExtractedText] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [statusMessage, setStatusMessage] = useState("Loading lesson…");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;

    async function load() {
      if (!documentId) {
        if (!signal.aborted) {
          setTitle("");
          setFilename("");
          setSummaryText(null);
          setFlashcards([]);
          setFileUrl(null);
          setExtractedText(null);
          setErrorMsg("Missing lesson identifier.");
          setLoading(false);
        }
        return;
      }

      if (!signal.aborted) {
        setLoading(true);
        setStatusMessage("Loading lesson…");
        setErrorMsg(null);
      }

      try {
        let doc = await fetchLessonDocument(documentId, signal);
        if (signal.aborted) return;

        setFilename(doc.filename);
        setTitle(stripPdfExtension(doc.filename) || doc.filename);
        setExtractedText(doc.text ?? null);

        let currentFileUrl = await resolveFileUrl(
          doc.file_url,
          documentId,
          signal,
        );
        if (signal.aborted) return;
        setFileUrl(currentFileUrl);

        let attempts = 0;
        while (
          doc.status !== "COMPLETED" &&
          doc.status !== "FAILED" &&
          attempts < MAX_POLL_ATTEMPTS
        ) {
          setStatusMessage("Generating summary and flashcards. Please wait…");
          await sleep(POLL_INTERVAL_MS, signal);
          if (signal.aborted) return;
          attempts += 1;
          doc = await fetchLessonDocument(documentId, signal);
          if (signal.aborted) return;
          setExtractedText(doc.text ?? null);
          if (!currentFileUrl) {
            currentFileUrl = await resolveFileUrl(
              doc.file_url,
              documentId,
              signal,
            );
            if (signal.aborted) return;
            setFileUrl(currentFileUrl);
          }
        }

        if (doc.status === "FAILED") {
          setErrorMsg(
            doc.error_message ||
              "Processing failed for this document. Please try uploading it again.",
          );
          setLoading(false);
          return;
        }

        if (doc.status !== "COMPLETED") {
          setErrorMsg(
            "Study material generation is taking longer than expected. Please try again.",
          );
          setLoading(false);
          return;
        }

        if (!currentFileUrl) {
          currentFileUrl = await resolveFileUrl(
            doc.file_url,
            documentId,
            signal,
          );
          if (signal.aborted) return;
          setFileUrl(currentFileUrl);
        }

        setStatusMessage("Loading summary and flashcards…");
        const [summaryResult, flashcardsResult] = await Promise.allSettled([
          fetchLessonSummary(documentId, signal),
          fetchLessonFlashcards(documentId, signal),
        ]);
        if (signal.aborted) return;

        setSummaryText(
          summaryResult.status === "fulfilled" ? summaryResult.value : null,
        );
        setFlashcards(
          flashcardsResult.status === "fulfilled" ? flashcardsResult.value : [],
        );
        setLoading(false);
      } catch (err) {
        if (signal.aborted) return;
        setErrorMsg(
          err instanceof Error ? err.message : "Failed to load the lesson.",
        );
        setLoading(false);
      }
    }

    void load();
    return () => controller.abort();
  }, [documentId]);

  return {
    title,
    filename,
    summaryText,
    flashcards,
    fileUrl,
    extractedText,
    loading,
    statusMessage,
    errorMsg,
  };
}
