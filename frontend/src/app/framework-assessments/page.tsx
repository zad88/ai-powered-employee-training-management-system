"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { authenticatedFetch } from "../../lib/api";
import { useAuth } from "../../components/auth-provider";

type Version = { id: number; framework_name: string; version_label: string; status: string };
type Level = { id: number; scale_id: number; level_code: string; order_index: number; points: string | null; definition_complete: boolean };
type Scale = { id: number; scale_kind: string; scale_name: string; levels: Level[] };
type Competency = { id: number; scale_id: number; competency_name: string; competency_kind: string; category: string | null; topics: Array<{ id: number; topic_name: string }> };
type FrameworkDetail = { framework: Version; scales: Scale[]; competencies: Competency[] };
type Employee = { id: number; employee_id: string; full_name: string; job_title: string };
type Assessment = {
  assessment_id: number;
  employee_id: number;
  competency_id: number | null;
  self_assessed_level_id: number | null;
  manager_assessed_level_id: number | null;
  assessor_evaluation_level_id: number | null;
  confirmed_level_id: number | null;
  evidence_status: string;
  evidence_title: string | null;
  evidence_description: string | null;
  manager_feedback: string | null;
  assessor_comments: string | null;
  mentoring_or_lectures: string | null;
  topic_evidence: Array<{
    topic_id: number;
    evidence: string | null;
    mentoring_or_lectures: string | null;
    manager_feedback: string | null;
  }>;
  assessment_date: string;
};

async function api(path: string, init?: RequestInit) {
  const response = await authenticatedFetch(path, init);
  if (!response.ok) throw new Error(await response.text() || `Request failed (${response.status}).`);
  return response.status === 204 ? null : response.json();
}

