"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { authenticatedFetch } from "../../lib/api";
import { useAuth } from "../../components/auth-provider";

type Skill = {
  skill_id: number;
  skill_name: string;
  category: string | null;
  description: string | null;
};

type Requirement = {
  id: number;
  company_id: number;
  job_title: string;
  skill_id: number | null;
  required_proficiency: number | null;
  competency_id: number | null;
  required_level_id: number | null;
  source_profile_requirement_id: number | null;
  importance: string;
  approval_status: "Pending" | "Approved" | "Rejected";
  approved_by: number | null;
};

type Position = {
  job_title: string;
  employee_count: number;
};

type TNAData = {
  position_analysis: Position[];
};

type FrameworkVersion = { id: number; framework_name: string; version_label: string; status: string };
type FrameworkDetail = {
  framework: { id: number };
  scales: Array<{ id: number; levels: Array<{ id: number; level_code: string; scale_id: number }> }>;
  competencies: Array<{
    id: number;
    scale_id: number;
    competency_name: string;
    competency_kind: string;
    category: string | null;
  }>;
  profiles: Array<{
    profile_name: string;
    requirements: Array<{
      id: number;
      competency_id: number;
      minimum_level_id: number;
      minimum_level_code: string;
      source_sheet: string | null;
      source_row: number | null;
      is_enabled: boolean;
    }>;
  }>;
};

async function apiRequest<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
  });

  const text = await response.text();
  let result: unknown = null;

  try {
    result = text ? JSON.parse(text) : null;
  } catch {
    result = text;
  }

  if (!response.ok) {
    const detail = typeof result === "object" && result !== null
      ? "detail" in result
        ? result.detail
        : "message" in result
          ? result.message
          : undefined
      : result;
    throw new Error(
      typeof detail === "string"
        ? detail
        : detail === undefined
          ? `Request failed (${response.status}).`
          : JSON.stringify(detail)
    );
  }

  return result as T;
}

export default function JobRequirementsPage() {
  const { activeMembership } = useAuth();
  return <JobRequirementsContent key={activeMembership?.company_id ?? "none"} />;
}

