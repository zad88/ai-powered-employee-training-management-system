"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { authenticatedFetch } from "../../lib/api";

type Employee = { id: number; full_name: string; department: string; job_title: string };
type Course = { id: number; course_title: string; course_duration_hours: number };
type FrameworkVersion = { id: number; framework_name: string; version_label: string; status: string };
type Enrollment = {
  enrollment_id: number;
  employee_id: number;
  course_id: number;
  status: string;
  approval_status: string;
  progress_percentage: number;
};
type Plan = {
  plan_id: number;
  employee_id: number;
  estimated_total_hours: number | string | null;
  estimated_total_cost: number | string | null;
  currency: string | null;
  approval_status: string;
  plan_status: string;
};
type TNA = {
  summary: {
    active_employees: number;
    confirmed_skill_gaps: number;
    assessments_needed: number;
    analysis_status: string;
  };
  department_analysis: Array<{
    department: string;
    employee_count: number;
    confirmed_skill_gaps: number;
    assessments_needed: number;
  }>;
  employee_analysis?: Array<{
    employee_id: number;
    employee_name: string;
    employee_code: string;
    skills: Array<{ skill_name?: string; competency_name?: string; status: string }>;
  }>;
};

async function getJson<T>(path: string): Promise<T> {
  const response = await authenticatedFetch(path);
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body && typeof body === "object" && "detail" in body
      ? body.detail
      : `Unable to load report data (${response.status}).`;
    throw new Error(typeof detail === "string" ? detail : `Unable to load report data (${response.status}).`);
  }
  return body as T;
}

