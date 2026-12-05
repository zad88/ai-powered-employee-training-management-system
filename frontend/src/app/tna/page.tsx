"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { authenticatedFetch } from "../../lib/api";
import { useAuth } from "../../components/auth-provider";

type TNAData = {
  company_id: number;
  framework_version_id?: number;
  analysis_date: string;
  summary: {
    active_employees: number;
    positions_analysed: number;
    confirmed_skill_gaps: number;
    assessments_needed: number;
    positions_without_approved_requirements: number;
    employees_without_approved_requirements: number;
    analysis_status: "complete" | "incomplete" | "no_data";
  };
  position_analysis: PositionAnalysis[];
  department_analysis: DepartmentAnalysis[];
  employee_analysis?: Array<{
    employee_id: number;
    employee_code: string;
    employee_name: string;
    job_title: string;
    skills: Array<{
      competency_name?: string;
      skill_name?: string;
      required_level_code?: string;
      current_level_code?: string | null;
      required_points?: string | number | null;
      current_points?: string | number | null;
      gap_levels?: number | null;
      gap_points?: string | number | null;
      status: string;
    }>;
  }>;
};

type FrameworkVersion = { id: number; framework_name: string; version_label: string; status: string };

type CourseRecommendation = {
  employee_id: number;
  employee_code: string;
  employee_name: string;
  skill_name: string;
  courses: { id: number; title: string; provider: string | null; duration_hours: number }[];
};
type EmployeeRecommendations = {
  employee_id: number;
  employee_code: string;
  employee_name: string;
  gaps: CourseRecommendation[];
};

type CourseGuidance = { course_id: number; title: string; explanation: string };

type PositionAnalysis = {
  job_title: string;
  employee_count: number;
  approved_requirement_count: number;
  pending_requirement_count: number;
  rejected_requirement_count: number;
};

type DepartmentAnalysis = {
  department: string;
  employee_count: number;
  confirmed_skill_gaps: number;
  assessments_needed: number;
  common_skill_gaps: { skill_name: string; employee_count: number }[];
};

type AIInsights = {
  overall_summary: string;
  key_findings: { finding: string; evidence: string }[];
  data_limitations: string[];
  recommended_actions: {
    action: string;
    reason: string;
    priority: "High" | "Medium" | "Low";
  }[];
  suggested_skills_for_review: {
    job_title: string;
    skill_name: string;
    reason: string;
    status: string;
  }[];
};