function JobRequirementsContent() {
  const { activeMembership } = useAuth();
  const canEdit = activeMembership?.role === "Training Manager";
  const canApprove = canEdit || activeMembership?.role === "Director";
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [frameworks, setFrameworks] = useState<FrameworkVersion[]>([]);
  const [frameworkId, setFrameworkId] = useState("");
  const [frameworkDetail, setFrameworkDetail] = useState<FrameworkDetail | null>(null);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [jobFilter, setJobFilter] = useState("All positions");
  const [statusFilter, setStatusFilter] = useState("All statuses");
  const [search, setSearch] = useState("");

  const [jobTitle, setJobTitle] = useState("");
  const [skillId, setSkillId] = useState("");
  const [requirementKind, setRequirementKind] = useState<"legacy" | "framework">("framework");
  const [competencyId, setCompetencyId] = useState("");
  const [requiredLevelId, setRequiredLevelId] = useState("");
  const [proficiency, setProficiency] = useState("3");
  const [importance, setImportance] = useState("Medium");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [profileRequirementId, setProfileRequirementId] = useState("");
  const [profileTargetJob, setProfileTargetJob] = useState("");
  const [profileImportance, setProfileImportance] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const [requirementData, skillData, tnaData, frameworkData] =
        await Promise.all([
          apiRequest<Requirement[]>("/api/job-skills"),
          apiRequest<Skill[]>("/api/skills"),
          apiRequest<TNAData>("/api/tna"),
          apiRequest<FrameworkVersion[]>("/api/competency-frameworks/"),
        ]);

      setRequirements(requirementData);
      setSkills(skillData);
      setPositions(tnaData.position_analysis);
      const publishedFrameworks = frameworkData.filter((item) => item.status === "Published");
      setFrameworks(publishedFrameworks);
      setFrameworkId((current) =>
        publishedFrameworks.some((item) => String(item.id) === current)
          ? current
          : String(publishedFrameworks[0]?.id ?? ""),
      );

      if (!jobTitle && tnaData.position_analysis?.length) {
        setJobTitle(tnaData.position_analysis[0].job_title);
      }

      if (!skillId && skillData.length) {
        setSkillId(String(skillData[0].skill_id));
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load job requirements."
      );
    } finally {
      setLoading(false);
    }
  }, [jobTitle, skillId]);

  useEffect(() => {
    if (!frameworkId) {
      const timer = window.setTimeout(() => setFrameworkDetail(null), 0);
      return () => window.clearTimeout(timer);
    }
    let active = true;
    const timer = window.setTimeout(() => {
      void apiRequest<FrameworkDetail>(`/api/competency-frameworks/${frameworkId}`)
        .then((result) => {
          if (active) setFrameworkDetail(result);
        })
        .catch((reason: unknown) => {
          if (active) {
            setError(reason instanceof Error ? reason.message : "Unable to load framework competencies.");
          }
        });
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [frameworkId]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadData(), 0);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  const skillMap = useMemo(
    () => new Map(skills.map((skill) => [skill.skill_id, skill])),
    [skills]
  );
  const competencyMap = useMemo(
    () => new Map(frameworkDetail?.competencies.map((item) => [item.id, item]) ?? []),
    [frameworkDetail],
  );
  const levelMap = useMemo(
    () => new Map(
      frameworkDetail?.scales.flatMap((scale) => scale.levels.map((level) => [level.id, level] as const)) ?? [],
    ),
    [frameworkDetail],
  );
  const selectedCompetency = frameworkDetail?.competencies.find(
    (item) => String(item.id) === competencyId,
  );
  const frameworkLevels = frameworkDetail?.scales.find(
    (scale) => scale.id === selectedCompetency?.scale_id,
  )?.levels ?? [];

  const jobTitles = useMemo(() => {
    const titles = new Set([
      ...positions.map((position) => position.job_title),
      ...requirements.map((requirement) => requirement.job_title),
    ]);

    return Array.from(titles)
      .filter((title) => title && title.trim().length > 0 && title !== "string")
      .sort((a, b) => a.localeCompare(b));
  }, [positions, requirements]);
  const profileRequirements = (
    frameworkDetail?.framework.id === Number(frameworkId) ? frameworkDetail.profiles : []
  ).flatMap((profile) =>
    profile.requirements.filter((item) => item.is_enabled).map((item) => ({
      ...item,
      profileName: profile.profile_name,
    })),
  );

  const filteredRequirements = useMemo(() => {
    return requirements.filter((requirement) => {
      const skillName =
        (requirement.skill_id !== null
          ? skillMap.get(requirement.skill_id)?.skill_name
          : competencyMap.get(requirement.competency_id ?? -1)?.competency_name) || "";

      const matchesJob =
        jobFilter === "All positions" ||
        requirement.job_title === jobFilter;

      const matchesStatus =
        statusFilter === "All statuses" ||
        requirement.approval_status === statusFilter;

      const query = search.trim().toLowerCase();
      const matchesSearch =
        !query ||
        requirement.job_title.toLowerCase().includes(query) ||
        skillName.toLowerCase().includes(query);

      return matchesJob && matchesStatus && matchesSearch;
    });
  }, [requirements, skillMap, competencyMap, jobFilter, statusFilter, search]);

  const pendingCount = requirements.filter(
    (item) => item.approval_status === "Pending"
  ).length;

  const approvedCount = requirements.filter(
    (item) => item.approval_status === "Approved"
  ).length;

  const rejectedCount = requirements.filter(
    (item) => item.approval_status === "Rejected"
  ).length;

  function resetForm() {
    setEditingId(null);
    setJobTitle(jobTitles[0] || "");
    setSkillId(skills[0] ? String(skills[0].skill_id) : "");
    setRequirementKind(frameworks.length ? "framework" : "legacy");
    setCompetencyId("");
    setRequiredLevelId("");
    setProficiency("3");
    setImportance(frameworks.length ? "Unspecified" : "Medium");
  }

  function startEditing(requirement: Requirement) {
    setEditingId(requirement.id);
    setJobTitle(requirement.job_title);
    setRequirementKind(requirement.competency_id === null ? "legacy" : "framework");
    setSkillId(requirement.skill_id === null ? "" : String(requirement.skill_id));
    setCompetencyId(requirement.competency_id === null ? "" : String(requirement.competency_id));
    setRequiredLevelId(requirement.required_level_id === null ? "" : String(requirement.required_level_id));
    setProficiency(requirement.required_proficiency === null ? "3" : String(requirement.required_proficiency));
    setImportance(requirement.importance);
    setMessage("");
    setError("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function saveRequirement(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setMessage("");

    try {
      if (!jobTitle) {
        throw new Error("Select a job position.");
      }

      const frameworkRequirement = requirementKind === "framework";
      if (frameworkRequirement && (!frameworkId || !competencyId || !requiredLevelId)) {
        throw new Error("Select a published framework competency and its configured level.");
      }
      if (!frameworkRequirement && !skillId) {
        throw new Error("Select an existing legacy skill.");
      }

      if (editingId !== null) {
        await apiRequest<Requirement>(
          `/api/job-skills/${editingId}`,
          {
            method: "PUT",
            body: JSON.stringify({
              ...(frameworkRequirement
                ? { required_level_id: Number(requiredLevelId) }
                : { required_proficiency: Number(proficiency) }),
              importance,
            }),
          }
        );

        setMessage(
          "Requirement updated. It has returned to Pending and needs approval again."
        );
      } else {
        await apiRequest<Requirement>(
          "/api/job-skills",
          {
            method: "POST",
            body: JSON.stringify({
              job_title: jobTitle,
              ...(frameworkRequirement
                ? {
                    competency_id: Number(competencyId),
                    required_level_id: Number(requiredLevelId),
                  }
                : {
                    skill_id: Number(skillId),
                    required_proficiency: Number(proficiency),
                  }),
              importance,
            }),
          }
        );

        setMessage("Requirement created and submitted for approval.");
      }

      resetForm();
      await loadData();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to save the requirement."
      );
    } finally {
      setSaving(false);
    }
  }

  async function updateApproval(
    requirement: Requirement,
    approvalStatus: "Approved" | "Rejected"
  ) {
    setError("");
    setMessage("");

    try {
      await apiRequest<Requirement>(
        `/api/job-skills/${requirement.id}/approval`,
        {
          method: "PUT",
          body: JSON.stringify({ approval_status: approvalStatus }),
        }
      );

      setMessage(
        `Requirement ${approvalStatus.toLowerCase()} successfully.`
      );
      await loadData();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to update approval."
      );
    }
  }

  async function stageProfileRequirement(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setMessage("");
    try {
      await apiRequest<Requirement>("/api/job-skills/from-profile", {
        method: "POST",
        body: JSON.stringify({
          profile_requirement_id: Number(profileRequirementId),
          job_title: profileTargetJob,
          importance: profileImportance,
        }),
      });
      setProfileRequirementId("");
      setProfileTargetJob("");
      setProfileImportance("");
      setMessage("Imported requirement mapped to the selected job and submitted for approval.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to map the imported requirement.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="job-skills-page">
      <header className="job-skills-header">
        <div>
          <p className="job-skills-eyebrow">DEFINITION / JOB REQUIREMENTS</p>
          <h1>Job Requirements Management</h1>
          <p>
            Define company-framework competency requirements for each position
            and review them before they are used in Training Needs Analysis.
          </p>
        </div>

        <button
          className="job-skills-refresh"
          type="button"
          onClick={loadData}
          disabled={loading}
        >
          {loading ? "Refreshing..." : "↻ Refresh data"}
        </button>
      </header>

      {error && (
        <div className="job-skills-alert error" role="alert">
          {error}
        </div>
      )}

      {message && (
        <div className="job-skills-alert success" role="status">
          {message}
        </div>
      )}

      <section className="job-skills-stats">
        <div className="job-skills-stat">
          <span>Job positions</span>
          <strong>{jobTitles.length}</strong>
        </div>
        <div className="job-skills-stat">
          <span>Total requirements</span>
          <strong>{requirements.length}</strong>
        </div>
        <div className="job-skills-stat">
          <span>Pending approval</span>
          <strong>{pendingCount}</strong>
        </div>
        <div className="job-skills-stat">
          <span>Approved requirements</span>
          <strong>{approvedCount}</strong>
        </div>
      </section>

      {canEdit && profileRequirements.length > 0 && <section className="job-skills-panel">
        <div className="job-skills-section-heading">
          <div>
            <h2>Review imported profile requirements</h2>
            <p>Select the actual job title and importance explicitly. The mapped requirement remains pending until approved.</p>
          </div>
        </div>
        <form className="job-skills-form" onSubmit={stageProfileRequirement}>
          <label>
            Imported requirement
            <select value={profileRequirementId} onChange={(event) => setProfileRequirementId(event.target.value)} required>
              <option value="">Select an imported requirement</option>
              {profileRequirements.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.profileName} · {competencyMap.get(item.competency_id)?.competency_name ?? `Competency ${item.competency_id}`} · {item.minimum_level_code}
                  {item.source_sheet ? ` · ${item.source_sheet}, row ${item.source_row}` : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            Actual job position
            <select value={profileTargetJob} onChange={(event) => setProfileTargetJob(event.target.value)} required>
              <option value="">Select a position</option>
              {jobTitles.map((title) => <option value={title} key={title}>{title}</option>)}
            </select>
          </label>
          <label>
            Importance
            <select value={profileImportance} onChange={(event) => setProfileImportance(event.target.value)} required>
              <option value="">Select importance</option>
              {["Unspecified", "Low", "Medium", "High", "Critical"].map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          </label>
          <button type="submit" disabled={saving}>Create pending requirement</button>
        </form>
      </section>}

      {canEdit && <section className="job-skills-panel">
        <div className="job-skills-section-heading">
          <div>
            <h2>{editingId !== null ? "Edit requirement" : "Add a job requirement"}</h2>
            <p>
              Select either the company framework scale or a legacy 1–5 skill
              requirement. These values remain separate.
            </p>
          </div>
        </div>

        <form className="job-skills-form" onSubmit={saveRequirement}>
          <label>
            Job position
            <select
              value={jobTitle}
              onChange={(event) => setJobTitle(event.target.value)}
              required
              disabled={editingId !== null}
            >
              <option value="">Select a position</option>
              {jobTitles.map((title) => (
                <option value={title} key={title}>
                  {title}
                </option>
              ))}
            </select>
          </label>

          <label>
            Requirement basis
            <select
              value={requirementKind}
              onChange={(event) => {
                setRequirementKind(event.target.value as "legacy" | "framework");
                setCompetencyId("");
                setRequiredLevelId("");
              }}
              disabled={editingId !== null}
            >
              <option value="framework" disabled={!frameworks.length}>Company competency framework</option>
              <option value="legacy">Legacy skill catalogue</option>
            </select>
          </label>

          {requirementKind === "framework" ? (
            <>
              <label>
                Published framework
                <select
                  value={frameworkId}
                  onChange={(event) => {
                    setFrameworkId(event.target.value);
                    setProfileRequirementId("");
                    setProfileTargetJob("");
                    setProfileImportance("");
                    setCompetencyId("");
                    setRequiredLevelId("");
                  }}
                  disabled={!frameworks.length || editingId !== null}
                  required
                >
                  <option value="">Select a framework</option>
                  {frameworks.map((framework) => (
                    <option key={framework.id} value={framework.id}>
                      {framework.framework_name} · {framework.version_label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Required competency
                <select
                  value={competencyId}
                  onChange={(event) => {
                    setCompetencyId(event.target.value);
                    setRequiredLevelId("");
                  }}
                  disabled={!frameworkDetail || editingId !== null}
                  required
                >
                  <option value="">Select a competency</option>
                  {(frameworkDetail?.competencies ?? []).map((competency) => (
                    <option key={competency.id} value={competency.id}>
                      {competency.competency_name}
                      {competency.category ? ` · ${competency.category}` : ` · ${competency.competency_kind}`}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Required framework level
                <select
                  value={requiredLevelId}
                  onChange={(event) => setRequiredLevelId(event.target.value)}
                  disabled={!selectedCompetency}
                  required
                >
                  <option value="">Select a configured level</option>
                  {frameworkLevels.map((level) => (
                    <option key={level.id} value={level.id}>{level.level_code}</option>
                  ))}
                </select>
              </label>
            </>
          ) : (
            <>
              <label>
                Required legacy skill
                <select
                  value={skillId}
                  onChange={(event) => setSkillId(event.target.value)}
                  required
                  disabled={editingId !== null}
                >
                  <option value="">Select an existing skill</option>
                  {skills.map((skill) => (
                    <option value={skill.skill_id} key={skill.skill_id}>
                      {skill.skill_name}
                      {skill.category ? ` — ${skill.category}` : ""}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                Required legacy proficiency
                <select
                  value={proficiency}
                  onChange={(event) => setProficiency(event.target.value)}
                  required
                >
                  <option value="1">1 — Beginner</option>
                  <option value="2">2 — Basic</option>
                  <option value="3">3 — Intermediate</option>
                  <option value="4">4 — Advanced</option>
                  <option value="5">5 — Expert</option>
                </select>
              </label>
            </>
          )}

          <label>
            Importance
            <select
              value={importance}
              onChange={(event) => setImportance(event.target.value)}
              required
            >
              <option value="Low">Low</option>
              <option value="Unspecified">Unspecified</option>
              <option value="Medium">Medium</option>
              <option value="High">High</option>
              <option value="Critical">Critical</option>
            </select>
          </label>

          <div className="job-skills-form-actions">
            <button
              className="job-skills-submit"
              type="submit"
              disabled={
                saving
                || loading
                || !jobTitles.length
                || (requirementKind === "legacy" && !skills.length)
                || (requirementKind === "framework" && (!frameworks.length || !frameworkLevels.length))
              }
            >
              {saving
                ? "Saving..."
                : editingId !== null
                  ? "Save changes"
                  : "Add requirement"}
            </button>

            {editingId !== null && (
              <button
                className="job-skills-cancel"
                type="button"
                onClick={resetForm}
                disabled={saving}
              >
                Cancel editing
              </button>
            )}
          </div>
        </form>

        <p className="job-skills-note">
          New requirements are saved as Pending. Editing an existing
          requirement also resets its approval status to Pending.
        </p>

        {!loading && skills.length === 0 && (
          <div className="job-skills-alert error">
            No skills were returned by the Skills API. Add skills in Skills
            Management before creating job requirements.
          </div>
        )}

        {!loading && jobTitles.length === 0 && (
          <div className="job-skills-alert error">
            No job positions were returned by the TNA API. Check the employee
            job-title data before creating requirements.
          </div>
        )}
      </section>}

      <section className="job-skills-panel">
        <div className="job-skills-section-heading">
          <div>
            <h2>Requirements and approval</h2>
            <p>
              Review the requirements configured for your active company.
            </p>
          </div>
          <span className="job-skills-status pending">
            {pendingCount} pending
          </span>
        </div>

        <div className="job-skills-filters">
          <label>
            Filter by position
            <select
              value={jobFilter}
              onChange={(event) => setJobFilter(event.target.value)}
            >
              <option>All positions</option>
              {jobTitles.map((title) => (
                <option key={title} value={title}>
                  {title}
                </option>
              ))}
            </select>
          </label>

          <label>
            Filter by status
            <select
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
            >
              <option>All statuses</option>
              <option>Pending</option>
              <option>Approved</option>
              <option>Rejected</option>
            </select>
          </label>

          <label>
            Search position or skill
            <input
              className="job-skills-search"
              type="search"
              placeholder="Search requirements..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
        </div>

        {loading ? (
          <div className="job-skills-empty">Loading job requirements...</div>
        ) : filteredRequirements.length === 0 ? (
          <div className="job-skills-empty">
            No requirements match the selected filters.
          </div>
        ) : (
          <div className="job-skills-table-wrapper">
            <table className="job-skills-table">
              <thead>
                <tr>
                  <th>Job position</th>
                  <th>Required skill</th>
                  <th>Proficiency</th>
                  <th>Importance</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredRequirements.map((requirement) => {
                  const skill = requirement.skill_id === null
                    ? undefined
                    : skillMap.get(requirement.skill_id);
                  const competency = requirement.competency_id === null
                    ? undefined
                    : competencyMap.get(requirement.competency_id);
                  const requiredLevel = requirement.required_level_id === null
                    ? undefined
                    : levelMap.get(requirement.required_level_id);
                  const canEdit = requirement.competency_id === null || competency !== undefined;

                  return (
                    <tr key={requirement.id}>
                      <td>{requirement.job_title}</td>
                      <td>
                        {skill?.skill_name
                          || competency?.competency_name
                          || (requirement.competency_id !== null
                            ? `Framework competency #${requirement.competency_id}`
                            : `Skill #${requirement.skill_id}`)}
                        {requirement.source_profile_requirement_id !== null && (
                          <small> · Imported profile requirement #{requirement.source_profile_requirement_id}</small>
                        )}
                      </td>
                      <td>
                        {requirement.competency_id !== null
                          ? requiredLevel?.level_code ?? `Framework level #${requirement.required_level_id}`
                          : `${requirement.required_proficiency} / 5`}
                      </td>
                      <td>{requirement.importance}</td>
                      <td>
                        <span
                          className={`job-skills-status ${
                            requirement.approval_status.toLowerCase()
                          }`}
                        >
                          {requirement.approval_status}
                        </span>
                      </td>
                      <td>
                        <div className="job-skills-actions">
                          {canEdit && <button
                            className="job-skills-edit"
                            type="button"
                            onClick={() => startEditing(requirement)}
                          >
                            Edit
                          </button>}

                          {canApprove && requirement.approval_status === "Pending" ? (
                            <>
                              <button
                                className="job-skills-approve"
                                type="button"
                                onClick={() =>
                                  updateApproval(requirement, "Approved")
                                }
                                title="Approve requirement"
                              >
                                Approve
                              </button>
                              <button
                                className="job-skills-reject"
                                type="button"
                                onClick={() =>
                                  updateApproval(requirement, "Rejected")
                                }
                                title="Reject requirement"
                              >
                                Reject
                              </button>
                            </>
                          ) : (
                            <span className="job-skills-no-action">
                              No review needed
                            </span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        <p className="job-skills-note">
          Showing {filteredRequirements.length} of {requirements.length}{" "}
          requirements. Rejected: {rejectedCount}. Only Approved requirements
          are used as confirmed job requirements by the TNA analysis.
        </p>
      </section>
    </main>
  );
}