export default function ReportsPage() {
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [tna, setTna] = useState<TNA | null>(null);
  const [frameworks, setFrameworks] = useState<FrameworkVersion[]>([]);
  const [frameworkVersionId, setFrameworkVersionId] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const latestRequest = useRef(0);

  const loadReports = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setLoading(true);
    setError("");
    try {
      const [employeeData, courseData, enrollmentData, planData, tnaData, frameworkData] = await Promise.all([
        getJson<Employee[]>("/api/employees"),
        getJson<Course[]>("/api/courses/"),
        getJson<Enrollment[]>("/api/enrollments/"),
        getJson<Plan[]>("/api/training-plans/"),
        getJson<TNA>(frameworkVersionId
          ? `/api/tna?framework_version_id=${encodeURIComponent(frameworkVersionId)}`
          : "/api/tna"),
        getJson<FrameworkVersion[]>("/api/competency-frameworks/"),
      ]);
      if (requestId !== latestRequest.current) return;
      setEmployees(Array.isArray(employeeData) ? employeeData : []);
      setCourses(Array.isArray(courseData) ? courseData : []);
      setEnrollments(Array.isArray(enrollmentData) ? enrollmentData : []);
      setPlans(Array.isArray(planData) ? planData : []);
      setTna(tnaData);
      setFrameworks(Array.isArray(frameworkData)
        ? frameworkData.filter((framework) => framework.status === "Published")
        : []);
    } catch (reason) {
      if (requestId === latestRequest.current) {
        setError(reason instanceof Error ? reason.message : "Unable to load reports.");
      }
    } finally {
      if (requestId === latestRequest.current) setLoading(false);
    }
  }, [frameworkVersionId]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadReports(), 0);
    return () => {
      window.clearTimeout(timer);
      latestRequest.current += 1;
    };
  }, [loadReports]);

  const employeeNames = useMemo(
    () => new Map(employees.map((employee) => [employee.id, employee.full_name])),
    [employees],
  );
  const courseNames = useMemo(
    () => new Map(courses.map((course) => [course.id, course.course_title])),
    [courses],
  );
  const courseDemand = useMemo(() => {
    const rows = new Map<number, { total: number; completed: number; active: number; progress: number }>();
    for (const enrollment of enrollments) {
      const row = rows.get(enrollment.course_id) ?? { total: 0, completed: 0, active: 0, progress: 0 };
      row.total += 1;
      if (enrollment.status === "Completed") row.completed += 1;
      if (enrollment.status === "In Progress") row.active += 1;
      row.progress += enrollment.progress_percentage;
      rows.set(enrollment.course_id, row);
    }
    return Array.from(rows.entries()).map(([courseId, row]) => ({
      courseId,
      name: courseNames.get(courseId) ?? `Course ${courseId}`,
      ...row,
      averageProgress: Math.round(row.progress / row.total),
    })).sort((left, right) => right.total - left.total);
  }, [courseNames, enrollments]);
  const financialSummary = useMemo(() => {
    const totals = new Map<string, { hours: number; cost: number; plans: number }>();
    for (const plan of plans) {
      const currency = plan.currency?.trim() || "Currency not specified";
      const total = totals.get(currency) ?? { hours: 0, cost: 0, plans: 0 };
      total.hours += Number(plan.estimated_total_hours ?? 0);
      total.cost += Number(plan.estimated_total_cost ?? 0);
      total.plans += 1;
      totals.set(currency, total);
    }
    return Array.from(totals.entries()).map(([currency, total]) => ({ currency, ...total }));
  }, [plans]);
  const completed = enrollments.filter((item) => item.status === "Completed").length;
  const inProgress = enrollments.filter((item) => item.status === "In Progress").length;
  const pending = enrollments.filter((item) => item.approval_status === "Pending").length;

  return (
    <main className="content framework-content">
      <header className="page-heading">
        <div>
          <div className="eyebrow">WORKFORCE INSIGHTS</div>
          <h1>Training reports</h1>
          <p>Company-scoped summaries from current employee, course, plan, enrolment, and deterministic TNA records.</p>
        </div>
        <button onClick={() => void loadReports()} disabled={loading}>{loading ? "Refreshing..." : "Refresh"}</button>
      </header>
      <label className="tna-framework-select">
        TNA basis
        <select value={frameworkVersionId} onChange={(event) => {
          setTna(null);
          setFrameworkVersionId(event.target.value);
        }}>
          <option value="">Legacy requirements and assessments</option>
          {frameworks.map((framework) => (
            <option key={framework.id} value={framework.id}>
              {framework.framework_name} · {framework.version_label}
            </option>
          ))}
        </select>
      </label>
      {error && <div className="framework-alert error" role="alert">{error}</div>}
      {loading && <p className="framework-message">Loading report data...</p>}
      {!loading && !error && <>
        <section className="framework-summary-grid">
          <article className="framework-summary-card"><span>Visible employees</span><strong>{employees.length}</strong></article>
          <article className="framework-summary-card"><span>Course enrolments</span><strong>{enrollments.length}</strong></article>
          <article className="framework-summary-card"><span>Completed / in progress</span><strong>{completed} / {inProgress}</strong></article>
          <article className="framework-summary-card"><span>Pending approval</span><strong>{pending}</strong></article>
          <article className="framework-summary-card"><span>Confirmed skill gaps</span><strong>{tna?.summary.confirmed_skill_gaps ?? "—"}</strong></article>
          <article className="framework-summary-card"><span>Assessments needed</span><strong>{tna?.summary.assessments_needed ?? "—"}</strong></article>
        </section>

        <section className="framework-grid">
          <div className="framework-panel">
            <h2>Training demand by course</h2>
            {courseDemand.length === 0 && <p className="framework-message">No enrolment records are available.</p>}
            {courseDemand.map((row) => (
              <article className="framework-item" key={row.courseId}>
                <strong>{row.name}</strong>
                <span>{row.total} enrolments · {row.active} in progress · {row.completed} completed</span>
                <small>Average recorded progress: {row.averageProgress}%</small>
              </article>
            ))}
          </div>
          <div className="framework-panel">
            <h2>Department competency summary</h2>
            {tna?.department_analysis.map((department) => (
              <article className="framework-item" key={department.department}>
                <strong>{department.department || "Department not specified"}</strong>
                <span>{department.employee_count} employees · {department.confirmed_skill_gaps} confirmed gaps</span>
                <small>{department.assessments_needed} assessments needed</small>
              </article>
            ))}
            {(!tna?.department_analysis || tna.department_analysis.length === 0) && (
              <p className="framework-message">No department-level TNA records are available.</p>
            )}
            {tna && <small>TNA status: {tna.summary.analysis_status}. Missing assessments are reported separately from confirmed gaps.</small>}
          </div>
        </section>

        <section className="framework-grid">
          <div className="framework-panel">
            <h2>Training plan budget and hours</h2>
            {financialSummary.map((summary) => (
              <article className="framework-item" key={summary.currency}>
                <strong>{summary.currency}</strong>
                <span>{summary.plans} plans · {summary.hours.toLocaleString()} estimated hours</span>
                <small>Estimated amount: {summary.cost.toLocaleString()} {summary.currency === "Currency not specified" ? "(currency not specified)" : summary.currency}</small>
              </article>
            ))}
            {plans.length === 0 && <p className="framework-message">No training plans are available.</p>}
          </div>
          <div className="framework-panel">
            <h2>Employee training progress</h2>
            {enrollments.slice(0, 40).map((enrollment) => (
              <article className="framework-item" key={enrollment.enrollment_id}>
                <strong>{employeeNames.get(enrollment.employee_id) ?? `Employee ${enrollment.employee_id}`}</strong>
                <span>{courseNames.get(enrollment.course_id) ?? `Course ${enrollment.course_id}`} · {enrollment.status}</span>
                <small>{enrollment.progress_percentage}% progress</small>
              </article>
            ))}
            {enrollments.length > 40 && <p className="framework-message">Showing the latest 40 visible enrolments.</p>}
            {enrollments.length === 0 && <p className="framework-message">No employee training records are available.</p>}
          </div>
        </section>
      </>}
    </main>
  );
}
