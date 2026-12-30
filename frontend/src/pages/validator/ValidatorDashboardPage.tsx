import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import {
  assignStudentToValidator,
  fetchValidatorDocuments,
  fetchValidatorOverview,
  fetchValidatorStudents,
  unassignStudentFromValidator,
  type ValidationState,
  type ValidatorDocumentSummary,
  type ValidatorOverview,
  type ValidatorStudent,
} from "../../api/validator";
import { usePageTitle } from "../../hooks/usePageTitle";

const dateFormatter = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
});

function describeValidationState(state: ValidationState): {
  label: string;
  badgeClass: string;
} {
  switch (state) {
    case "UNVALIDATED":
      return {
        label: "Unvalidated (0 approved)",
        badgeClass: "v-badge--danger",
      };
    case "INSUFFICIENT":
      return {
        label: "Below target (< 2x pages)",
        badgeClass: "v-badge--warning",
      };
    case "VALIDATED":
      return { label: "Validated", badgeClass: "v-badge--approved" };
    case "NO_FLASHCARDS":
      return { label: "No flashcards", badgeClass: "v-badge--draft" };
  }
}

export default function ValidatorDashboardPage() {
  usePageTitle("Validator Dashboard – EVIS");

  const [tab, setTab] = useState<"documents" | "students">("documents");
  const [overview, setOverview] = useState<ValidatorOverview | null>(null);
  const [documents, setDocuments] = useState<ValidatorDocumentSummary[]>([]);
  const [students, setStudents] = useState<ValidatorStudent[]>([]);
  const [assignedOnly, setAssignedOnly] = useState(false);
  const [stateFilter, setStateFilter] = useState<"all" | ValidationState>(
    "all",
  );
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyStudentId, setBusyStudentId] = useState<string | null>(null);

  const loadData = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const [ov, docs, studs] = await Promise.all([
          fetchValidatorOverview(signal),
          fetchValidatorDocuments(assignedOnly, signal),
          fetchValidatorStudents(signal),
        ]);
        if (signal?.aborted) return;
        setOverview(ov);
        setDocuments(docs);
        setStudents(studs);
        setError("");
      } catch (err) {
        if (!signal?.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load validator dashboard.",
          );
        }
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [assignedOnly],
  );

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      fetchValidatorOverview(controller.signal),
      fetchValidatorDocuments(assignedOnly, controller.signal),
      fetchValidatorStudents(controller.signal),
    ])
      .then(([ov, docs, studs]) => {
        if (controller.signal.aborted) return;
        setOverview(ov);
        setDocuments(docs);
        setStudents(studs);
        setError("");
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load validator dashboard.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [assignedOnly]);

  function handleRefresh() {
    setLoading(true);
    setError("");
    void loadData();
  }

  async function handleToggleAssign(student: ValidatorStudent) {
    if (busyStudentId) return;
    setBusyStudentId(student.id);
    setError("");
    try {
      const isAssigned = student.mentorship_status === "ACTIVE";
      if (isAssigned) {
        await unassignStudentFromValidator(student.id);
      } else {
        await assignStudentToValidator(student.id);
      }
      await loadData();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to update student assignment.",
      );
    } finally {
      setBusyStudentId(null);
    }
  }

  const query = search.trim().toLowerCase();
  const filteredDocs = documents.filter((doc) => {
    if (stateFilter !== "all" && doc.validation_state !== stateFilter)
      return false;
    if (!query) return true;
    return [
      doc.title,
      doc.filename,
      doc.student_name ?? "",
      doc.student_email ?? "",
    ]
      .join(" ")
      .toLowerCase()
      .includes(query);
  });

  const filteredStudents = students.filter((student) => {
    if (!query) return true;
    return [student.full_name ?? "", student.email ?? ""]
      .join(" ")
      .toLowerCase()
      .includes(query);
  });

  return (
    <div>
      <div className="v-header">
        <div>
          <h1>Validation Workspace</h1>
          <p className="v-subtitle">
            Review AI-generated flashcards against source citations so students
            study verified material.
          </p>
        </div>
        <button
          type="button"
          className="v-btn"
          disabled={loading}
          onClick={handleRefresh}
        >
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      {overview && (
        <div className="v-kpi-grid">
          <div className="v-kpi-card">
            <div className="v-kpi-card__label">Documents</div>
            <div className="v-kpi-card__value">{overview.total_documents}</div>
            <div className="v-kpi-card__hint">
              {overview.validated_documents} meeting 2x/page target
            </div>
          </div>
          <div className="v-kpi-card">
            <div className="v-kpi-card__label">Unvalidated Docs</div>
            <div className="v-kpi-card__value">
              {overview.unvalidated_documents}
            </div>
            <div className="v-kpi-card__hint">
              0 approved · {overview.insufficient_documents} below target
            </div>
          </div>
          <div className="v-kpi-card">
            <div className="v-kpi-card__label">Flashcards Pending</div>
            <div className="v-kpi-card__value">
              {overview.pending_flashcards}
            </div>
            <div className="v-kpi-card__hint">
              {overview.approved_flashcards} approved ·{" "}
              {overview.rejected_flashcards} rejected
            </div>
          </div>
          <div className="v-kpi-card">
            <div className="v-kpi-card__label">Assigned Students</div>
            <div className="v-kpi-card__value">
              {overview.assigned_students}
            </div>
            <div className="v-kpi-card__hint">Active mentorship links</div>
          </div>
        </div>
      )}

      {error && (
        <div className="v-alert v-alert--error" role="alert">
          {error}
        </div>
      )}

      <div className="v-tabs" role="tablist" aria-label="Validator sections">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "documents"}
          className={`v-tab${tab === "documents" ? " is-active" : ""}`}
          onClick={() => setTab("documents")}
        >
          Documents ({documents.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "students"}
          className={`v-tab${tab === "students" ? " is-active" : ""}`}
          onClick={() => setTab("students")}
        >
          Students ({students.length})
        </button>
      </div>

      {tab === "documents" ? (
        <div className="v-card">
          <div className="v-toolbar">
            <div className="v-toolbar__filters">
              <input
                type="search"
                className="v-input"
                placeholder="Search documents or students…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <select
                className="v-select"
                aria-label="Filter by validation state"
                value={stateFilter}
                onChange={(e) =>
                  setStateFilter(e.target.value as "all" | ValidationState)
                }
              >
                <option value="all">All validation states</option>
                <option value="UNVALIDATED">Unvalidated (0 approved)</option>
                <option value="INSUFFICIENT">
                  Below target (&lt; 2x pages)
                </option>
                <option value="VALIDATED">Validated</option>
                <option value="NO_FLASHCARDS">No flashcards</option>
              </select>
              <label className="v-checkbox">
                <input
                  type="checkbox"
                  checked={assignedOnly}
                  onChange={(e) => setAssignedOnly(e.target.checked)}
                />
                Assigned students only
              </label>
            </div>
          </div>

          {loading ? (
            <div className="v-empty">Loading documents…</div>
          ) : filteredDocs.length === 0 ? (
            <div className="v-empty">
              No documents match the current filters.
            </div>
          ) : (
            <div className="v-table-wrap">
              <table className="v-table">
                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Student</th>
                    <th>Pages</th>
                    <th>Validation Progress</th>
                    <th>Status</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {filteredDocs.map((doc) => {
                    const total = doc.total_flashcards;
                    const pct =
                      total > 0
                        ? Math.min(
                            100,
                            Math.round((doc.approved_count / total) * 100),
                          )
                        : 0;
                    const badge = describeValidationState(doc.validation_state);

                    return (
                      <tr key={doc.id}>
                        <td>
                          <div className="v-doc-title">{doc.title}</div>
                          <div className="v-doc-sub">
                            {doc.filename} ·{" "}
                            {dateFormatter.format(new Date(doc.uploaded_at))}
                          </div>
                        </td>
                        <td>
                          <div>{doc.student_name ?? "Student"}</div>
                          <div className="v-doc-sub">
                            {doc.student_email ?? doc.student_id}
                            {doc.is_assigned_student ? " · Assigned" : ""}
                          </div>
                        </td>
                        <td>{doc.page_count ?? "—"}</td>
                        <td>
                          <div className="v-progress">
                            <div className="v-progress__bar">
                              <div
                                className={`v-progress__fill${total > 0 && doc.approved_count >= total ? " is-complete" : ""}`}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                            <div className="v-progress__meta">
                              <span>
                                <strong>{doc.approved_count}</strong>
                                {total > 0 ? ` / ${total}` : ""} approved
                              </span>
                              <span>· {doc.draft_count} pending</span>
                              <span>· {doc.rejected_count} rejected</span>
                            </div>
                          </div>
                        </td>
                        <td>
                          <span className={`v-badge ${badge.badgeClass}`}>
                            {badge.label}
                          </span>
                        </td>
                        <td>
                          <Link
                            to={`/validator/documents/${doc.id}`}
                            className="v-btn v-btn--primary v-btn--sm"
                          >
                            Review
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : (
        <div className="v-card">
          <div className="v-toolbar">
            <div className="v-toolbar__filters">
              <input
                type="search"
                className="v-input"
                placeholder="Search students by name or email…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </div>

          {loading ? (
            <div className="v-empty">Loading students…</div>
          ) : filteredStudents.length === 0 ? (
            <div className="v-empty">No student accounts found.</div>
          ) : (
            <div className="v-table-wrap">
              <table className="v-table">
                <thead>
                  <tr>
                    <th>Student</th>
                    <th>Account</th>
                    <th>Documents</th>
                    <th>Needs Review</th>
                    <th>Assignment</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {filteredStudents.map((student) => {
                    const isAssigned = student.mentorship_status === "ACTIVE";
                    return (
                      <tr key={student.id}>
                        <td>
                          <div className="v-doc-title">
                            {student.full_name ?? "Student"}
                          </div>
                          <div className="v-doc-sub">
                            {student.email ?? student.id}
                          </div>
                        </td>
                        <td>
                          <span
                            className={`v-badge ${
                              student.status === "ACTIVE"
                                ? "v-badge--approved"
                                : "v-badge--draft"
                            }`}
                          >
                            {student.status}
                          </span>
                        </td>
                        <td>{student.document_count}</td>
                        <td>{student.unvalidated_documents_count}</td>
                        <td>
                          <span
                            className={`v-badge ${isAssigned ? "v-badge--info" : "v-badge--draft"}`}
                          >
                            {isAssigned ? "Assigned to you" : "Not assigned"}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className={`v-btn v-btn--sm${isAssigned ? "" : " v-btn--primary"}`}
                            disabled={busyStudentId === student.id}
                            onClick={() => void handleToggleAssign(student)}
                          >
                            {busyStudentId === student.id
                              ? "Updating…"
                              : isAssigned
                                ? "Unassign"
                                : "Assign student"}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
