import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import {
  fetchValidatorDocumentDetail,
  regenerateDocumentFlashcards,
  validateFlashcardStatus,
  type FlashcardStatus,
  type ValidatorDocumentDetail,
  type ValidatorFlashcard,
} from "../../api/validator";
import { usePageTitle } from "../../hooks/usePageTitle";

const dateTimeFormatter = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

function statusBadge(status: FlashcardStatus): {
  label: string;
  className: string;
} {
  switch (status) {
    case "APPROVED":
      return { label: "Approved", className: "v-badge--approved" };
    case "REJECTED":
      return { label: "Rejected", className: "v-badge--rejected" };
    case "DRAFT":
      return { label: "Unvalidated yet", className: "v-badge--draft" };
  }
}

function computeLocalPolicy(flashcards: ValidatorFlashcard[]): {
  approved: number;
  rejected: number;
  draft: number;
  total: number;
  alertClass: string;
  message: string;
} {
  const approved = flashcards.filter((c) => c.status === "APPROVED").length;
  const rejected = flashcards.filter((c) => c.status === "REJECTED").length;
  const draft = flashcards.filter((c) => c.status === "DRAFT").length;
  const total = flashcards.length;

  if (total === 0) {
    return {
      approved,
      rejected,
      draft,
      total,
      alertClass: "v-alert--warning",
      message: "No flashcards have been generated for this document yet.",
    };
  }
  if (approved === 0) {
    return {
      approved,
      rejected,
      draft,
      total,
      alertClass: "v-alert--warning",
      message:
        "0 flashcards approved yet. Students currently see a warning that they will be tested with unvalidated flashcards.",
    };
  }
  if (approved < total) {
    return {
      approved,
      rejected,
      draft,
      total,
      alertClass: draft > 0 ? "v-alert--info" : "v-alert--warning",
      message:
        draft > 0
          ? `${approved} of ${total} flashcards approved (${draft} still awaiting review).`
          : `${approved} of ${total} flashcards approved (${rejected} rejected).`,
    };
  }
  return {
    approved,
    rejected,
    draft,
    total,
    alertClass: "v-alert--success",
    message: `All ${total} flashcards are approved.`,
  };
}

