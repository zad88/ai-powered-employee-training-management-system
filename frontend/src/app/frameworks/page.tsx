"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { authenticatedFetch } from "../../lib/api";
import { useAuth } from "../../components/auth-provider";

type FrameworkVersion = {
  id: number;
  framework_name: string;
  version_label: string;
  status: "Draft" | "Published" | "Retired";
  core_rule_enabled: boolean;
  experience_overlap_rule_enabled: boolean;
  promotion_rule_status: string;
};

type Level = {
  id: number;
  scale_id: number;
  level_code: string;
  order_index: number;
  points: string | null;
  description: string | null;
  experience_months: number | null;
  definition_complete: boolean;
};

type Scale = {
  id: number;
  scale_kind: "Technical" | "Soft";
  scale_name: string;
  levels: Level[];
};

type Topic = {
  id: number;
  topic_name: string;
  description: string | null;
  source_row: number | null;
};

type Competency = {
  id: number;
  scale_id: number;
  competency_name: string;
  competency_kind: "Technical" | "Soft";
  category: "Core" | "Specialized" | null;
  owner_source: string | null;
  owner_employee_id: number | null;
  definition_status: string;
  topics: Topic[];
};

type CareerTrack = {
  id: number;
  track_name: string;
  rule_status: string;
  requirements: Array<{
    id: number;
    competency_id: number;
    minimum_level_id: number;
    is_enabled: boolean;
  }>;
};

type AssessorAuthorization = {
  id: number;
  assessor_user_id: number | null;
  assessor_name_source: string;
  competency_id: number | null;
  maximum_level_id: number | null;
  authorization_status: string;
  is_active: boolean;
};

type Employee = {
  id: number;
  employee_id: string;
  full_name: string;
  job_title: string;
};

type FrameworkDetail = {
  framework: FrameworkVersion;
  scales: Scale[];
  competencies: Competency[];
  career_tracks: CareerTrack[];
};

async function requestJson(path: string, init?: RequestInit) {
  const response = await authenticatedFetch(path, init);
  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || `Request failed (${response.status}).`);
  }
  return response.status === 204 ? null : response.json();
}