export default function TNADashboard() {
  const { activeMembership } = useAuth();
  const canGenerateAnalysis =
    activeMembership !== null && activeMembership.role !== "Employee";
  const canCreatePlan =
    activeMembership?.role === "Training Manager" || activeMembership?.role === "Manager";
  const [data, setData] = useState<TNAData | null>(null);
  const [frameworks, setFrameworks] = useState<FrameworkVersion[]>([]);
  const [frameworkVersionId, setFrameworkVersionId] = useState("");
  const [insights, setInsights] = useState<AIInsights | null>(null);
  const [recommendations, setRecommendations] = useState<CourseRecommendation[] | null>(null);
  const [recommendationsStatus, setRecommendationsStatus] = useState("");
  const [recommendationsLoading, setRecommendationsLoading] = useState(false);
  const [recommendationsError, setRecommendationsError] = useState("");
  const [selectedCourses, setSelectedCourses] = useState<Record<number, number[]>>({});
  const [savingPlan, setSavingPlan] = useState(false);
  const [createdPlanId, setCreatedPlanId] = useState<number | null>(null);
  const [guidance, setGuidance] = useState<Record<number, CourseGuidance[]>>({});
  const [guidanceLoading, setGuidanceLoading] = useState(false);
  const [guidanceError, setGuidanceError] = useState("");
  const [loading, setLoading] = useState(true);
  const [aiLoading, setAiLoading] = useState(false);
  const [error, setError] = useState("");
  const [aiError, setAiError] = useState("");
  const [lastUpdated, setLastUpdated] = useState("");

  const loadAnalysis = useCallback(async () => {
    setLoading(true);
    setError("");
    setInsights(null);
    setAiError("");
    setRecommendations(null);
    setRecommendationsError("");
    setSelectedCourses({});
    setCreatedPlanId(null);
    setGuidance({});
    setGuidanceError("");

    try {
      const tnaUrl = frameworkVersionId
        ? `/api/tna?framework_version_id=${frameworkVersionId}`
        : "/api/tna";
      const response = await authenticatedFetch(tnaUrl);

      if (!response.ok) {
        throw new Error(`Unable to load TNA data (${response.status}).`);
      }

      const result = await response.json();
      setData(result);
      setLastUpdated(new Date().toLocaleString());
    } catch (err) {
      setError(err instanceof Error ? err.message : "An unexpected error occurred.");
    } finally {
      setLoading(false);
    }
  }, [frameworkVersionId]);

  useEffect(() => {
    const timer = window.setTimeout(async () => {
      try {
        const response = await authenticatedFetch("/api/competency-frameworks/");
        if (!response.ok) throw new Error(await response.text() || "Unable to load frameworks.");
        const result = await response.json();
        const published = (Array.isArray(result) ? result : [])
          .filter((item: FrameworkVersion) => item.status === "Published");
        setFrameworks(published);
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "Unable to load frameworks.");
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadAnalysis(), 0);
    return () => window.clearTimeout(timer);
  }, [loadAnalysis]);

  async function runAIAnalysis() {
    setAiLoading(true);
    setAiError("");
    setInsights(null);

    try {
      const response = await authenticatedFetch(
        frameworkVersionId
          ? `/api/tna/ai-analysis?framework_version_id=${frameworkVersionId}`
          : "/api/tna/ai-analysis",
        { method: "POST" }
      );

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || `AI analysis failed (${response.status}).`);
      }

      if (result.status !== "insights_generated" || !result.ai_insights) {
        throw new Error(result.error || "AI analysis could not generate insights.");
      }

      setInsights(result.ai_insights);
    } catch (err) {
      setAiError(
        err instanceof Error ? err.message : "AI analysis is currently unavailable."
      );
    } finally {
      setAiLoading(false);
    }
  }

  async function loadRecommendations() {
    setRecommendationsLoading(true);
    setRecommendationsError("");
    setRecommendations(null);
    setSelectedCourses({});
    setCreatedPlanId(null);
    setGuidance({});
    setGuidanceError("");
    try {
      const path = frameworkVersionId
        ? `/api/tna/course-recommendations?framework_version_id=${frameworkVersionId}`
        : "/api/tna/course-recommendations";
      const response = await authenticatedFetch(path, { cache: "no-store" });
      if (!response.ok) {
        throw new Error(`Unable to load course recommendations (${response.status}).`);
      }
      const result: { analysis_status: string; recommendations: CourseRecommendation[] } = await response.json();
      setRecommendationsStatus(result.analysis_status);
      setRecommendations(result.recommendations);
    } catch (reason) {
      setRecommendationsError(reason instanceof Error ? reason.message : "Unable to load course recommendations.");
    } finally {
      setRecommendationsLoading(false);
    }
  }

  async function getCourseGuidance(employeeId: number) {
    setGuidanceLoading(true);
    setGuidanceError("");
    setGuidance({});
    try {
      const response = await authenticatedFetch("/api/tna/course-recommendations/ai-guidance", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          employee_id: employeeId,
          framework_version_id: frameworkVersionId ? Number(frameworkVersionId) : null,
          course_ids: selectedCourses[employeeId] ?? [],
        }),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(typeof result.detail === "string" ? result.detail : `AI guidance failed (${response.status}).`);
      }
      setGuidance({ [employeeId]: result.guidance });
    } catch (reason) {
      setGuidanceError(reason instanceof Error ? reason.message : "Unable to generate AI guidance.");
    } finally {
      setGuidanceLoading(false);
    }
  }

  async function createRecommendationPlan(employeeId: number) {
    setSavingPlan(true);
    setRecommendationsError("");
    setCreatedPlanId(null);
    try {
      const response = await authenticatedFetch("/api/training-plans/from-recommendations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          employee_id: employeeId,
          framework_version_id: frameworkVersionId ? Number(frameworkVersionId) : null,
          course_ids: selectedCourses[employeeId] ?? [],
        }),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(typeof result.detail === "string" ? result.detail : `Unable to create draft plan (${response.status}).`);
      }
      setCreatedPlanId(result.plan_id);
      setSelectedCourses((current) => ({ ...current, [employeeId]: [] }));
      setGuidance({});
      setGuidanceError("");
    } catch (reason) {
      setRecommendationsError(reason instanceof Error ? reason.message : "Unable to create draft plan.");
    } finally {
      setSavingPlan(false);
    }
  }

  const recommendationGroups = Object.values(
    (recommendations ?? []).reduce<Record<number, EmployeeRecommendations>>((groups, item) => {
      if (!groups[item.employee_id]) {
        groups[item.employee_id] = {
          employee_id: item.employee_id,
          employee_code: item.employee_code,
          employee_name: item.employee_name,
          gaps: [],
        };
      }
      groups[item.employee_id].gaps.push(item);
      return groups;
    }, {}),
  );
  const positions = data?.position_analysis ?? [];
  const departments = data?.department_analysis ?? [];
  const summary = data?.summary;

  const approvedRequirements = positions.reduce(
    (total, position) => total + (position.approved_requirement_count ?? 0), 0
  );
  const pendingRequirements = positions.reduce(
    (total, position) => total + (position.pending_requirement_count ?? 0), 0
  );
  const positionsWithoutRequirements = positions.filter(
    (position) => position.approved_requirement_count === 0
  ).length;

  const hasCoverage = summary?.analysis_status === "complete";

  return (
    <main className="tna-page">
      <header className="tna-header">
        <div>
          <div className="tna-eyebrow">TRAINING MANAGEMENT</div>
          <h1>Training Needs Analysis</h1>
          <p>
            Understand workforce skill gaps, review training requirements,
            and identify areas that need attention.
          </p>
        </div>
        <button className="tna-refresh" onClick={loadAnalysis} disabled={loading || recommendationsLoading || savingPlan || aiLoading || guidanceLoading}>
          {loading ? "Refreshing..." : "? Refresh data"}
        </button>
      </header>

      <label className="tna-framework-select">
        TNA basis
        <select
          value={frameworkVersionId}
          disabled={loading || recommendationsLoading || savingPlan || aiLoading || guidanceLoading}
          onChange={(event) => {
            setLoading(true);
            setFrameworkVersionId(event.target.value);
            setData(null);
            setInsights(null);
            setAiError("");
            setRecommendations(null);
            setRecommendationsError("");
            setGuidance({});
            setGuidanceError("");
          }}
        >
          <option value="">Legacy requirements and assessments</option>
          {frameworks.map((framework) => (
            <option key={framework.id} value={framework.id}>
              {framework.framework_name} · {framework.version_label}
            </option>
          ))}
        </select>
      </label>

      {error && (
        <div className="tna-alert tna-alert-error">
          <strong>Unable to load analysis</strong>
          <span>{error}</span>
          <button onClick={loadAnalysis} disabled={loading || savingPlan || aiLoading}>Try again</button>
        </div>
      )}

      {loading && !data && (
        <div className="tna-loading">Loading training needs analysis...</div>
      )}

      {data && summary && (
        <>
          <section className="tna-stats">
            <article className="tna-stat">
              <span>Active employees</span>
              <strong>{summary.active_employees.toLocaleString()}</strong>
              <small>Employees included in this analysis</small>
            </article>
            <article className="tna-stat">
              <span>Positions analysed</span>
              <strong>{summary.positions_analysed.toLocaleString()}</strong>
              <small>Distinct job positions</small>
            </article>
            <article className="tna-stat">
              <span>Confirmed skill gaps</span>
              <strong>{summary.confirmed_skill_gaps.toLocaleString()}</strong>
              <small>Based on approved requirements and valid assessments</small>
            </article>
            <article className="tna-stat">
              <span>Assessments needed</span>
              <strong>{summary.assessments_needed.toLocaleString()}</strong>
              <small>Approved requirements without valid assessments</small>
            </article>
          </section>

          <section className={`tna-coverage ${hasCoverage ? "" : "tna-coverage-warning"}`}>
            <div className="tna-coverage-icon">{hasCoverage ? "i" : "!"}</div>
            <div>
              <strong>
                {hasCoverage
                  ? "Training data coverage"
                  : "Training needs cannot yet be fully determined"}
              </strong>
              <p>
                {approvedRequirements} approved skill requirements and{" "}
                {pendingRequirements} pending requirements are configured.{" "}
                {positionsWithoutRequirements} of {positions.length} positions
                currently have no approved requirements.
                {" "}Confirmed gaps are calculated only against approved
                requirements. {summary.employees_without_approved_requirements} employees
                have no approved requirements for their position.
                {!hasCoverage &&
                  " Zero confirmed gaps does not mean employees have no skill gaps. Approve missing requirements and review missing assessments."}
              </p>
            </div>
          </section>

          <section className="tna-section">
            <div className="tna-section-heading">
              <div>
                <h2>Training needs by position</h2>
                <p>Review requirement coverage across job positions.</p>
              </div>
              <span className="tna-count">{positions.length} positions</span>
            </div>

            <div className="tna-table-wrap">
              <table className="tna-table">
                <thead>
                  <tr>
                    <th>Job position</th>
                    <th>Employees</th>
                    <th>Approved</th>
                    <th>Pending</th>
                    <th>Rejected</th>
                    <th>Coverage</th>
                  </tr>
                </thead>
                <tbody>
                  {positions.map((position, index) => (
                    <tr key={`${position.job_title}-${index}`}>
                      <td className="tna-position-name">{position.job_title}</td>
                      <td>{position.employee_count}</td>
                      <td>{position.approved_requirement_count}</td>
                      <td>{position.pending_requirement_count}</td>
                      <td>{position.rejected_requirement_count}</td>
                      <td>
                        {position.approved_requirement_count > 0 ? (
                          <span className="tna-status tna-status-good">Configured</span>
                        ) : (
                          <span className="tna-status tna-status-warning">Not configured</span>
                        )}
                      </td>
                    </tr>
                  ))}
                  {positions.length === 0 && (
                    <tr><td colSpan={6}>No position data is available.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {data.employee_analysis && (
            <section className="tna-section">
              <div className="tna-section-heading">
                <div>
                  <h2>Employee competency gaps</h2>
                  <p>Only confirmed levels from approved framework assessments are used.</p>
                </div>
              </div>
              <div className="tna-table-wrap">
                <table className="tna-table">
                  <thead>
                    <tr>
                      <th>Employee</th>
                      <th>Competency</th>
                      <th>Required level</th>
                      <th>Confirmed level</th>
                      <th>Required points</th>
                      <th>Current points</th>
                      <th>Level gap</th>
                      <th>Points gap</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.employee_analysis.flatMap((employee) =>
                      employee.skills.map((skill, index) => (
                        <tr key={`${employee.employee_id}-${skill.competency_name ?? skill.skill_name}-${index}`}>
                          <td>{employee.employee_name} · {employee.employee_code}</td>
                          <td className="tna-position-name">{skill.competency_name ?? skill.skill_name}</td>
                          <td>{skill.required_level_code ?? "—"}</td>
                          <td>{skill.current_level_code ?? "Assessment needed"}</td>
                          <td>{skill.required_points ?? "—"}</td>
                          <td>{skill.current_points ?? "—"}</td>
                          <td>{skill.gap_levels ?? "—"}</td>
                          <td>{skill.gap_points ?? "—"}</td>
                          <td>
                            <span className={`tna-status ${skill.status === "Meets Requirement" ? "tna-status-good" : "tna-status-warning"}`}>
                              {skill.status}
                            </span>
                          </td>
                        </tr>
                      )),
                    )}
                    {data.employee_analysis.every((employee) => employee.skills.length === 0) && (
                      <tr><td colSpan={9}>No configured competency requirements are available.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          <section className="tna-section">
            <div className="tna-section-heading">
              <div>
                <h2>Department analysis</h2>
                <p>Workforce coverage and identified skill gaps by department.</p>
              </div>
              <span className="tna-count">{departments.length} departments</span>
            </div>

            <div className="tna-department-grid">
              {departments.map((department, index) => (
                <article className="tna-department-card" key={`${department.department}-${index}`}>
                  <h3>{department.department}</h3>
                  <div className="tna-department-metrics">
                    <div>
                      <strong>{department.employee_count}</strong>
                      <span>Employees</span>
                    </div>
                    <div>
                      <strong>{department.confirmed_skill_gaps}</strong>
                      <span>Confirmed gaps</span>
                    </div>
                    <div>
                      <strong>{department.assessments_needed}</strong>
                      <span>Assessments needed</span>
                    </div>
                  </div>
                  <div className="tna-common-gaps">
                    <strong>Common skill gaps</strong>
                    {department.common_skill_gaps?.length ? (
                      department.common_skill_gaps.slice(0, 4).map((gap) => (
                        <div className="tna-gap-row" key={gap.skill_name}>
                          <span>{gap.skill_name}</span>
                          <span>{gap.employee_count} employees</span>
                        </div>
                      ))
                    ) : (
                      <p>No confirmed skill gaps recorded.</p>
                    )}
                  </div>
                </article>
              ))}
              {departments.length === 0 && (
                <p>No department data is available.</p>
              )}
            </div>
          </section>

          <section className="tna-section">
            <div className="tna-section-heading">
              <div>
                <h2>Course recommendations</h2>
                <p>Based on confirmed gaps and approved course mappings. Select suitable courses for one employee, then create a draft for review. No enrollment is created.</p>
              </div>
              <button className="tna-refresh" onClick={() => void loadRecommendations()} disabled={recommendationsLoading || loading || savingPlan || guidanceLoading}>
                {recommendationsLoading ? "Finding courses..." : "Find courses"}
              </button>
            </div>
            {recommendationsError && <div className="tna-alert tna-alert-error" role="alert">{recommendationsError}</div>}
            {guidanceError && <div className="tna-alert tna-alert-error" role="alert">{guidanceError}</div>}
            {createdPlanId !== null && (
              <p role="status">Draft plan created. <Link href={`/training-plans?plan_id=${createdPlanId}`}>Review plan #{createdPlanId}</Link></p>
            )}
            {recommendations && recommendationsStatus !== "complete" && (
              <p>Analysis is incomplete or has no employee data. Missing requirements, assessments, or level definitions may prevent recommendations.</p>
            )}
            {recommendations && recommendations.length === 0 && (
              <p>No confirmed gaps found. Missing requirements or assessments may still need review.</p>
            )}
            {recommendations && recommendations.length > 0 && (
              recommendationGroups.map((employee) => (
                <div className="tna-table-wrap" key={employee.employee_id}>
                  <h3>{employee.employee_name} · {employee.employee_code}</h3>
                  <table className="tna-table">
                    <thead><tr><th>Skill gap</th><th>Approved courses</th></tr></thead>
                    <tbody>
                      {employee.gaps.map((item, index) => (
                        <tr key={`${item.skill_name}-${index}`}>
                          <td>{item.skill_name}</td>
                          <td>{item.courses.length ? item.courses.map((course) => (
                            <div key={course.id}>
                              <label>
                                {canGenerateAnalysis && (
                                  <input
                                    type="checkbox"
                                    disabled={savingPlan || guidanceLoading}
                                    checked={(selectedCourses[employee.employee_id] ?? []).includes(course.id)}
                                    onChange={(event) => {
                                      const checked = event.target.checked;
                                      setGuidance({});
                                      setGuidanceError("");
                                      setSelectedCourses((current) => {
                                        const selected = current[employee.employee_id] ?? [];
                                        return {
                                          ...current,
                                          [employee.employee_id]: checked
                                            ? [...new Set([...selected, course.id])]
                                            : selected.filter((id) => id !== course.id),
                                        };
                                      });
                                    }}
                                  />
                                )}
                                {" "}{course.title}{course.provider ? ` — ${course.provider}` : ""} ({course.duration_hours} hours)
                              </label>
                            </div>
                          )) : "No approved course mapping yet."}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {canGenerateAnalysis && (
                    <>
                      <p>Select up to 20 courses to request optional AI guidance for recommendations or a proposed plan. Skill names, course titles and durations are sent to the AI provider; employee names, emails and IDs are not sent. Review the suggestions before use.</p>
                      <button className="tna-refresh" disabled={guidanceLoading || savingPlan || !(selectedCourses[employee.employee_id]?.length)} onClick={() => void getCourseGuidance(employee.employee_id)}>
                        {guidanceLoading ? "Generating AI guidance..." : "Explain and prioritize selected courses"}
                      </button>
                      {guidance[employee.employee_id] && (
                        <div role="status">
                          <h4>AI-suggested priority order</h4>
                          <p>AI suggestions may be inaccurate. They do not change the plan, course order or approvals.</p>
                          <ol>
                            {guidance[employee.employee_id].map((item) => (
                              <li key={item.course_id}><strong>{item.title}</strong> — {item.explanation}</li>
                            ))}
                          </ol>
                        </div>
                      )}
                    </>
                  )}
                  {canCreatePlan && (
                    <button className="tna-refresh" disabled={savingPlan || guidanceLoading || !(selectedCourses[employee.employee_id]?.length)} onClick={() => void createRecommendationPlan(employee.employee_id)}>
                      {savingPlan ? "Saving..." : "Create draft plan"}
                    </button>
                  )}
                </div>
              ))
            )}
          </section>

          <section className="tna-ai-section">
            <div className="tna-ai-header">
              <div>
                <div className="tna-eyebrow">AI-POWERED ANALYSIS</div>
                <h2>AI findings and recommendations</h2>
                <p>
                  Select evidence-backed findings from aggregated training data.
                  Recommendations remain subject to human review.
                </p>
              </div>
              {canGenerateAnalysis && (
                <button
                  className="tna-ai-button"
                  onClick={runAIAnalysis}
                  disabled={aiLoading || loading}
                >
                  {aiLoading ? "Analysing..." : "? Run AI analysis"}
                </button>
              )}
            </div>

            {aiError && (
              <div className="tna-alert tna-alert-error">
                <strong>AI analysis unavailable</strong>
                <span>{aiError}</span>
                <small>
                  Your rule-based TNA results above are still available.
                  Check your AI service configuration or try again later.
                </small>
              </div>
            )}

            {aiLoading && (
              <div className="tna-ai-empty">Generating AI findings...</div>
            )}

            {!insights && !aiLoading && !aiError && (
              <div className="tna-ai-empty">
                <span className="tna-ai-sparkle">?</span>
                <strong>No AI analysis generated yet</strong>
                <p>Run the analysis to view findings and recommended actions.</p>
              </div>
            )}

            {insights && (
              <div className="tna-insights">
                <article className="tna-insight-card tna-summary-card">
                  <h3>Overall summary</h3>
                  <p>{insights.overall_summary}</p>
                </article>

                <div className="tna-insight-grid">
                  <article className="tna-insight-card">
                    <h3>Key findings</h3>
                    {insights.key_findings.map((item, index) => (
                      <div className="tna-finding" key={index}>
                        <strong>{item.finding}</strong>
                        <p>{item.evidence}</p>
                      </div>
                    ))}
                    {!insights.key_findings.length && <p>No key findings returned.</p>}
                  </article>

                  <article className="tna-insight-card">
                    <h3>Recommended actions</h3>
                    {insights.recommended_actions.map((item, index) => (
                      <div className="tna-action" key={index}>
                        <div className="tna-action-title">
                          <strong>{item.action}</strong>
                          <span className={`tna-priority tna-priority-${item.priority.toLowerCase()}`}>
                            {item.priority}
                          </span>
                        </div>
                        <p>{item.reason}</p>
                      </div>
                    ))}
                    {!insights.recommended_actions.length && <p>No actions returned.</p>}
                  </article>
                </div>

                <article className="tna-insight-card">
                  <h3>Data limitations</h3>
                  {insights.data_limitations.length ? (
                    <ul className="tna-limitations">
                      {insights.data_limitations.map((item, index) => (
                        <li key={index}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <p>No limitations were reported.</p>
                  )}
                </article>

                <article className="tna-insight-card">
                  <div className="tna-section-heading">
                    <div>
                      <h3>Suggested skills awaiting review</h3>
                      <p>New skill suggestions are not generated by this analysis.</p>
                    </div>
                    <span className="tna-count">
                      {insights.suggested_skills_for_review.length} suggestions
                    </span>
                  </div>

                  {insights.suggested_skills_for_review.length ? (
                    <div className="tna-table-wrap">
                      <table className="tna-table">
                        <thead>
                          <tr>
                            <th>Job position</th>
                            <th>Suggested skill</th>
                            <th>Reason</th>
                            <th>Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {insights.suggested_skills_for_review.map((item, index) => (
                            <tr key={`${item.job_title}-${item.skill_name}-${index}`}>
                              <td>{item.job_title}</td>
                              <td className="tna-position-name">{item.skill_name}</td>
                              <td>{item.reason}</td>
                              <td>
                                <span className="tna-status tna-status-warning">
                                  Requires approval
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p>No skill suggestions are generated by this analysis.</p>
                  )}
                  <p className="tna-review-note">
                    These suggestions are displayed for review only. They are not
                    automatically saved or approved as job requirements.
                  </p>
                </article>
              </div>
            )}
          </section>

          <footer className="tna-footer">
            <span>Company ID: {data.company_id}</span>
            <span>Analysis date: {String(data.analysis_date).slice(0, 10)}</span>
            {lastUpdated && <span>Last refreshed: {lastUpdated}</span>}
          </footer>
        </>
      )}
    </main>
  );
}


