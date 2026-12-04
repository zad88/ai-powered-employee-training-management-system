"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { authenticatedFetch } from "../../lib/api";
import { useAuth } from "../../components/auth-provider";

type Employee = { id: number; employee_id: string; full_name: string; job_title: string };
type Course = { id: number; course_title: string; course_duration_hours: number; course_cost: number | null; currency: string | null };
type Plan = {
  plan_id: number;
  employee_id: number;
  plan_status: string;
  approval_status: string;
  plan_start_date: string | null;
  target_completion_date: string | null;
  estimated_total_hours: string | number | null;
  estimated_total_cost: string | number | null;
  currency: string | null;
  approval_comments: string | null;
};
type PlanCourse = {
  plan_course_id: number;
  plan_id: number;
  course_id: number;
  priority: string;
  sequence_order: number;
  recommendation_reason: string | null;
  expected_outcome: string | null;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(path, init);
  const text = await response.text();
  let result: unknown = null;
  try {
    result = text ? JSON.parse(text) : null;
  } catch {
    result = text;
  }
  if (!response.ok) {
    const detail = typeof result === "object" && result !== null && "detail" in result
      ? result.detail
      : result;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status}).`);
  }
  return result as T;
}

export default function TrainingPlansPage() {
  const { activeMembership } = useAuth();
  const membershipEmployeeId = activeMembership?.employee_id;
  const canApprove = activeMembership?.role === "Training Manager" || activeMembership?.role === "Director" || activeMembership?.role === "Manager";
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [planCourses, setPlanCourses] = useState<PlanCourse[]>([]);
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null);
  const [employeeId, setEmployeeId] = useState("");
  const [startDate, setStartDate] = useState("");
  const [targetDate, setTargetDate] = useState("");
  const [estimatedHours, setEstimatedHours] = useState("");
  const [estimatedCost, setEstimatedCost] = useState("");
  const [currency, setCurrency] = useState("");
  const [selectedCourseId, setSelectedCourseId] = useState("");
  const [priority, setPriority] = useState("Medium");
  const [recommendationReason, setRecommendationReason] = useState("");
  const [expectedOutcome, setExpectedOutcome] = useState("");
  const [approvalComment, setApprovalComment] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [planData, employeeData, courseData] = await Promise.all([
        request<Plan[]>("/api/training-plans/"),
        request<Employee[]>("/api/employees"),
        request<Course[]>("/api/courses/"),
      ]);
      setPlans(Array.isArray(planData) ? planData : []);
      setEmployees(Array.isArray(employeeData) ? employeeData : []);
      setCourses(Array.isArray(courseData) ? courseData : []);
      const requestedPlanId = Number(new URLSearchParams(window.location.search).get("plan_id"));
      setSelectedPlanId((current) =>
        current !== null && planData.some((plan) => plan.plan_id === current)
          ? current
          : planData.find((plan) => plan.plan_id === requestedPlanId)?.plan_id ?? planData[0]?.plan_id ?? null,
      );
      if (membershipEmployeeId && employeeData.some((employee) => employee.id === membershipEmployeeId)) {
        setEmployeeId((current) => current || String(membershipEmployeeId));
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load training plans.");
    } finally {
      setLoading(false);
    }
  }, [membershipEmployeeId]);

  const loadPlanCourses = useCallback(async (planId: number) => {
    try {
      const result = await request<PlanCourse[]>(`/api/plan-courses?plan_id=${planId}`);
      setPlanCourses(Array.isArray(result) ? result : []);
    } catch (reason) {
      setPlanCourses([]);
      setError(reason instanceof Error ? reason.message : "Unable to load plan courses.");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadData(), 0);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  useEffect(() => {
    if (selectedPlanId === null) {
      const timer = window.setTimeout(() => setPlanCourses([]), 0);
      return () => window.clearTimeout(timer);
    }
    const timer = window.setTimeout(() => void loadPlanCourses(selectedPlanId), 0);
    return () => window.clearTimeout(timer);
  }, [loadPlanCourses, selectedPlanId]);

  async function createPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!employeeId) {
      setError("Select an employee for this training plan.");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const plan = await request<Plan>("/api/training-plans/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          employee_id: Number(employeeId),
          plan_start_date: startDate || null,
          target_completion_date: targetDate || null,
          estimated_total_hours: estimatedHours === "" ? null : Number(estimatedHours),
          estimated_total_cost: estimatedCost === "" ? null : Number(estimatedCost),
          currency: currency.trim() || null,
        }),
      });
      setNotice("Draft training plan created.");
      setSelectedPlanId(plan.plan_id);
      await loadData();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to create the training plan.");
    } finally {
      setSaving(false);
    }
  }

  async function addCourse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (selectedPlanId === null || !selectedCourseId) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await request("/api/plan-courses/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          plan_id: selectedPlanId,
          course_id: Number(selectedCourseId),
          priority,
          sequence_order: planCourses.length + 1,
          recommendation_reason: recommendationReason.trim() || null,
          expected_outcome: expectedOutcome.trim() || null,
        }),
      });
      setNotice("Course added to the draft plan.");
      setRecommendationReason("");
      setExpectedOutcome("");
      await loadPlanCourses(selectedPlanId);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to add course.");
    } finally {
      setSaving(false);
    }
  }

  async function updatePlanApproval(plan: Plan, approvalStatus: "Approved" | "Rejected") {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await request(`/api/training-plans/${plan.plan_id}/approval`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          approval_status: approvalStatus,
          approval_comments: approvalComment.trim() || null,
        }),
      });
      setNotice(`Training plan ${approvalStatus.toLowerCase()}.`);
      setApprovalComment("");
      await loadData();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to review the plan.");
    } finally {
      setSaving(false);
    }
  }

  async function removeCourse(item: PlanCourse) {
    setError("");
    try {
      await request(`/api/plan-courses/${item.plan_course_id}`, { method: "DELETE" });
      if (selectedPlanId !== null) await loadPlanCourses(selectedPlanId);
      setNotice("Course removed from draft plan.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to remove course.");
    }
  }

  const selectedPlan = plans.find((plan) => plan.plan_id === selectedPlanId);
  const isDraft = selectedPlan?.plan_status === "Draft" && selectedPlan.approval_status === "Pending";

  return (
    <main className="content framework-content">
      <header className="page-heading">
        <div>
          <div className="eyebrow">TRAINING PLANNING</div>
          <h1>Employee training plans</h1>
          <p>Draft, review, and approve plans using existing company courses. Budgets stay in the supplied currency or remain unspecified.</p>
        </div>
        <button onClick={() => void loadData()} disabled={loading}>{loading ? "Refreshing..." : "Refresh"}</button>
      </header>
      {error && <div className="framework-alert error" role="alert">{error}</div>}
      {notice && <div className="framework-alert success" role="status">{notice}</div>}

      <section className="framework-panel">
        <h2>Create a draft plan</h2>
        <form className="framework-form" onSubmit={createPlan}>
          <label>
            Employee
            <select value={employeeId} onChange={(event) => setEmployeeId(event.target.value)} required>
              <option value="">Select an employee</option>
              {employees.map((employee) => (
                <option key={employee.id} value={employee.id}>
                  {employee.full_name} · {employee.employee_id} · {employee.job_title}
                </option>
              ))}
            </select>
          </label>
          <label>Start date<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label>
          <label>Target completion<input type="date" value={targetDate} onChange={(event) => setTargetDate(event.target.value)} /></label>
          <label>Estimated hours<input type="number" min="0" step="0.01" value={estimatedHours} onChange={(event) => setEstimatedHours(event.target.value)} /></label>
          <label>Estimated cost<input type="number" min="0" step="0.01" value={estimatedCost} onChange={(event) => setEstimatedCost(event.target.value)} /></label>
          <label>Currency, if known<input value={currency} onChange={(event) => setCurrency(event.target.value)} maxLength={10} /></label>
          <button disabled={saving || !employees.length}>{saving ? "Saving..." : "Create draft plan"}</button>
        </form>
      </section>

      <section className="framework-grid">
        <div className="framework-panel">
          <div className="framework-panel-heading">
            <h2>Plans</h2>
            <span>{plans.length} total</span>
          </div>
          {loading && <p className="framework-message">Loading plans...</p>}
          {plans.map((plan) => {
            const employee = employees.find((item) => item.id === plan.employee_id);
            return (
              <button
                type="button"
                className={`client-import-batch${selectedPlanId === plan.plan_id ? " selected" : ""}`}
                key={plan.plan_id}
                onClick={() => setSelectedPlanId(plan.plan_id)}
              >
                <strong>{employee?.full_name ?? `Employee ${plan.employee_id}`}</strong>
                <span>Plan #{plan.plan_id} · {plan.plan_status} · {plan.approval_status}</span>
                <small>
                  {plan.plan_start_date ?? "No start date"}
                  {" → "}{plan.target_completion_date ?? "No target date"}
                  {" · Budget: "}{plan.estimated_total_cost ?? "Not specified"}
                  {plan.currency ? ` ${plan.currency}` : ""}
                </small>
              </button>
            );
          })}
          {!loading && plans.length === 0 && <p className="framework-message">No plans are available.</p>}
        </div>

        <div className="framework-panel">
          <h2>Plan detail</h2>
          {!selectedPlan && <p className="framework-message">Select a plan to view its course list.</p>}
          {selectedPlan && (
            <>
              <p>
                {selectedPlan.plan_status} · Approval: {selectedPlan.approval_status}
                {" · "}{selectedPlan.estimated_total_hours ?? "Hours unspecified"} hours
              </p>
              {isDraft && (
                <form className="framework-form" onSubmit={addCourse}>
                  <label>
                    Existing active course
                    <select value={selectedCourseId} onChange={(event) => setSelectedCourseId(event.target.value)} required>
                      <option value="">Select a course</option>
                      {courses.map((course) => <option key={course.id} value={course.id}>{course.course_title}</option>)}
                    </select>
                  </label>
                  <label>Priority<select value={priority} onChange={(event) => setPriority(event.target.value)}><option>Low</option><option>Medium</option><option>High</option></select></label>
                  <label>Reason<textarea value={recommendationReason} onChange={(event) => setRecommendationReason(event.target.value)} /></label>
                  <label>Expected outcome<textarea value={expectedOutcome} onChange={(event) => setExpectedOutcome(event.target.value)} /></label>
                  <button disabled={saving || !courses.length}>Add course</button>
                </form>
              )}
              {planCourses.map((item) => {
                const course = courses.find((candidate) => candidate.id === item.course_id);
                return (
                  <article className="framework-item" key={item.plan_course_id}>
                    <strong>{item.sequence_order}. {course?.course_title ?? `Course ${item.course_id}`}</strong>
                    <span>{item.priority} priority · {course?.course_duration_hours ?? "?"} hours</span>
                    {item.recommendation_reason && <small>{item.recommendation_reason}</small>}
                    {item.expected_outcome && <small>Outcome: {item.expected_outcome}</small>}
                    {isDraft && <button className="secondary" onClick={() => void removeCourse(item)}>Remove from draft</button>}
                  </article>
                );
              })}
              {canApprove && isDraft && (
                <div className="framework-form">
                  <label>Approval comment<textarea value={approvalComment} onChange={(event) => setApprovalComment(event.target.value)} maxLength={500} /></label>
                  <div className="client-import-actions">
                    <button disabled={saving} onClick={() => void updatePlanApproval(selectedPlan, "Approved")}>Approve plan</button>
                    <button className="secondary" disabled={saving} onClick={() => void updatePlanApproval(selectedPlan, "Rejected")}>Reject plan</button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </section>
    </main>
  );
}
