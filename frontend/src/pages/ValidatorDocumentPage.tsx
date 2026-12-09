import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import {
  fetchValidatorDocumentDetail,
  validateFlashcardStatus,
  type FlashcardStatus,
  type ValidatorDocumentDetail,
  type ValidatorFlashcard,
} from '../api/validator'
import { usePageTitle } from '../hooks/usePageTitle'

const dateTimeFormatter = new Intl.DateTimeFormat(undefined, {
  dateStyle: 'medium',
  timeStyle: 'short',
})

function statusBadge(status: FlashcardStatus): { label: string; className: string } {
  switch (status) {
    case 'APPROVED':
      return { label: 'Approved', className: 'v-badge--approved' }
    case 'REJECTED':
      return { label: 'Rejected', className: 'v-badge--rejected' }
    case 'DRAFT':
      return { label: 'Unvalidated yet', className: 'v-badge--draft' }
  }
}

function computeLocalPolicy(
  flashcards: ValidatorFlashcard[],
  pageCount: number | null,
): {
  approved: number
  rejected: number
  draft: number
  recommended: number
  alertClass: string
  message: string
} {
  const approved = flashcards.filter((c) => c.status === 'APPROVED').length
  const rejected = flashcards.filter((c) => c.status === 'REJECTED').length
  const draft = flashcards.filter((c) => c.status === 'DRAFT').length
  const recommended = (pageCount ?? 0) * 2

  if (flashcards.length === 0) {
    return {
      approved,
      rejected,
      draft,
      recommended,
      alertClass: 'v-alert--warning',
      message: 'No flashcards have been generated for this document yet.',
    }
  }
  if (approved === 0) {
    return {
      approved,
      rejected,
      draft,
      recommended,
      alertClass: 'v-alert--warning',
      message:
        '0 positively validated flashcards. Students currently see a warning that they will be tested with unvalidated flashcards.',
    }
  }
  if (pageCount != null && approved < recommended) {
    return {
      approved,
      rejected,
      draft,
      recommended,
      alertClass: 'v-alert--warning',
      message: `${approved} of ${recommended} recommended flashcards validated (2 per page for ${pageCount} pages). Students currently see an insufficient-validation warning.`,
    }
  }
  return {
    approved,
    rejected,
    draft,
    recommended,
    alertClass: 'v-alert--success',
    message: `Validation target met (${approved}${recommended > 0 ? ` / ${recommended}` : ''} approved). Students are tested only with validated flashcards and see no warnings.`,
  }
}

