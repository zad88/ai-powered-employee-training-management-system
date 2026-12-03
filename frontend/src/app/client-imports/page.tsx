"use client";

import { ChangeEvent, useCallback, useEffect, useState } from "react";
import { authenticatedFetch } from "../../lib/api";
import { useAuth } from "../../components/auth-provider";

type ImportBatch = {
  id: number;
  entity_type: string;
  file_name: string | null;
  status: string;
  total_rows: number;
  created_at: string;
};

type StagingRow = {
  id: number;
  import_batch_id: number;
  worksheet: string;
  row_number: number;
  raw_payload: Record<string, unknown>;
  normalized_payload: Record<string, unknown> | null;
  validation_issues: Array<{ code?: string; message?: string }> | null;
  row_classification: string;
  review_status: string;
};

type ReconciliationRow = {
  row_id: number;
  source_row: number;
  review_status: string;
  source_course: Record<string, unknown>;
  candidate_courses: Array<{
    course_id: number;
    course_title: string;
    duration_hours: number;
    cost: number | null;
    currency: string | null;
    source_workbook: string | null;
    source_worksheet: string | null;
    source_row: number | null;
  }>;
  validation_issues: Array<{ code?: string; message?: string }>;
};

const WORKBOOKS = [
  { value: "skill_matrix", label: "Skill Matrix — competency definitions" },
  { value: "managers_only", label: "Managers Only — primary source" },
  { value: "all_staff", label: "All Staff — secondary course catalogue" },
];