export default function ValidatorDocumentPage() {
  const { documentId = "" } = useParams<{ documentId: string }>();

  const [detail, setDetail] = useState<ValidatorDocumentDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<"ALL" | FlashcardStatus>("ALL");
  const [search, setSearch] = useState("");
  const [updatingCardId, setUpdatingCardId] = useState<string | null>(null);
  const [requestingRegen, setRequestingRegen] = useState(false);
  const [regeneratedBanner, setRegeneratedBanner] = useState(false);

  usePageTitle(
    detail
      ? `Review: ${detail.title} – EVIS Validator`
      : "Review Document – EVIS",
  );

  const isRegenerating =
    detail?.status === "QUEUED" || detail?.status === "PROCESSING";

  const loadDetail = useCallback(
    async (signal?: AbortSignal) => {
      if (!documentId) return;
      try {
        const data = await fetchValidatorDocumentDetail(documentId, signal);
        if (!signal?.aborted) {
          setDetail(data);
          setError("");
        }
      } catch (err) {
        if (!signal?.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load document details.",
          );
        }
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [documentId],
  );

  useEffect(() => {
    if (!documentId) return;
    const controller = new AbortController();
    void fetchValidatorDocumentDetail(documentId, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setDetail(data);
          setError("");
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load document details.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [documentId]);

  useEffect(() => {
    if (!documentId || !isRegenerating) return;
    const controller = new AbortController();
    const timer = window.setInterval(() => {
      void fetchValidatorDocumentDetail(documentId, controller.signal)
        .then((data) => {
          if (controller.signal.aborted) return;
          setDetail(data);
          if (data.status === "COMPLETED") {
            setRegeneratedBanner(true);
            setFilter("ALL");
          } else if (data.status === "FAILED") {
            setError("AI flashcard regeneration failed for this document.");
          }
        })
        .catch(() => {
          // Keep polling on transient errors
        });
    }, 2500);

    return () => {
      window.clearInterval(timer);
      controller.abort();
    };
  }, [documentId, isRegenerating]);

  async function handleRegenerate() {
    if (!detail || requestingRegen || isRegenerating) return;
    setRequestingRegen(true);
    setError("");
    setRegeneratedBanner(false);
    try {
      await regenerateDocumentFlashcards(detail.id);
      setDetail((prev) => (prev ? { ...prev, status: "QUEUED" } : prev));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to start AI regeneration.",
      );
    } finally {
      setRequestingRegen(false);
    }
  }

  function handleRefresh() {
    setLoading(true);
    setError("");
    void loadDetail();
  }

  async function handleValidate(
    card: ValidatorFlashcard,
    nextStatus: "APPROVED" | "REJECTED",
  ) {
    if (
      !detail ||
      updatingCardId ||
      isRegenerating ||
      card.status === nextStatus
    )
      return;
    setUpdatingCardId(card.id);
    setError("");
    setRegeneratedBanner(false);
    try {
      const updated = await validateFlashcardStatus(
        detail.id,
        card.id,
        nextStatus,
      );
      setDetail((prev) => {
        if (!prev) return prev;
        const nextFlashcards = prev.flashcards.map((fc) =>
          fc.id === card.id
            ? {
                ...fc,
                status: updated.status,
                validated_by: updated.validated_by,
                validated_at: updated.validated_at,
              }
            : fc,
        );
        return {
          ...prev,
          flashcards: nextFlashcards,
        };
      });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to save validation status.",
      );
    } finally {
      setUpdatingCardId(null);
    }
  }

  if (loading) {
    return (
      <div>
        <Link to="/validator" className="v-breadcrumb">
          ← Back to Documents
        </Link>
        <div className="v-panel">Loading document and flashcards…</div>
      </div>
    );
  }

  if (!detail) {
    return (
      <div>
        <Link to="/validator" className="v-breadcrumb">
          ← Back to Documents
        </Link>
        <div className="v-alert v-alert--error" role="alert">
          {error || "Document not found."}
        </div>
      </div>
    );
  }

  const policy = computeLocalPolicy(detail.flashcards);
  const canRegenerate =
    detail.flashcards.length > 0 &&
    policy.rejected * 2 > detail.flashcards.length;
  const query = search.trim().toLowerCase();
  const visibleFlashcards = detail.flashcards.filter((card) => {
    if (filter !== "ALL" && card.status !== filter) return false;
    if (!query) return true;
    return `${card.question} ${card.answer}`.toLowerCase().includes(query);
  });

  return (
    <div>
      <Link to="/validator" className="v-breadcrumb">
        ← Back to Documents
      </Link>

      <div className="v-header">
        <div>
          <h1>{detail.title}</h1>
          <p className="v-subtitle">
            {detail.filename} · {detail.page_count ?? "—"} pages · Student:{" "}
            {detail.student_name ?? detail.student_email ?? detail.student_id} ·
            Uploaded {dateTimeFormatter.format(new Date(detail.uploaded_at))}
          </p>
        </div>
        <button type="button" className="v-btn" onClick={handleRefresh}>
          Refresh
        </button>
      </div>

      {error && (
        <div className="v-alert v-alert--error" role="alert">
          {error}
        </div>
      )}

      {canRegenerate && !isRegenerating && (
        <div className="v-alert v-alert--warning v-regen-banner" role="status">
          <div>
            <strong>
              More than 50% of flashcards are rejected ({policy.rejected} of{" "}
              {detail.flashcards.length}).
            </strong>{" "}
            {policy.approved > 0
              ? `Regenerate the non-approved flashcards with AI — your ${policy.approved} approved card${policy.approved === 1 ? "" : "s"} will be kept.`
              : "Regenerate a fresh set of flashcards with AI and reset their status to Unvalidated."}
          </div>
          <button
            type="button"
            className="v-btn v-btn--primary"
            disabled={requestingRegen}
            onClick={() => void handleRegenerate()}
          >
            {requestingRegen ? "Starting…" : "Regenerate flashcards with AI"}
          </button>
        </div>
      )}

      {regeneratedBanner && !isRegenerating && (
        <div className="v-alert v-alert--success" role="status">
          AI finished regenerating the flashcards. Approved cards were kept, and
          the new cards are marked as Unvalidated for review.
        </div>
      )}

      <div className={`v-alert ${policy.alertClass}`} role="status">
        {policy.message}
      </div>

      <div className="v-workspace">
        <aside>
          <div className="v-panel">
            <h2>Validation Progress</h2>
            <div className="v-progress" style={{ marginBottom: "12px" }}>
              <div className="v-progress__bar">
                <div
                  className={`v-progress__fill${
                    policy.total > 0 && policy.approved >= policy.total
                      ? " is-complete"
                      : ""
                  }`}
                  style={{
                    width: `${
                      policy.total > 0
                        ? Math.min(
                            100,
                            Math.round((policy.approved / policy.total) * 100),
                          )
                        : 0
                    }%`,
                  }}
                />
              </div>
              <div className="v-progress__meta">
                <span>
                  <strong>{policy.approved}</strong>
                  {policy.total > 0 ? ` / ${policy.total}` : ""} approved
                </span>
              </div>
            </div>
            <div className="v-pill-group">
              <span className="v-badge v-badge--approved">
                {policy.approved} Approved
              </span>
              <span className="v-badge v-badge--rejected">
                {policy.rejected} Rejected
              </span>
              <span className="v-badge v-badge--draft">
                {policy.draft} Unvalidated
              </span>
            </div>
            {detail.flashcards.length > 0 && (
              <p
                className="v-subtitle"
                style={{ marginTop: "10px", fontSize: "12px" }}
              >
                {Math.round((policy.rejected / detail.flashcards.length) * 100)}
                % rejected · regeneration enabled above 50%
              </p>
            )}
          </div>

          <div className="v-panel">
            <h2>Filter Flashcards</h2>
            <input
              type="search"
              className="v-input"
              style={{ width: "100%", minWidth: 0, marginBottom: "10px" }}
              placeholder="Search question or answer…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <div className="v-pill-group">
              {(
                [
                  ["ALL", `All (${detail.flashcards.length})`],
                  ["DRAFT", `Unvalidated (${policy.draft})`],
                  ["APPROVED", `Approved (${policy.approved})`],
                  ["REJECTED", `Rejected (${policy.rejected})`],
                ] as const
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={`v-pill${filter === value ? " is-active" : ""}`}
                  onClick={() => setFilter(value)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="v-panel">
            <h2>Document Summary</h2>
            {detail.summary ? (
              <>
                <p className="v-summary-text">{detail.summary}</p>
                {detail.summary_citation && (
                  <div className="v-citation">
                    <strong>
                      Page {detail.summary_citation.page_number ?? "—"}:
                    </strong>{" "}
                    {detail.summary_citation.source_excerpt}
                  </div>
                )}
              </>
            ) : (
              <p className="v-subtitle">
                No summary available for this document yet.
              </p>
            )}
          </div>
        </aside>

        <section aria-label="Flashcards to validate">
          {isRegenerating ? (
            <div
              className="v-panel v-loading-panel"
              role="status"
              aria-live="polite"
            >
              <div className="v-spinner" aria-hidden="true" />
              <div className="v-loading-panel__title">
                Regenerating flashcards with AI…
              </div>
              <p className="v-loading-panel__hint">
                {policy.approved > 0
                  ? `Keeping your ${policy.approved} approved flashcard${policy.approved === 1 ? "" : "s"} and generating fresh replacements for the rest. This page will update automatically when ready.`
                  : "Generating a new set of flashcards and resetting their status to Unvalidated. This page will update automatically when ready."}
              </p>
            </div>
          ) : visibleFlashcards.length === 0 ? (
            <div className="v-panel v-empty">
              No flashcards match the selected filter.
            </div>
          ) : (
            <div className="v-flashcard-list">
              {visibleFlashcards.map((card, index) => {
                const badge = statusBadge(card.status);
                const isUpdating = updatingCardId === card.id;
                const cardModifier =
                  card.status === "APPROVED"
                    ? "v-flashcard--approved"
                    : card.status === "REJECTED"
                      ? "v-flashcard--rejected"
                      : "v-flashcard--draft";

                return (
                  <article
                    key={card.id}
                    className={`v-flashcard ${cardModifier}`}
                  >
                    <div className="v-flashcard__head">
                      <span className="v-flashcard__num">
                        Flashcard #{index + 1}
                      </span>
                      <span className={`v-badge ${badge.className}`}>
                        {badge.label}
                      </span>
                    </div>

                    <div className="v-flashcard__qa">
                      <div>
                        <div className="v-qa-label">Question</div>
                        <div className="v-qa-question">{card.question}</div>
                      </div>
                      <div>
                        <div className="v-qa-label">Answer</div>
                        <div className="v-qa-answer">{card.answer}</div>
                      </div>
                    </div>

                    {card.citations.length > 0 && (
                      <div>
                        {card.citations.map((citation) => (
                          <div key={citation.id} className="v-citation">
                            <strong>
                              Source
                              {citation.page_number
                                ? ` (Page ${citation.page_number})`
                                : ""}
                              :
                            </strong>{" "}
                            {citation.source_excerpt}
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="v-flashcard__footer">
                      <div className="v-flashcard__meta">
                        {card.validated_at
                          ? `Last reviewed ${dateTimeFormatter.format(new Date(card.validated_at))}`
                          : "Awaiting validator review"}
                      </div>
                      <div className="v-flashcard__actions">
                        <button
                          type="button"
                          className={`v-btn v-btn--approve${card.status === "APPROVED" ? " is-active" : ""}`}
                          disabled={
                            isUpdating ||
                            isRegenerating ||
                            card.status === "APPROVED"
                          }
                          onClick={() => void handleValidate(card, "APPROVED")}
                        >
                          {card.status === "APPROVED" ? "Approved" : "Approve"}
                        </button>
                        <button
                          type="button"
                          className={`v-btn v-btn--reject${card.status === "REJECTED" ? " is-active" : ""}`}
                          disabled={
                            isUpdating ||
                            isRegenerating ||
                            card.status === "REJECTED"
                          }
                          onClick={() => void handleValidate(card, "REJECTED")}
                        >
                          {card.status === "REJECTED" ? "Rejected" : "Reject"}
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