export default function FrameworksPage() {
  const { activeMembership } = useAuth();
  const canManage = activeMembership?.role === "Training Manager";
  const canReview = canManage || activeMembership?.role === "Director";
  const [versions, setVersions] = useState<FrameworkVersion[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [detail, setDetail] = useState<FrameworkDetail | null>(null);
  const [authorizations, setAuthorizations] = useState<AssessorAuthorization[]>([]);
  const [assessorAccountIds, setAssessorAccountIds] = useState<Record<number, string>>({});
  const [ownerEmployeeIds, setOwnerEmployeeIds] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [versionName, setVersionName] = useState("");
  const [versionLabel, setVersionLabel] = useState("");
  const [scaleName, setScaleName] = useState("");
  const [scaleKind, setScaleKind] = useState<"Technical" | "Soft">("Technical");
  const [levelForm, setLevelForm] = useState({
    scale_id: "",
    level_code: "",
    order_index: "0",
    points: "",
    experience_months: "",
    description: "",
    definition_complete: true,
  });
  const [competencyForm, setCompetencyForm] = useState({
    scale_id: "",
    competency_name: "",
    competency_kind: "Technical" as "Technical" | "Soft",
    category: "Core" as "Core" | "Specialized",
    owner_source: "",
    definition_status: "Needs Review",
  });
  const [topicForm, setTopicForm] = useState({
    competency_id: "",
    topic_name: "",
    description: "",
    source_row: "",
  });
  const [trackName, setTrackName] = useState("");
  const [trackRequirement, setTrackRequirement] = useState({
    track_id: "",
    competency_id: "",
    minimum_level_id: "",
  });
  const [trackAssignment, setTrackAssignment] = useState({
    employee_id: "",
    track_id: "",
  });
  const [authorizationForm, setAuthorizationForm] = useState({
    assessor_user_id: "",
    assessor_name_source: "",
    competency_id: "",
    maximum_level_id: "",
  });

  const selectedVersion = versions.find(
    (item) => String(item.id) === selectedId,
  );
  const isDraft = selectedVersion?.status === "Draft";
  const allLevels = useMemo(
    () => detail?.scales.flatMap((scale) => scale.levels) ?? [],
    [detail],
  );
  const trackRequirementLevels = detail?.scales.find(
    (scale) => scale.id === detail.competencies.find(
      (item) => String(item.id) === trackRequirement.competency_id,
    )?.scale_id,
  )?.levels ?? [];
  const authorizationLevels = detail?.scales.find(
    (scale) => scale.id === detail.competencies.find(
      (item) => String(item.id) === authorizationForm.competency_id,
    )?.scale_id,
  )?.levels ?? [];

  const loadVersions = useCallback(async () => {
    setError("");
    try {
      const data = await requestJson("/api/competency-frameworks/");
      const nextVersions = Array.isArray(data) ? data as FrameworkVersion[] : [];
      setVersions(nextVersions);
      setSelectedId((current) =>
        nextVersions.some((item) => String(item.id) === current)
          ? current
          : String(nextVersions[0]?.id ?? ""),
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load framework versions.");
    }
  }, []);

  const loadDetail = useCallback(async (id: string) => {
    if (!id) {
      setDetail(null);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [data, authorizationData] = await Promise.all([
        requestJson(`/api/competency-frameworks/${id}`),
        requestJson(`/api/competency-frameworks/${id}/assessor-authorizations`),
      ]);
      setDetail(data as FrameworkDetail);
      setAuthorizations(
        Array.isArray(authorizationData)
          ? authorizationData as AssessorAuthorization[]
          : [],
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load framework details.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadVersions(), 0);
    return () => window.clearTimeout(timer);
  }, [loadVersions]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void requestJson("/api/employees")
        .then((data) => setEmployees(Array.isArray(data) ? data as Employee[] : []))
        .catch((reason: unknown) => {
          setError(reason instanceof Error ? reason.message : "Unable to load employees.");
        });
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadDetail(selectedId), 0);
    return () => window.clearTimeout(timer);
  }, [loadDetail, selectedId]);

  async function runMutation(path: string, body?: unknown, method = "POST") {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await requestJson(path, {
        method,
        headers: body === undefined ? undefined : { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      setNotice("Saved.");
      await loadVersions();
      await loadDetail(selectedId);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save changes.");
    } finally {
      setSaving(false);
    }
  }

  async function createVersion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await runMutation("/api/competency-frameworks/", {
      framework_name: versionName.trim(),
      version_label: versionLabel.trim(),
    });
    setVersionName("");
    setVersionLabel("");
  }

  async function createScale(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId) return;
    await runMutation(`/api/competency-frameworks/${selectedId}/scales`, {
      scale_kind: scaleKind,
      scale_name: scaleName.trim(),
    });
    setScaleName("");
  }

  async function createLevel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId || !levelForm.scale_id) return;
    await runMutation(
      `/api/competency-frameworks/${selectedId}/scales/${levelForm.scale_id}/levels`,
      {
        level_code: levelForm.level_code.trim(),
        order_index: Number(levelForm.order_index),
        points: levelForm.points === "" ? null : Number(levelForm.points),
        experience_months: levelForm.experience_months === ""
          ? null
          : Number(levelForm.experience_months),
        description: levelForm.description.trim() || null,
        definition_complete: levelForm.definition_complete,
      },
    );
    setLevelForm((current) => ({ ...current, level_code: "", description: "" }));
  }

  async function createCompetency(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId || !competencyForm.scale_id) return;
    await runMutation(`/api/competency-frameworks/${selectedId}/competencies`, {
      scale_id: Number(competencyForm.scale_id),
      competency_name: competencyForm.competency_name.trim(),
      competency_kind: competencyForm.competency_kind,
      category: competencyForm.competency_kind === "Technical"
        ? competencyForm.category
        : null,
      owner_source: competencyForm.owner_source.trim() || null,
      definition_status: competencyForm.definition_status,
    });
    setCompetencyForm((current) => ({ ...current, competency_name: "" }));
  }

  async function createTopic(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId || !topicForm.competency_id) return;
    await runMutation(
      `/api/competency-frameworks/${selectedId}/competencies/${topicForm.competency_id}/topics`,
      {
        topic_name: topicForm.topic_name.trim(),
        description: topicForm.description.trim() || null,
        source_row: topicForm.source_row ? Number(topicForm.source_row) : null,
      },
    );
    setTopicForm((current) => ({ ...current, topic_name: "", description: "" }));
  }

  async function createTrack(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId) return;
    await runMutation(`/api/competency-frameworks/${selectedId}/career-tracks`, {
      track_name: trackName.trim(),
    });
    setTrackName("");
  }

  async function createTrackRequirement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId || !trackRequirement.track_id) return;
    await runMutation(
      `/api/competency-frameworks/${selectedId}/career-tracks/${trackRequirement.track_id}/requirements`,
      {
        competency_id: Number(trackRequirement.competency_id),
        minimum_level_id: Number(trackRequirement.minimum_level_id),
      },
    );
  }

  async function assignCareerTrack(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!trackAssignment.employee_id || !trackAssignment.track_id) return;
    await runMutation("/api/competency-frameworks/assignments", {
      employee_id: Number(trackAssignment.employee_id),
      track_id: Number(trackAssignment.track_id),
    });
    setTrackAssignment({ employee_id: "", track_id: "" });
  }

  async function createAuthorization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId) return;
    await runMutation(
      `/api/competency-frameworks/${selectedId}/assessor-authorizations`,
      {
        assessor_user_id: authorizationForm.assessor_user_id
          ? Number(authorizationForm.assessor_user_id)
          : null,
        assessor_name_source: authorizationForm.assessor_name_source.trim(),
        competency_id: authorizationForm.competency_id
          ? Number(authorizationForm.competency_id)
          : null,
        maximum_level_id: authorizationForm.maximum_level_id
          ? Number(authorizationForm.maximum_level_id)
          : null,
      },
    );
    setAuthorizationForm((current) => ({
      ...current,
      assessor_user_id: "",
      assessor_name_source: "",
    }));
  }

  async function reviewAuthorization(
    authorizationId: number,
    authorizationStatus: "Approved" | "Rejected",
  ) {
    if (!selectedId) return;
    await runMutation(
      `/api/competency-frameworks/${selectedId}/assessor-authorizations/${authorizationId}/review`,
      { authorization_status: authorizationStatus },
      "PUT",
    );
  }

  async function reconcileAuthorization(authorizationId: number) {
    if (!selectedId) return;
    const assessorUserId = assessorAccountIds[authorizationId];
    if (!assessorUserId) return;
    await runMutation(
      `/api/competency-frameworks/${selectedId}/assessor-authorizations/${authorizationId}/reconcile`,
      { assessor_user_id: Number(assessorUserId) },
      "PATCH",
    );
    setAssessorAccountIds((current) => ({ ...current, [authorizationId]: "" }));
  }

  async function reconcileCompetencyOwner(competencyId: number) {
    if (!selectedId) return;
    const employeeId = ownerEmployeeIds[competencyId];
    if (!employeeId) return;
    await runMutation(
      `/api/competency-frameworks/${selectedId}/competencies/${competencyId}/owner`,
      { employee_id: Number(employeeId) },
      "PATCH",
    );
    setOwnerEmployeeIds((current) => ({ ...current, [competencyId]: "" }));
  }

  const authorizationItems = authorizations.length
    ? authorizations.map((authorization) => {
        const competency = detail?.competencies.find(
          (item) => item.id === authorization.competency_id,
        );
        const maximumLevel = allLevels.find(
          (level) => level.id === authorization.maximum_level_id,
        );
        return (
          <article className="framework-item" key={authorization.id}>
            <strong>{authorization.assessor_name_source}</strong>
            <span>
              {competency?.competency_name ?? "Profile authorization"}
              {" · "}Maximum {maximumLevel?.level_code ?? "not configured"}
              {" · "}{authorization.authorization_status}
            </span>
            <small>
              Account: {authorization.assessor_user_id ?? "not linked"}
              {authorization.is_active ? " · Active" : ""}
            </small>
            {canManage
              && authorization.authorization_status === "Pending Review"
              && authorization.assessor_user_id === null && (
                <form
                  className="framework-form"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void reconcileAuthorization(authorization.id);
                  }}
                >
                  <label>
                    Match source assessor to active company account ID
                    <input
                      type="number"
                      min="1"
                      value={assessorAccountIds[authorization.id] ?? ""}
                      onChange={(event) => setAssessorAccountIds((current) => ({
                        ...current,
                        [authorization.id]: event.target.value,
                      }))}
                      required
                    />
                  </label>
                  <button disabled={saving}>Link account for review</button>
                </form>
              )}
            {canReview && authorization.authorization_status === "Pending Review" && (
              <div className="client-import-actions">
                <button
                  disabled={saving || authorization.assessor_user_id === null}
                  onClick={() => void reviewAuthorization(authorization.id, "Approved")}
                >
                  Approve authorization
                </button>
                <button
                  className="secondary"
                  disabled={saving}
                  onClick={() => void reviewAuthorization(authorization.id, "Rejected")}
                >
                  Reject
                </button>
              </div>
            )}
          </article>
        );
      })
    : <p className="framework-message">No assessor authorizations are configured.</p>;

  return (
    <main className="content framework-content">
      <header className="page-heading">
        <div>
          <div className="eyebrow">CLIENT COMPETENCY FRAMEWORK</div>
          <h1>Frameworks and competency definitions</h1>
          <p>
            Maintain versioned company frameworks. Technical and soft scales
            remain separate; incomplete client definitions stay visibly incomplete.
          </p>
        </div>
      </header>

      {error && <div className="framework-alert error" role="alert">{error}</div>}
      {notice && <div className="framework-alert success" role="status">{notice}</div>}

      {canManage && (
        <section className="framework-panel">
          <h2>Create a framework version</h2>
          <form className="framework-form" onSubmit={createVersion}>
            <label>
              Framework name
              <input value={versionName} onChange={(event) => setVersionName(event.target.value)} required minLength={2} />
            </label>
            <label>
              Version label
              <input value={versionLabel} onChange={(event) => setVersionLabel(event.target.value)} required />
            </label>
            <button disabled={saving}>Create draft</button>
          </form>
        </section>
      )}

      <section className="framework-panel">
        <div className="framework-panel-heading">
          <div>
            <h2>Framework versions</h2>
            <p>Each version is isolated to the active company.</p>
          </div>
          <select value={selectedId} onChange={(event) => setSelectedId(event.target.value)}>
            <option value="">Select a framework</option>
            {versions.map((version) => (
              <option key={version.id} value={version.id}>
                {version.framework_name} · {version.version_label} · {version.status}
              </option>
            ))}
          </select>
        </div>
        {selectedVersion && (
          <div className="framework-status">
            <span>{selectedVersion.status}</span>
            <span>Promotion rule: {selectedVersion.promotion_rule_status}</span>
            <span>Core threshold and experience overlap rules remain disabled until confirmed.</span>
            {canReview && isDraft && (
              <button
                disabled={saving}
                onClick={() => void runMutation(
                  `/api/competency-frameworks/${selectedId}/publish`,
                )}
              >
                Publish version
              </button>
            )}
          </div>
        )}
      </section>

      {loading && <p className="framework-message">Loading framework details...</p>}
      {!loading && detail && (
        <>
          {isDraft && canManage && (
            <div className="framework-grid">
              <section className="framework-panel">
                <h2>Proficiency scales</h2>
                <form className="framework-form" onSubmit={createScale}>
                  <label>
                    Scale type
                    <select value={scaleKind} onChange={(event) => setScaleKind(event.target.value as "Technical" | "Soft")}>
                      <option value="Technical">Technical</option>
                      <option value="Soft">Soft</option>
                    </select>
                  </label>
                  <label>
                    Scale name
                    <input value={scaleName} onChange={(event) => setScaleName(event.target.value)} required />
                  </label>
                  <button disabled={saving}>Add scale</button>
                </form>
                {detail.scales.map((scale) => (
                  <article className="framework-item" key={scale.id}>
                    <strong>{scale.scale_name}</strong>
                    <span>{scale.scale_kind} scale</span>
                    <ul>
                      {scale.levels.map((level) => (
                        <li key={level.id}>
                          {level.level_code} · order {level.order_index} · points {level.points ?? "not configured"}
                          {!level.definition_complete && <b> · Definition incomplete</b>}
                        </li>
                      ))}
                    </ul>
                  </article>
                ))}
              </section>

              <section className="framework-panel">
                <h2>Add proficiency level</h2>
                <form className="framework-form" onSubmit={createLevel}>
                  <label>
                    Scale
                    <select value={levelForm.scale_id} onChange={(event) => setLevelForm({ ...levelForm, scale_id: event.target.value })} required>
                      <option value="">Select a scale</option>
                      {detail.scales.map((scale) => <option key={scale.id} value={scale.id}>{scale.scale_name}</option>)}
                    </select>
                  </label>
                  <label>Level code<input value={levelForm.level_code} onChange={(event) => setLevelForm({ ...levelForm, level_code: event.target.value })} required /></label>
                  <label>Order<input type="number" min="0" value={levelForm.order_index} onChange={(event) => setLevelForm({ ...levelForm, order_index: event.target.value })} required /></label>
                  <label>Points<input type="number" step="0.01" value={levelForm.points} onChange={(event) => setLevelForm({ ...levelForm, points: event.target.value })} /></label>
                  <label>Experience months<input type="number" min="0" value={levelForm.experience_months} onChange={(event) => setLevelForm({ ...levelForm, experience_months: event.target.value })} /></label>
                  <label>Description<textarea value={levelForm.description} onChange={(event) => setLevelForm({ ...levelForm, description: event.target.value })} /></label>
                  <label className="framework-checkbox">
                    <input type="checkbox" checked={levelForm.definition_complete} onChange={(event) => setLevelForm({ ...levelForm, definition_complete: event.target.checked })} />
                    Definition is complete
                  </label>
                  <button disabled={saving}>Add level</button>
                </form>
              </section>

              <section className="framework-panel">
                <h2>Competencies</h2>
                <form className="framework-form" onSubmit={createCompetency}>
                  <label>
                    Scale
                    <select value={competencyForm.scale_id} onChange={(event) => {
                      const scale = detail.scales.find((item) => String(item.id) === event.target.value);
                      setCompetencyForm({
                        ...competencyForm,
                        scale_id: event.target.value,
                        competency_kind: scale?.scale_kind ?? "Technical",
                      });
                    }} required>
                      <option value="">Select a scale</option>
                      {detail.scales.map((scale) => <option key={scale.id} value={scale.id}>{scale.scale_name}</option>)}
                    </select>
                  </label>
                  <label>Competency name<input value={competencyForm.competency_name} onChange={(event) => setCompetencyForm({ ...competencyForm, competency_name: event.target.value })} required /></label>
                  <label>
                    Classification
                    <select value={competencyForm.category} disabled={competencyForm.competency_kind === "Soft"} onChange={(event) => setCompetencyForm({ ...competencyForm, category: event.target.value as "Core" | "Specialized" })}>
                      <option value="Core">Core</option>
                      <option value="Specialized">Specialized</option>
                    </select>
                  </label>
                  <label>Owner source<input value={competencyForm.owner_source} onChange={(event) => setCompetencyForm({ ...competencyForm, owner_source: event.target.value })} /></label>
                  <label>
                    Definition status
                    <select value={competencyForm.definition_status} onChange={(event) => setCompetencyForm({ ...competencyForm, definition_status: event.target.value })}>
                      <option>Needs Review</option>
                      <option>Incomplete</option>
                      <option>Complete</option>
                    </select>
                  </label>
                  <button disabled={saving}>Add competency</button>
                </form>
                <div className="framework-list">
                  {detail.competencies.map((competency) => (
                    <article className="framework-item" key={competency.id}>
                      <strong>{competency.competency_name}</strong>
                      <span>{competency.competency_kind}{competency.category ? ` · ${competency.category}` : ""} · {competency.definition_status}</span>
                      {competency.owner_source && <small>Owner: {competency.owner_source}</small>}
                      {canManage && isDraft && competency.owner_source && !competency.owner_employee_id && (
                        <form
                          className="framework-form"
                          onSubmit={(event) => {
                            event.preventDefault();
                            void reconcileCompetencyOwner(competency.id);
                          }}
                        >
                          <label>
                            Match source owner to company employee ID
                            <input
                              type="number"
                              min="1"
                              value={ownerEmployeeIds[competency.id] ?? ""}
                              onChange={(event) => setOwnerEmployeeIds((current) => ({
                                ...current,
                                [competency.id]: event.target.value,
                              }))}
                              required
                            />
                          </label>
                          <button disabled={saving}>Link owner</button>
                        </form>
                      )}
                      {competency.topics.map((topic) => <small key={topic.id}>Topic: {topic.topic_name}</small>)}
                    </article>
                  ))}
                </div>
              </section>

              <section className="framework-panel">
                <h2>Skill-specific technical topics</h2>
                <form className="framework-form" onSubmit={createTopic}>
                  <label>
                    Parent competency
                    <select value={topicForm.competency_id} onChange={(event) => setTopicForm({ ...topicForm, competency_id: event.target.value })} required>
                      <option value="">Select a competency</option>
                      {detail.competencies.filter((item) => item.competency_kind === "Technical").map((item) => <option key={item.id} value={item.id}>{item.competency_name}</option>)}
                    </select>
                  </label>
                  <label>Topic name<input value={topicForm.topic_name} onChange={(event) => setTopicForm({ ...topicForm, topic_name: event.target.value })} required /></label>
                  <label>Source row<input type="number" min="1" value={topicForm.source_row} onChange={(event) => setTopicForm({ ...topicForm, source_row: event.target.value })} /></label>
                  <label>Description<textarea value={topicForm.description} onChange={(event) => setTopicForm({ ...topicForm, description: event.target.value })} /></label>
                  <button disabled={saving}>Add topic</button>
                </form>
              </section>

              <section className="framework-panel">
                <h2>Career tracks</h2>
                <form className="framework-form" onSubmit={createTrack}>
                  <label>Track name<input value={trackName} onChange={(event) => setTrackName(event.target.value)} required /></label>
                  <button disabled={saving}>Add track</button>
                </form>
                <form className="framework-form" onSubmit={createTrackRequirement}>
                  <label>
                    Track
                    <select value={trackRequirement.track_id} onChange={(event) => setTrackRequirement({ ...trackRequirement, track_id: event.target.value })} required>
                      <option value="">Select a track</option>
                      {detail.career_tracks.map((track) => <option key={track.id} value={track.id}>{track.track_name}</option>)}
                    </select>
                  </label>
                  <label>
                    Competency
                    <select value={trackRequirement.competency_id} onChange={(event) => setTrackRequirement({ ...trackRequirement, competency_id: event.target.value, minimum_level_id: "" })} required>
                      <option value="">Select a competency</option>
                      {detail.competencies.map((item) => <option key={item.id} value={item.id}>{item.competency_name}</option>)}
                    </select>
                  </label>
                  <label>
                    Minimum level
                    <select value={trackRequirement.minimum_level_id} onChange={(event) => setTrackRequirement({ ...trackRequirement, minimum_level_id: event.target.value })} required>
                      <option value="">Select a level</option>
                      {trackRequirementLevels.map((level) => <option key={level.id} value={level.id}>{level.level_code}</option>)}
                    </select>
                  </label>
                  <button disabled={saving}>Add requirement</button>
                </form>
                {detail.career_tracks.map((track) => (
                  <article className="framework-item" key={track.id}>
                    <strong>{track.track_name}</strong>
                    <span>{track.rule_status} · {track.requirements.length} requirements</span>
                  </article>
                ))}
                <p className="framework-note">Promotion thresholds and experience-overlap calculations are not inferred or enabled.</p>
              </section>

              <section className="framework-panel">
                <h2>Assessor authorization</h2>
                <form className="framework-form" onSubmit={createAuthorization}>
                  <label>Assessor account ID<input type="number" min="1" value={authorizationForm.assessor_user_id} onChange={(event) => setAuthorizationForm({ ...authorizationForm, assessor_user_id: event.target.value })} /></label>
                  <label>Source assessor name<input value={authorizationForm.assessor_name_source} onChange={(event) => setAuthorizationForm({ ...authorizationForm, assessor_name_source: event.target.value })} required /></label>
                  <label>
                    Competency
                    <select value={authorizationForm.competency_id} onChange={(event) => setAuthorizationForm({ ...authorizationForm, competency_id: event.target.value, maximum_level_id: "" })} required>
                      <option value="">Select a competency</option>
                      {detail.competencies.map((item) => <option key={item.id} value={item.id}>{item.competency_name}</option>)}
                    </select>
                  </label>
                  <label>
                    Maximum level
                    <select value={authorizationForm.maximum_level_id} onChange={(event) => setAuthorizationForm({ ...authorizationForm, maximum_level_id: event.target.value })} required>
                      <option value="">Select a level</option>
                      {authorizationLevels.map((level) => <option key={level.id} value={level.id}>{level.level_code}</option>)}
                    </select>
                  </label>
                  <button disabled={saving}>Submit for review</button>
                </form>
                {authorizationItems}
              </section>
            </div>
          )}

          {canReview && (!canManage || !isDraft) && (
            <section className="framework-panel">
              <h2>Assessor authorization review</h2>
              {authorizationItems}
            </section>
          )}

          {canManage && selectedVersion?.status === "Published" && (
            <section className="framework-panel">
              <h2>Assign employee career track</h2>
              <p>Assignments activate only the reviewed requirements configured for this published framework version.</p>
              <form className="framework-form" onSubmit={assignCareerTrack}>
                <label>
                  Employee
                  <select
                    value={trackAssignment.employee_id}
                    onChange={(event) => setTrackAssignment({
                      ...trackAssignment,
                      employee_id: event.target.value,
                    })}
                    required
                  >
                    <option value="">Select an employee</option>
                    {employees.map((employee) => (
                      <option key={employee.id} value={employee.id}>
                        {employee.full_name} · {employee.employee_id} · {employee.job_title}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Track
                  <select
                    value={trackAssignment.track_id}
                    onChange={(event) => setTrackAssignment({
                      ...trackAssignment,
                      track_id: event.target.value,
                    })}
                    required
                  >
                    <option value="">Select a track</option>
                    {detail.career_tracks.map((track) => (
                      <option key={track.id} value={track.id}>{track.track_name}</option>
                    ))}
                  </select>
                </label>
                <button disabled={saving}>Assign track</button>
              </form>
            </section>
          )}

          {!isDraft && (
            <section className="framework-panel">
              <h2>Published framework snapshot</h2>
              <p>This version is immutable. Create a new draft version to apply changes.</p>
              <div className="framework-summary">
                <span>{detail.scales.length} scales</span>
                <span>{detail.competencies.length} competencies</span>
                <span>{detail.career_tracks.length} career tracks</span>
                <span>{detail.competencies.reduce((total, item) => total + item.topics.length, 0)} skill-specific topics</span>
              </div>
            </section>
          )}
        </>
      )}
    </main>
  );
}