export default function ClientImportsPage() {
  const { activeMembership } = useAuth();
  const canManage = ["Training Manager", "Director"].includes(activeMembership?.role ?? "");
  const [kind, setKind] = useState("skill_matrix");
  const [file, setFile] = useState<File | null>(null);
  const [sheet, setSheet] = useState("");
  const [availableSheets, setAvailableSheets] = useState<string[]>([]);
  const [batches, setBatches] = useState<ImportBatch[]>([]);
  const [selectedBatchId, setSelectedBatchId] = useState<number | null>(null);
  const [rows, setRows] = useState<StagingRow[]>([]);
  const [reconciliationRows, setReconciliationRows] = useState<ReconciliationRow[]>([]);
  const [selectedRowId, setSelectedRowId] = useState<number | null>(null);
  const [editor, setEditor] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadBatches = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const response = await authenticatedFetch("/api/client-imports/batches", { cache: "no-store" });
      if (!response.ok) throw new Error(await response.text() || "Unable to load imports.");
      const data = await response.json();
      const next = Array.isArray(data) ? data as ImportBatch[] : [];
      setBatches(next);
      if (selectedBatchId === null && next.length > 0) setSelectedBatchId(next[0].id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load client imports.");
    } finally {
      setLoading(false);
    }
  }, [selectedBatchId]);

  const loadRows = useCallback(async (batchId: number) => {
    setError("");
    try {
      const response = await authenticatedFetch(
        `/api/client-imports/batches/${batchId}/rows`,
        { cache: "no-store" },
      );
      if (!response.ok) throw new Error(await response.text() || "Unable to load staging rows.");
      const data = await response.json();
      setRows(Array.isArray(data) ? data as StagingRow[] : []);
      setSelectedRowId(null);
      setEditor("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load staging rows.");
    }
  }, []);

  const loadReconciliation = useCallback(async (batchId: number) => {
    try {
      const response = await authenticatedFetch(
        `/api/client-imports/batches/${batchId}/reconciliation`,
        { cache: "no-store" },
      );
      if (!response.ok) throw new Error(await response.text() || "Unable to compare secondary courses.");
      const data = await response.json();
      setReconciliationRows(Array.isArray(data) ? data as ReconciliationRow[] : []);
    } catch (reason) {
      setReconciliationRows([]);
      setError(reason instanceof Error ? reason.message : "Unable to compare secondary courses.");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadBatches(), 0);
    return () => window.clearTimeout(timer);
  }, [loadBatches]);

  useEffect(() => {
    if (selectedBatchId !== null) {
      const timer = window.setTimeout(() => void loadRows(selectedBatchId), 0);
      return () => window.clearTimeout(timer);
    }
  }, [loadRows, selectedBatchId]);

  function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    setFile(event.target.files?.[0] ?? null);
    setAvailableSheets([]);
    setSheet("");
  }

  async function uploadWorkbook() {
    if (!file) {
      setError("Choose a workbook first.");
      return;
    }
    setUploading(true);
    setError("");
    setNotice("");
    const body = new FormData();
    body.set("workbook_kind", kind);
    body.set("file", file);
    if (sheet) body.set("worksheet", sheet);
    try {
      const response = await authenticatedFetch("/api/client-imports/staging", {
        method: "POST",
        body,
      });
      const result = await response.json();
      if (!response.ok) {
        const detail = result.detail;
        if (detail && typeof detail === "object" && Array.isArray(detail.available_sheets)) {
          setAvailableSheets(detail.available_sheets as string[]);
        }
        throw new Error(typeof detail === "string" ? detail : detail?.message ?? "Workbook staging failed.");
      }
      if (selectedBatchId !== result.id) setRows([]);
      setSelectedBatchId(result.id as number);
      setNotice(`Staged ${result.total_rows} rows. No production records were changed.`);
      await loadBatches();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to stage workbook.");
    } finally {
      setUploading(false);
    }
  }

  async function correctRow(row: StagingRow) {
    let normalized: Record<string, unknown>;
    try {
      const parsed = JSON.parse(editor) as unknown;
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("Normalized data must be a JSON object.");
      }
      normalized = parsed as Record<string, unknown>;
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Enter valid JSON.");
      return;
    }
    setError("");
    const response = await authenticatedFetch(`/api/client-imports/rows/${row.id}/correction`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ normalized_payload: normalized, validation_issues: [] }),
    });
    if (!response.ok) {
      setError(await response.text() || "Unable to save correction.");
      return;
    }
    setNotice(`Row ${row.row_number} corrected and ready for human review.`);
    if (selectedBatchId !== null) await loadRows(selectedBatchId);
    if (selectedBatch?.entity_type === "secondary_course_catalogue") {
      await loadReconciliation(row.import_batch_id);
    }
  }

  async function reviewRow(row: StagingRow, reviewStatus: "Accepted" | "Rejected") {
    setError("");
    const response = await authenticatedFetch(`/api/client-imports/rows/${row.id}/review`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ review_status: reviewStatus }),
    });
    if (!response.ok) {
      setError(await response.text() || "Unable to review staging row.");
      return;
    }
    setNotice(`Row ${row.row_number} marked ${reviewStatus.toLowerCase()}.`);
    if (selectedBatchId !== null) await loadRows(selectedBatchId);
    await loadBatches();
  }

  async function promoteBatch(batchId: number) {
    setError("");
    setNotice("");
    const response = await authenticatedFetch(
      `/api/client-imports/batches/${batchId}/promote`,
      { method: "POST" },
    );
    const result = await response.json();
    if (!response.ok) {
      setError(typeof result.detail === "string"
        ? result.detail
        : result.detail?.message ?? "Unable to promote reviewed course rows.");
      return;
    }
    if (selectedBatch?.entity_type === "competency_framework") {
      setNotice(
        `Promoted ${result.created_rows} framework record(s); ${result.already_promoted_rows} were already present.`,
      );
    } else if (selectedBatch?.entity_type === "manager_workbook") {
      setNotice(
        `Reconciled ${result.already_promoted_rows} existing employee record(s). No new employee records were created.`,
      );
    } else {
      setNotice(
        `Created ${result.created_rows} course(s); ${result.already_promoted_rows} were already represented.`,
      );
    }
    await loadBatches();
  }

  const selectedRow = rows.find((row) => row.id === selectedRowId) ?? null;
  const selectedBatch = batches.find((batch) => batch.id === selectedBatchId) ?? null;
  const hasPromotableRows = rows.some((row) =>
    ["Course Catalogue", "Secondary Course Candidate", "Employee Candidate", "Competency Candidate", "Topic Candidate", "Job Requirement", "Career Track", "Assessor Candidate"]
      .includes(row.row_classification),
  );
  const isFrameworkBatch = selectedBatch?.entity_type === "competency_framework";

  useEffect(() => {
    if (selectedBatch?.entity_type === "secondary_course_catalogue") {
      const timer = window.setTimeout(
        () => void loadReconciliation(selectedBatch.id),
        0,
      );
      return () => window.clearTimeout(timer);
    }
    const timer = window.setTimeout(() => setReconciliationRows([]), 0);
    return () => window.clearTimeout(timer);
  }, [loadReconciliation, selectedBatch?.entity_type, selectedBatch?.id]);

  return (
    <main className="content client-import-content">
      <header className="page-heading">
        <div>
          <div className="eyebrow">CLIENT DATA MIGRATION</div>
          <h1>Workbook staging and review</h1>
          <p>Review source rows, correct mappings, compare the secondary catalogue, and promote only human-approved records.</p>
        </div>
      </header>

      <div className="client-import-warning">
        <strong>Human approval required</strong>
        <span>Accepted competency data can be promoted into a draft framework; assessor records remain inactive until account reconciliation and approval. Employee rows only reconcile against exact existing company identities. Aggregate planning rows are never converted into individual enrolments.</span>
      </div>
      {error && <div className="framework-alert error" role="alert">{error}</div>}
      {notice && <div className="framework-alert success" role="status">{notice}</div>}

      {canManage && (
        <section className="framework-panel">
          <h2>Stage a client workbook</h2>
          <div className="client-import-upload">
            <label>
              Workbook
              <select value={kind} onChange={(event) => setKind(event.target.value)}>
                {WORKBOOKS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            <label>
              File
              <input type="file" accept=".xlsx,.xls,.csv" onChange={chooseFile} />
            </label>
            {availableSheets.length > 0 && (
              <label>
                Worksheet
                <select value={sheet} onChange={(event) => setSheet(event.target.value)} required>
                  <option value="">Select worksheet</option>
                  {availableSheets.map((name) => <option key={name}>{name}</option>)}
                </select>
              </label>
            )}
            <button disabled={uploading || !file} onClick={() => void uploadWorkbook()}>
              {uploading ? "Staging..." : "Stage workbook"}
            </button>
          </div>
        </section>
      )}

      <div className="client-import-grid">
        <section className="framework-panel">
          <div className="framework-panel-heading">
            <div><h2>Staging batches</h2><p>{batches.length} batch(es)</p></div>
            <button disabled={loading} onClick={() => void loadBatches()}>Refresh</button>
          </div>
          {batches.map((batch) => (
            <button
              className={`client-import-batch${selectedBatchId === batch.id ? " selected" : ""}`}
              key={batch.id}
              onClick={() => {
                if (selectedBatchId !== batch.id) {
                  setRows([]);
                  setSelectedRowId(null);
                  setSelectedBatchId(batch.id);
                }
              }}
            >
              <strong>{batch.file_name ?? `Batch ${batch.id}`}</strong>
              <span>{batch.entity_type} · {batch.total_rows} rows</span>
              <small>{batch.status} · {new Date(batch.created_at).toLocaleString()}</small>
            </button>
          ))}
          {!batches.length && !loading && <p className="framework-message">No client workbook batches have been staged.</p>}
        </section>

        <section className="framework-panel">
          <h2>Source rows</h2>
          {canManage && selectedBatch && hasPromotableRows && (
            <button
              onClick={() => void promoteBatch(selectedBatch.id)}
              disabled={selectedBatch.status === "Promoted"}
            >
              {selectedBatch.status === "Promoted"
                ? "Batch promoted"
                : isFrameworkBatch
                  ? "Promote accepted framework records"
                  : selectedBatch.entity_type === "manager_workbook"
                    ? "Reconcile accepted employee candidates"
                    : "Promote accepted courses"}
            </button>
          )}
          {rows.map((row) => (
            <button
              className={`client-import-row${selectedRowId === row.id ? " selected" : ""}`}
              key={row.id}
              onClick={() => {
                setSelectedRowId(row.id);
                setEditor(JSON.stringify(row.normalized_payload ?? row.raw_payload, null, 2));
              }}
            >
              <span>Row {row.row_number} · {row.worksheet}</span>
              <small>{row.review_status} · {row.row_classification}</small>
            </button>
          ))}
          {!rows.length && <p className="framework-message">Select a batch to review staged rows.</p>}
        </section>
      </div>

      {selectedBatch?.entity_type === "secondary_course_catalogue" && (
        <section className="framework-panel">
          <h2>All Staff catalogue comparison</h2>
          <p>
            Exact-title matches are shown for company courses. In the row editor,
            choose <code>already_represented</code> and set
            <code> reconciliation_course_id</code>, or choose <code>add_distinct</code>
            to preserve a reviewed variant as a separate course. No primary record
            is overwritten.
          </p>
          {reconciliationRows.map((item) => (
            <article className="framework-item" key={item.row_id}>
              <strong>Source row {item.source_row}</strong>
              <span>{String(item.source_course.course_title ?? "Course name unavailable")}</span>
              <small>
                {String(item.source_course.course_duration_hours ?? "Duration unavailable")} hours · Cost{" "}
                {String(item.source_course.course_cost ?? "unspecified")}
              </small>
              {item.candidate_courses.length === 0
                ? <small>No exact-title company course match; review as a new distinct record if appropriate.</small>
                : item.candidate_courses.map((course) => (
                    <small key={course.course_id}>
                      Candidate #{course.course_id}: {course.course_title} · {course.duration_hours} hours · Cost{" "}
                      {course.cost ?? "unspecified"} {course.currency ?? ""}
                    </small>
                  ))}
              {item.validation_issues.map((issue, index) => (
                <small key={`${item.row_id}-${issue.code ?? index}`}>{issue.message ?? issue.code}</small>
              ))}
            </article>
          ))}
          {!reconciliationRows.length && <p className="framework-message">No mapped secondary rows are ready to compare yet.</p>}
        </section>
      )}

      {selectedRow && (
        <section className="framework-panel client-import-editor">
          <h2>Review source row {selectedRow.row_number}</h2>
          <p>Raw source values are retained separately. Corrected data is staged as normalized JSON.</p>
          <details>
            <summary>Show raw source row</summary>
            <pre>{JSON.stringify(selectedRow.raw_payload, null, 2)}</pre>
          </details>
          <label>
            Normalized payload
            <textarea value={editor} onChange={(event) => setEditor(event.target.value)} rows={10} disabled={!canManage || ["Accepted", "Rejected"].includes(selectedRow.review_status)} />
          </label>
          <div className="client-import-actions">
            {canManage && !["Accepted", "Rejected"].includes(selectedRow.review_status) && (
              <>
                <button onClick={() => void correctRow(selectedRow)}>Save correction</button>
                <button className="secondary" onClick={() => void reviewRow(selectedRow, "Rejected")}>Reject</button>
                <button onClick={() => void reviewRow(selectedRow, "Accepted")} disabled={!selectedRow.normalized_payload}>Accept reviewed row</button>
              </>
            )}
            {selectedRow.validation_issues?.map((issue, index) => (
              <small key={index}>{issue.message ?? issue.code}</small>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