export default function ValidatorDocumentPage() {
  const { documentId = '' } = useParams<{ documentId: string }>()

  const [detail, setDetail] = useState<ValidatorDocumentDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState<'ALL' | FlashcardStatus>('ALL')
  const [search, setSearch] = useState('')
  const [updatingCardId, setUpdatingCardId] = useState<string | null>(null)

  usePageTitle(detail ? `Review: ${detail.title} – EVIS Validator` : 'Review Document – EVIS')

  const loadDetail = useCallback(
    async (signal?: AbortSignal) => {
      if (!documentId) return
      try {
        const data = await fetchValidatorDocumentDetail(documentId, signal)
        if (!signal?.aborted) {
          setDetail(data)
          setError('')
        }
      } catch (err) {
        if (!signal?.aborted) {
          setError(err instanceof Error ? err.message : 'Unable to load document details.')
        }
      } finally {
        if (!signal?.aborted) setLoading(false)
      }
    },
    [documentId],
  )

  useEffect(() => {
    if (!documentId) return
    const controller = new AbortController()
    void fetchValidatorDocumentDetail(documentId, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setDetail(data)
          setError('')
        }
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : 'Unable to load document details.')
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [documentId])

  function handleRefresh() {
    setLoading(true)
    setError('')
    void loadDetail()
  }

  async function handleValidate(card: ValidatorFlashcard, nextStatus: 'APPROVED' | 'REJECTED') {
    if (!detail || updatingCardId || card.status === nextStatus) return
    setUpdatingCardId(card.id)
    setError('')
    try {
      const updated = await validateFlashcardStatus(detail.id, card.id, nextStatus)
      setDetail((prev) => {
        if (!prev) return prev
        const nextFlashcards = prev.flashcards.map((fc) =>
          fc.id === card.id
            ? {
                ...fc,
                status: updated.status,
                validated_by: updated.validated_by,
                validated_at: updated.validated_at,
              }
            : fc,
        )
        return {
          ...prev,
          flashcards: nextFlashcards,
        }
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save validation status.')
    } finally {
      setUpdatingCardId(null)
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
    )
  }

  if (!detail) {
    return (
      <div>
        <Link to="/validator" className="v-breadcrumb">
          ← Back to Documents
        </Link>
        <div className="v-alert v-alert--error" role="alert">
          {error || 'Document not found.'}
        </div>
      </div>
    )
  }

  const policy = computeLocalPolicy(detail.flashcards, detail.page_count)
  const query = search.trim().toLowerCase()
  const visibleFlashcards = detail.flashcards.filter((card) => {
    if (filter !== 'ALL' && card.status !== filter) return false
    if (!query) return true
    return `${card.question} ${card.answer}`.toLowerCase().includes(query)
  })

  return (
    <div>
      <Link to="/validator" className="v-breadcrumb">
        ← Back to Documents
      </Link>

      <div className="v-header">
        <div>
          <h1>{detail.title}</h1>
          <p className="v-subtitle">
            {detail.filename} · {detail.page_count ?? '—'} pages · Student:{' '}
            {detail.student_name ?? detail.student_email ?? detail.student_id} · Uploaded{' '}
            {dateTimeFormatter.format(new Date(detail.uploaded_at))}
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

      <div className={`v-alert ${policy.alertClass}`} role="status">
        {policy.message}
      </div>

      <div className="v-workspace">
        <aside>
          <div className="v-panel">
            <h2>Validation Progress</h2>
            <div className="v-progress" style={{ marginBottom: '12px' }}>
              <div className="v-progress__bar">
                <div
                  className={`v-progress__fill${
                    policy.recommended > 0 && policy.approved >= policy.recommended
                      ? ' is-complete'
                      : ''
                  }`}
                  style={{
                    width: `${
                      policy.recommended > 0
                        ? Math.min(100, Math.round((policy.approved / policy.recommended) * 100))
                        : policy.approved > 0
                          ? 100
                          : 0
                    }%`,
                  }}
                />
              </div>
              <div className="v-progress__meta">
                <span>
                  <strong>{policy.approved}</strong>
                  {policy.recommended > 0 ? ` / ${policy.recommended}` : ''} approved
                </span>
              </div>
            </div>
            <div className="v-pill-group">
              <span className="v-badge v-badge--approved">{policy.approved} Approved</span>
              <span className="v-badge v-badge--rejected">{policy.rejected} Rejected</span>
              <span className="v-badge v-badge--draft">{policy.draft} Unvalidated</span>
            </div>
          </div>

          <div className="v-panel">
            <h2>Filter Flashcards</h2>
            <input
              type="search"
              className="v-input"
              style={{ width: '100%', minWidth: 0, marginBottom: '10px' }}
              placeholder="Search question or answer…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <div className="v-pill-group">
              {(
                [
                  ['ALL', `All (${detail.flashcards.length})`],
                  ['DRAFT', `Unvalidated (${policy.draft})`],
                  ['APPROVED', `Approved (${policy.approved})`],
                  ['REJECTED', `Rejected (${policy.rejected})`],
                ] as const
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={`v-pill${filter === value ? ' is-active' : ''}`}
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
                    <strong>Page {detail.summary_citation.page_number ?? '—'}:</strong>{' '}
                    {detail.summary_citation.source_excerpt}
                  </div>
                )}
              </>
            ) : (
              <p className="v-subtitle">No summary available for this document yet.</p>
            )}
          </div>
        </aside>

        <section aria-label="Flashcards to validate">
          {visibleFlashcards.length === 0 ? (
            <div className="v-panel v-empty">
              No flashcards match the selected filter.
            </div>
          ) : (
            <div className="v-flashcard-list">
              {visibleFlashcards.map((card, index) => {
                const badge = statusBadge(card.status)
                const isUpdating = updatingCardId === card.id
                const cardModifier =
                  card.status === 'APPROVED'
                    ? 'v-flashcard--approved'
                    : card.status === 'REJECTED'
                      ? 'v-flashcard--rejected'
                      : 'v-flashcard--draft'

                return (
                  <article key={card.id} className={`v-flashcard ${cardModifier}`}>
                    <div className="v-flashcard__head">
                      <span className="v-flashcard__num">Flashcard #{index + 1}</span>
                      <span className={`v-badge ${badge.className}`}>{badge.label}</span>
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
                              Source{citation.page_number ? ` (Page ${citation.page_number})` : ''}:
                            </strong>{' '}
                            {citation.source_excerpt}
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="v-flashcard__footer">
                      <div className="v-flashcard__meta">
                        {card.validated_at
                          ? `Last reviewed ${dateTimeFormatter.format(new Date(card.validated_at))}`
                          : 'Awaiting validator review'}
                      </div>
                      <div className="v-flashcard__actions">
                        <button
                          type="button"
                          className={`v-btn v-btn--approve${card.status === 'APPROVED' ? ' is-active' : ''}`}
                          disabled={isUpdating || card.status === 'APPROVED'}
                          onClick={() => void handleValidate(card, 'APPROVED')}
                        >
                          {card.status === 'APPROVED' ? 'Approved' : 'Approve'}
                        </button>
                        <button
                          type="button"
                          className={`v-btn v-btn--reject${card.status === 'REJECTED' ? ' is-active' : ''}`}
                          disabled={isUpdating || card.status === 'REJECTED'}
                          onClick={() => void handleValidate(card, 'REJECTED')}
                        >
                          {card.status === 'REJECTED' ? 'Rejected' : 'Reject'}
                        </button>
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