export default function FrameworkAssessmentsPage() {
  const { activeMembership } = useAuth();
  const canManageTeam = activeMembership?.role === "Training Manager" || activeMembership?.role === "Manager";
  const canReview = activeMembership?.role === "Training Manager" || activeMembership?.role === "Director";
  const selfEmployeeId = String(activeMembership?.employee_id ?? "");
  const [versions, setVersions] = useState<Version[]>([]);
  const [frameworkId, setFrameworkId] = useState("");
  const [detail, setDetail] = useState<FrameworkDetail | null>(null);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [competencyId, setCompetencyId] = useState("");
  const [levelId, setLevelId] = useState("");
  const [evidenceTitle, setEvidenceTitle] = useState("");
  const [evidenceDescription, setEvidenceDescription] = useState("");
  const [selfTopicEvidence, setSelfTopicEvidence] = useState<Record<number, string>>({});
  const [rowLevels, setRowLevels] = useState<Record<number, string>>({});
  const [rowManagerFeedback, setRowManagerFeedback] = useState<Record<number, string>>({});
  const [rowMentoring, setRowMentoring] = useState<Record<number, string>>({});
  const [rowAssessorComments, setRowAssessorComments] = useState<Record<number, string>>({});
  const [rowTopicEvidence, setRowTopicEvidence] = useState<
    Record<number, Record<number, string>>
  >({});
  const [rowTopicFeedback, setRowTopicFeedback] = useState<
    Record<number, Record<number, string>>
  >({});
  const [rowTopicMentoring, setRowTopicMentoring] = useState<
    Record<number, Record<number, string>>
  >({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const selectedCompetency = detail?.competencies.find(
    (item) => String(item.id) === competencyId,
  );
  const selectedScale = detail?.scales.find(
    (item) => item.id === selectedCompetency?.scale_id,
  );
  const levels = selectedScale?.levels ?? [];
  const visibleCompetencyIds = useMemo(
    () => new Set(detail?.competencies.map((item) => item.id) ?? []),
    [detail],
  );
  const frameworkAssessments = assessments.filter(
    (item) => item.competency_id !== null && visibleCompetencyIds.has(item.competency_id),
  );

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [versionData, employeeData, assessmentData] = await Promise.all([
        api("/api/competency-frameworks/"),
        api("/api/employees"),
        api("/api/skill-assessments"),
      ]);
      const nextVersions = Array.isArray(versionData) ? versionData as Version[] : [];
      setVersions(nextVersions);
      setEmployees(Array.isArray(employeeData) ? employeeData as Employee[] : []);
      setAssessments(Array.isArray(assessmentData) ? assessmentData as Assessment[] : []);
      setFrameworkId((current) => {
        if (nextVersions.some((item) => String(item.id) === current)) return current;
        return String(nextVersions.find((item) => item.status === "Published")?.id ?? "");
      });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load assessment data.");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadFramework = useCallback(async (id: string) => {
    if (!id) {
      setDetail(null);
      return;
    }
    try {
      setError("");
      const result = await api(`/api/competency-frameworks/${id}`);
      setDetail(result as FrameworkDetail);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load framework.");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadData(), 0);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadFramework(frameworkId), 0);
    return () => window.clearTimeout(timer);
  }, [frameworkId, loadFramework]);

  async function refresh() {
    await loadData();
    if (frameworkId) await loadFramework(frameworkId);
  }

  async function mutate(path: string, payload: unknown) {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await api(path, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setNotice("Assessment workflow updated.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update assessment.");
    } finally {
      setSaving(false);
    }
  }

  async function submitSelfAssessment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selfEmployeeId || !competencyId || !levelId) {
      setError("Choose an employee, competency, and level.");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await api("/api/skill-assessments/framework", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          employee_id: Number(selfEmployeeId),
          competency_id: Number(competencyId),
          level_id: Number(levelId),
          assessment_date: new Date().toISOString().slice(0, 10),
          evidence_title: evidenceTitle.trim() || null,
          evidence_description: evidenceDescription.trim() || null,
          topic_evidence: (selectedCompetency?.topics ?? []).map((topic) => ({
            topic_id: topic.id,
            evidence: selfTopicEvidence[topic.id]?.trim() || null,
          })),
        }),
      });
      setEvidenceTitle("");
      setEvidenceDescription("");
      setSelfTopicEvidence({});
      setNotice("Self-assessment submitted for review.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to submit self-assessment.");
    } finally {
      setSaving(false);
    }
  }

  function displayLevel(id: number | null) {
    if (id === null || !detail) return "Not submitted";
    for (const scale of detail.scales) {
      const level = scale.levels.find((item) => item.id === id);
      if (level) return `${scale.scale_kind} ${level.level_code}`;
    }
    return "Unknown level";
  }

  return (
    <main className="content framework-content">
      <header className="page-heading">
        <div>
          <div className="eyebrow">HUMAN-REVIEWED COMPETENCY</div>
          <h1>Framework assessments</h1>
          <p>Self and manager input are evidence only. Official levels require an authorized assessor and human approval.</p>
        </div>
        <button onClick={() => void refresh()} disabled={loading}>Refresh</button>
      </header>

      {error && <div className="framework-alert error" role="alert">{error}</div>}
      {notice && <div className="framework-alert success" role="status">{notice}</div>}

      <section className="framework-panel">
        <label className="framework-select-label">
          Published framework
          <select value={frameworkId} onChange={(event) => {
            setFrameworkId(event.target.value);
            setCompetencyId("");
            setLevelId("");
          }}>
            <option value="">Select a published version</option>
            {versions.filter((item) => item.status === "Published").map((item) => (
              <option key={item.id} value={item.id}>{item.framework_name} · {item.version_label}</option>
            ))}
          </select>
        </label>
      </section>

      {activeMembership?.employee_id && detail && (
        <section className="framework-panel">
          <h2>Submit self-assessment</h2>
          <form className="framework-form" onSubmit={submitSelfAssessment}>
            <label>
              Employee
              <select value={selfEmployeeId} disabled>
                {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name} · {employee.employee_id}</option>)}
              </select>
            </label>
            <label>
              Competency
              <select value={competencyId} onChange={(event) => {
                setCompetencyId(event.target.value);
                setLevelId("");
              }} required>
                <option value="">Select a competency</option>
                {detail.competencies.map((item) => <option key={item.id} value={item.id}>{item.competency_name} · {item.competency_kind}</option>)}
              </select>
            </label>
            <label>
              Self-assessed level
              <select value={levelId} onChange={(event) => setLevelId(event.target.value)} required disabled={!selectedScale}>
                <option value="">Select a level</option>
                {levels.map((level) => <option key={level.id} value={level.id}>{level.level_code}{!level.definition_complete ? " · incomplete definition" : ""}</option>)}
              </select>
              {selectedScale && <small>{selectedScale.scale_name} — separate {selectedScale.scale_kind.toLowerCase()} scale</small>}
            </label>
            <label>Evidence title<input value={evidenceTitle} onChange={(event) => setEvidenceTitle(event.target.value)} maxLength={200} /></label>
            <label>Evidence details<textarea value={evidenceDescription} onChange={(event) => setEvidenceDescription(event.target.value)} maxLength={5000} /></label>
            {selectedCompetency?.topics.map((topic) => (
              <label key={topic.id}>
                Evidence for {topic.topic_name}
                <textarea
                  value={selfTopicEvidence[topic.id] ?? ""}
                  onChange={(event) => setSelfTopicEvidence({
                    ...selfTopicEvidence,
                    [topic.id]: event.target.value,
                  })}
                  maxLength={5000}
                />
              </label>
            ))}
            <button disabled={saving}>Submit self-assessment</button>
          </form>
        </section>
      )}

      <section className="framework-panel">
        <h2>Assessment workflow</h2>
        {loading && <p className="framework-message">Loading assessment records...</p>}
        {!loading && frameworkAssessments.map((assessment) => {
          const competency = detail?.competencies.find((item) => item.id === assessment.competency_id);
          const scale = detail?.scales.find((item) => item.id === competency?.scale_id);
          const selectedLevelId = rowLevels[assessment.assessment_id] ?? "";
          const employee = employees.find((item) => item.id === assessment.employee_id);
          const currentTopicEvidence = rowTopicEvidence[assessment.assessment_id] ?? {};
          return (
            <article className="framework-assessment-row" key={assessment.assessment_id}>
              <div>
                <strong>{employee?.full_name ?? `Employee ${assessment.employee_id}`} · {competency?.competency_name ?? "Competency"}</strong>
                <span>{scale?.scale_kind} · {competency?.category ?? "Soft competency"} · {assessment.evidence_status}</span>
                <small>Self: {displayLevel(assessment.self_assessed_level_id)} · Manager/N+1: {displayLevel(assessment.manager_assessed_level_id)}</small>
                <small>Assessor: {displayLevel(assessment.assessor_evaluation_level_id)} · Confirmed: {displayLevel(assessment.confirmed_level_id)}</small>
                {assessment.evidence_description && <p>{assessment.evidence_description}</p>}
                {assessment.manager_feedback && <small>Manager feedback: {assessment.manager_feedback}</small>}
                {assessment.assessor_comments && <small>Assessor comments: {assessment.assessor_comments}</small>}
                {competency?.topics.map((topic) => {
                  const saved = assessment.topic_evidence?.find(
                    (item) => item.topic_id === topic.id,
                  );
                  return (
                    <div className="framework-topic-evidence" key={topic.id}>
                      <label className="framework-select-label">
                        {topic.topic_name} evidence
                        <textarea
                          value={currentTopicEvidence[topic.id] ?? saved?.evidence ?? ""}
                          onChange={(event) => setRowTopicEvidence({
                            ...rowTopicEvidence,
                            [assessment.assessment_id]: {
                              ...currentTopicEvidence,
                              [topic.id]: event.target.value,
                            },
                          })}
                          maxLength={5000}
                          disabled={assessment.evidence_status === "Approved"}
                        />
                      </label>
                      {canManageTeam && (
                        <>
                          <label className="framework-select-label">
                            Manager feedback for {topic.topic_name}
                            <textarea
                              value={
                                rowTopicFeedback[assessment.assessment_id]?.[topic.id]
                                ?? saved?.manager_feedback ?? ""
                              }
                              onChange={(event) => setRowTopicFeedback({
                                ...rowTopicFeedback,
                                [assessment.assessment_id]: {
                                  ...rowTopicFeedback[assessment.assessment_id],
                                  [topic.id]: event.target.value,
                                },
                              })}
                              maxLength={5000}
                              disabled={assessment.evidence_status === "Approved"}
                            />
                          </label>
                          <label className="framework-select-label">
                            Mentoring or lectures for {topic.topic_name}
                            <textarea
                              value={
                                rowTopicMentoring[assessment.assessment_id]?.[topic.id]
                                ?? saved?.mentoring_or_lectures ?? ""
                              }
                              onChange={(event) => setRowTopicMentoring({
                                ...rowTopicMentoring,
                                [assessment.assessment_id]: {
                                  ...rowTopicMentoring[assessment.assessment_id],
                                  [topic.id]: event.target.value,
                                },
                              })}
                              maxLength={5000}
                              disabled={assessment.evidence_status === "Approved"}
                            />
                          </label>
                        </>
                      )}
                    </div>
                  );
                })}
              </div>
              <div className="framework-assessment-actions">
                <select
                  aria-label="Assessment level"
                  value={selectedLevelId}
                  onChange={(event) => setRowLevels({ ...rowLevels, [assessment.assessment_id]: event.target.value })}
                >
                  <option value="">Select level</option>
                  {(scale?.levels ?? []).map((level) => <option key={level.id} value={level.id}>{level.level_code}</option>)}
                </select>
                {canManageTeam && assessment.evidence_status !== "Approved" && (
                  <>
                    <textarea
                      aria-label="Manager feedback"
                      placeholder="Manager feedback"
                      value={rowManagerFeedback[assessment.assessment_id] ?? assessment.manager_feedback ?? ""}
                      onChange={(event) => setRowManagerFeedback({
                        ...rowManagerFeedback,
                        [assessment.assessment_id]: event.target.value,
                      })}
                      maxLength={5000}
                    />
                    <textarea
                      aria-label="Mentoring or lectures"
                      placeholder="Mentoring or lectures"
                      value={rowMentoring[assessment.assessment_id] ?? assessment.mentoring_or_lectures ?? ""}
                      onChange={(event) => setRowMentoring({
                        ...rowMentoring,
                        [assessment.assessment_id]: event.target.value,
                      })}
                      maxLength={5000}
                    />
                    <button disabled={saving || !selectedLevelId} onClick={() => void mutate(
                      `/api/skill-assessments/framework/${assessment.assessment_id}/manager-assessment`,
                      {
                        level_id: Number(selectedLevelId),
                        manager_feedback: rowManagerFeedback[assessment.assessment_id] ?? assessment.manager_feedback,
                        mentoring_or_lectures: rowMentoring[assessment.assessment_id] ?? assessment.mentoring_or_lectures,
                        topic_evidence: competency?.topics.map((topic) => ({
                          topic_id: topic.id,
                          evidence: currentTopicEvidence[topic.id] ?? assessment.topic_evidence?.find(
                            (item) => item.topic_id === topic.id,
                          )?.evidence ?? null,
                          manager_feedback: rowTopicFeedback[assessment.assessment_id]?.[topic.id]
                            ?? assessment.topic_evidence?.find((item) => item.topic_id === topic.id)?.manager_feedback
                            ?? null,
                          mentoring_or_lectures: rowTopicMentoring[assessment.assessment_id]?.[topic.id]
                            ?? assessment.topic_evidence?.find((item) => item.topic_id === topic.id)?.mentoring_or_lectures
                            ?? null,
                        })) ?? [],
                      },
                    )}>Save manager level</button>
                  </>
                )}
                {assessment.evidence_status !== "Approved" && (
                  <>
                    <textarea
                      aria-label="Assessor comments"
                      placeholder="Assessor comments"
                      value={rowAssessorComments[assessment.assessment_id] ?? assessment.assessor_comments ?? ""}
                      onChange={(event) => setRowAssessorComments({
                        ...rowAssessorComments,
                        [assessment.assessment_id]: event.target.value,
                      })}
                      maxLength={5000}
                    />
                    <button className="secondary" disabled={saving || !selectedLevelId} onClick={() => void mutate(
                      `/api/skill-assessments/framework/${assessment.assessment_id}/assessor-evaluation`,
                      {
                        level_id: Number(selectedLevelId),
                        assessor_comments: rowAssessorComments[assessment.assessment_id] ?? assessment.assessor_comments,
                        topic_evidence: competency?.topics.map((topic) => ({
                          topic_id: topic.id,
                          evidence: currentTopicEvidence[topic.id] ?? assessment.topic_evidence?.find(
                            (item) => item.topic_id === topic.id,
                          )?.evidence ?? null,
                          mentoring_or_lectures: rowTopicMentoring[assessment.assessment_id]?.[topic.id]
                            ?? assessment.topic_evidence?.find((item) => item.topic_id === topic.id)?.mentoring_or_lectures
                            ?? null,
                        })) ?? [],
                      },
                    )}>Submit assessor evaluation</button>
                  </>
                )}
                {canReview && assessment.evidence_status === "Pending Review" && (
                  <>
                    <button disabled={saving || assessment.assessor_evaluation_level_id === null} onClick={() => void mutate(
                      `/api/skill-assessments/framework/${assessment.assessment_id}/review`,
                      { evidence_status: "Approved" },
                    )}>Approve confirmed level</button>
                    <button className="secondary" disabled={saving} onClick={() => void mutate(
                      `/api/skill-assessments/framework/${assessment.assessment_id}/review`,
                      { evidence_status: "Rejected" },
                    )}>Reject</button>
                  </>
                )}
              </div>
            </article>
          );
        })}
        {!loading && !frameworkAssessments.length && <p className="framework-message">No framework assessments are available in this version.</p>}
      </section>
    </main>
  );
}
