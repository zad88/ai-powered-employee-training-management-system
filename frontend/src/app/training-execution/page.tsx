"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { authenticatedFetch } from "../../lib/api";
import { useAuth } from "../../components/auth-provider";

type Employee = { id: number; employee_id: string; full_name: string };
type Course = { id: number; course_title: string; course_duration_hours: number; provides_certificate: boolean };
type TrainingPlan = { plan_id: number; employee_id: number; plan_status: string; approval_status: string };
type PlanCourse = { plan_course_id: number; course_id: number; sequence_order: number };
type Session = {
  session_id: number;
  course_id: number;
  session_name: string | null;
  start_datetime: string;
  end_datetime: string;
  registration_deadline: string;
  session_status: string;
  trainer_name: string | null;
  location_type: string;
  location_details: string | null;
};
type Enrollment = {
  enrollment_id: number;
  employee_id: number;
  course_id: number;
  session_id: number;
  plan_course_id: number | null;
  status: string;
  approval_status: string;
  progress_percentage: number;
  failure_reason: string | null;
  withdrawal_reason: string | null;
};
type Attendance = {
  attendance_id: number;
  session_id: number;
  employee_id: number;
  attendance_status: string;
  check_in_time: string | null;
  check_out_time: string | null;
};
type Certificate = { id: number; enrollment_id: number; certificate_number: string | null; certificate_uri: string | null };
type Feedback = { feedback_id: number; session_id: number; training_rating: number; feedback_comments: string | null };
type Assessment = { assessment_id: number; enrollment_id: number; attempt_number: number; assessment_score: number | null; assessment_result: string };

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

export default function TrainingExecutionPage() {
  const { activeMembership } = useAuth();
  const role = activeMembership?.role;
  const canManage = role === "Training Manager";
  const canReview = canManage || role === "Director" || role === "Manager";
  const canRequestEnrollment = canManage || role === "Manager" || role === "Employee";
  const canAssess = canManage || role === "Manager";
  const canManageAttendance = canManage || role === "Manager";
  const canCheckIn = canManageAttendance || role === "Employee";
  const canManageEnrollment = canManage || role === "Manager";
  const canFailEnrollment = canManageEnrollment || role === "Director";
  const canSubmitFeedback = canManage || role === "Employee";
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [plans, setPlans] = useState<TrainingPlan[]>([]);
  const [planCourses, setPlanCourses] = useState<PlanCourse[]>([]);
  const [planId, setPlanId] = useState("");
  const [planCourseId, setPlanCourseId] = useState("");
  const [attendance, setAttendance] = useState<Attendance[]>([]);
  const [certificates, setCertificates] = useState<Certificate[]>([]);
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [feedback, setFeedback] = useState<Feedback[]>([]);
  const [enrollmentEmployeeId, setEnrollmentEmployeeId] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [courseId, setCourseId] = useState("");
  const [sessionName, setSessionName] = useState("");
  const [startDateTime, setStartDateTime] = useState("");
  const [endDateTime, setEndDateTime] = useState("");
  const [deadline, setDeadline] = useState("");
  const [trainerName, setTrainerName] = useState("");
  const [locationType, setLocationType] = useState("Classroom");
  const [locationDetails, setLocationDetails] = useState("");
  const [maxParticipants, setMaxParticipants] = useState("");
  const [selectedEnrollmentId, setSelectedEnrollmentId] = useState("");
  const [assessmentAttempt, setAssessmentAttempt] = useState("1");
  const [assessmentScore, setAssessmentScore] = useState("");
  const [assessmentResult, setAssessmentResult] = useState("");
  const [assessmentComments, setAssessmentComments] = useState("");
  const [certificateNumber, setCertificateNumber] = useState("");
  const [certificateUri, setCertificateUri] = useState("");
  const [feedbackSessionId, setFeedbackSessionId] = useState("");
  const [feedbackEmployeeId, setFeedbackEmployeeId] = useState("");
  const [trainingRating, setTrainingRating] = useState("5");
  const [trainerRating, setTrainerRating] = useState("");
  const [relevanceRating, setRelevanceRating] = useState("");
  const [feedbackComments, setFeedbackComments] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [employeeData, courseData, sessionData, enrollmentData, attendanceData, certificateData, assessmentData, feedbackData, planData] = await Promise.all([
        request<Employee[]>("/api/employees"),
        request<Course[]>("/api/courses/"),
        request<Session[]>("/api/course-sessions/"),
        request<Enrollment[]>("/api/enrollments/"),
        request<Attendance[]>("/api/session-attendance/"),
        request<Certificate[]>("/api/course-certificates/"),
        request<Assessment[]>("/api/enrollment-assessments/"),
        request<Feedback[]>("/api/session-feedback/"),
        request<TrainingPlan[]>("/api/training-plans/"),
      ]);
      setEmployees(Array.isArray(employeeData) ? employeeData : []);
      setCourses(Array.isArray(courseData) ? courseData : []);
      setSessions(Array.isArray(sessionData) ? sessionData : []);
      setEnrollments(Array.isArray(enrollmentData) ? enrollmentData : []);
      setAttendance(Array.isArray(attendanceData) ? attendanceData : []);
      setCertificates(Array.isArray(certificateData) ? certificateData : []);
      setAssessments(Array.isArray(assessmentData) ? assessmentData : []);
      setFeedback(Array.isArray(feedbackData) ? feedbackData : []);
      setPlans(Array.isArray(planData) ? planData : []);
      setEnrollmentEmployeeId((current) =>
        current || String(activeMembership?.employee_id ?? employeeData[0]?.id ?? ""),
      );
      setSessionId((current) => current || String(sessionData[0]?.session_id ?? ""));
      setCourseId((current) => current || String(courseData[0]?.id ?? ""));
      setFeedbackSessionId((current) => current || String(sessionData[0]?.session_id ?? ""));
      setFeedbackEmployeeId((current) =>
        current || String(activeMembership?.employee_id ?? employeeData[0]?.id ?? ""),
      );
      setSelectedEnrollmentId((current) => current || String(enrollmentData[0]?.enrollment_id ?? ""));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load training execution data.");
    } finally {
      setLoading(false);
    }
  }, [activeMembership?.employee_id]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadData(), 0);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  useEffect(() => {
    let active = true;
    if (!planId) return;
    request<PlanCourse[]>(`/api/plan-courses/?plan_id=${encodeURIComponent(planId)}`)
      .then((items) => {
        if (active) setPlanCourses(items);
      })
      .catch((reason) => {
        if (active) setError(reason instanceof Error ? reason.message : "Unable to load plan courses.");
      });
    return () => { active = false; };
  }, [planId]);

  async function mutate(path: string, method: string, payload?: unknown, successMessage = "Training record updated.") {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await request(path, {
        method,
        headers: payload === undefined ? undefined : { "Content-Type": "application/json" },
        body: payload === undefined ? undefined : JSON.stringify(payload),
      });
      setNotice(successMessage);
      await loadData();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update training record.");
    } finally {
      setSaving(false);
    }
  }

  async function createSession(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const session = await request<Session>("/api/course-sessions/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          course_id: Number(courseId),
          session_name: sessionName.trim() || null,
          start_datetime: startDateTime,
          end_datetime: endDateTime,
          registration_deadline: deadline,
          trainer_name: trainerName.trim() || null,
          location_type: locationType.trim(),
          location_details: locationDetails.trim() || null,
          max_participants: maxParticipants === "" ? null : Number(maxParticipants),
        }),
      });
      setNotice("Course session scheduled.");
      setSessionId(String(session.session_id));
      setFeedbackSessionId(String(session.session_id));
      await loadData();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to create course session.");
    } finally {
      setSaving(false);
    }
  }

  async function requestEnrollment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sessionId || !enrollmentEmployeeId || !planCourseId) return;
    await mutate("/api/enrollments/", "POST", {
      employee_id: Number(enrollmentEmployeeId),
      session_id: Number(sessionId),
      plan_course_id: Number(planCourseId),
    }, "Enrollment request submitted.");
  }

  async function recordAttendance(enrollment: Enrollment) {
    await mutate("/api/session-attendance/", "POST", {
      session_id: enrollment.session_id,
      employee_id: enrollment.employee_id,
      attendance_status: "Pending",
    }, "Attendance record created.");
  }

  async function createAssessment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedEnrollmentId || !assessmentResult.trim()) return;
    await mutate("/api/enrollment-assessments/", "POST", {
      enrollment_id: Number(selectedEnrollmentId),
      attempt_number: Number(assessmentAttempt),
      assessment_score: assessmentScore === "" ? null : Number(assessmentScore),
      assessment_result: assessmentResult.trim(),
      assessor_comments: assessmentComments.trim() || null,
    }, "Course assessment recorded.");
    setAssessmentComments("");
  }

  async function issueCertificate(enrollment: Enrollment) {
    await mutate(
      `/api/course-certificates/enrollments/${enrollment.enrollment_id}`,
      "POST",
      {
        certificate_number: certificateNumber.trim() || null,
        certificate_uri: certificateUri.trim() || null,
      },
      "Certificate issued.",
    );
    setCertificateNumber("");
    setCertificateUri("");
  }

  async function submitFeedback(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!feedbackSessionId || !feedbackEmployeeId) return;
    await mutate(`/api/session-feedback/?employee_id=${Number(feedbackEmployeeId)}`, "POST", {
      session_id: Number(feedbackSessionId),
      training_rating: Number(trainingRating),
      trainer_rating: trainerRating === "" ? null : Number(trainerRating),
      content_relevance_rating: relevanceRating === "" ? null : Number(relevanceRating),
      feedback_comments: feedbackComments.trim() || null,
    }, "Session feedback submitted.");
    setFeedbackComments("");
  }

  function cancelSession(session: Session) {
    const reason = window.prompt("Enter the reason for cancelling this session:");
    if (!reason?.trim()) return;
    void mutate(
      `/api/course-sessions/${session.session_id}/cancel`,
      "PUT",
      { cancellation_reason: reason.trim() },
      "Session cancelled.",
    );
  }

  function employeeName(id: number) {
    return employees.find((employee) => employee.id === id)?.full_name ?? `Employee ${id}`;
  }

  function courseName(id: number) {
    return courses.find((course) => course.id === id)?.course_title ?? `Course ${id}`;
  }

  const selectedSession = sessions.find((session) => String(session.session_id) === sessionId);
  const selectedPlanCourse = planCourses.find((item) => String(item.plan_course_id) === planCourseId);
  const eligiblePlans = plans.filter((plan) =>
    plan.employee_id === Number(enrollmentEmployeeId)
    && plan.approval_status === "Approved"
    && ["Approved", "Active"].includes(plan.plan_status),
  );

  return (
    <main className="content framework-content">
      <header className="page-heading">
        <div>
          <div className="eyebrow">TRAINING DELIVERY</div>
          <h1>Sessions, enrolments, and completion</h1>
          <p>Track delivery records explicitly. Attendance and course completion do not create or approve competency assessments.</p>
        </div>
        <button onClick={() => void loadData()} disabled={loading}>{loading ? "Refreshing..." : "Refresh"}</button>
      </header>
      {error && <div className="framework-alert error" role="alert">{error}</div>}
      {notice && <div className="framework-alert success" role="status">{notice}</div>}

      {canManage && (
        <section className="framework-panel">
          <h2>Schedule a course session</h2>
          <form className="framework-form" onSubmit={createSession}>
            <label>
              Active course
              <select value={courseId} onChange={(event) => setCourseId(event.target.value)} required>
                <option value="">Select a course</option>
                {courses.map((course) => <option key={course.id} value={course.id}>{course.course_title}</option>)}
              </select>
            </label>
            <label>Session name<input value={sessionName} onChange={(event) => setSessionName(event.target.value)} maxLength={150} /></label>
            <label>Start<input type="datetime-local" value={startDateTime} onChange={(event) => setStartDateTime(event.target.value)} required /></label>
            <label>End<input type="datetime-local" value={endDateTime} onChange={(event) => setEndDateTime(event.target.value)} required /></label>
            <label>Registration deadline<input type="datetime-local" value={deadline} onChange={(event) => setDeadline(event.target.value)} required /></label>
            <label>Trainer<input value={trainerName} onChange={(event) => setTrainerName(event.target.value)} maxLength={150} /></label>
            <label>Delivery location type<input value={locationType} onChange={(event) => setLocationType(event.target.value)} required maxLength={30} /></label>
            <label>Location details<input value={locationDetails} onChange={(event) => setLocationDetails(event.target.value)} /></label>
            <label>Maximum participants<input type="number" min="1" value={maxParticipants} onChange={(event) => setMaxParticipants(event.target.value)} /></label>
            <button disabled={saving || !courses.length}>Schedule session</button>
          </form>
        </section>
      )}

      <section className="framework-grid">
        <div className="framework-panel">
          <div className="framework-panel-heading"><h2>Sessions</h2><span>{sessions.length}</span></div>
          {sessions.map((session) => (
            <button
              type="button"
              className={`client-import-batch${session.session_id === Number(sessionId) ? " selected" : ""}`}
              key={session.session_id}
              onClick={() => {
                setSessionId(String(session.session_id));
                setFeedbackSessionId(String(session.session_id));
              }}
            >
              <strong>{session.session_name || courseName(session.course_id)}</strong>
              <span>{session.session_status} · {session.start_datetime.slice(0, 16).replace("T", " ")}</span>
              <small>{session.trainer_name ?? "Trainer not specified"} · {session.location_type}</small>
            </button>
          ))}
          {!loading && sessions.length === 0 && <p className="framework-message">No sessions are scheduled.</p>}
          {canManage && selectedSession && !["Completed", "Cancelled"].includes(selectedSession.session_status) && (
            <div className="framework-assessment-actions">
              {selectedSession.session_status === "Scheduled" && (
                <button disabled={saving} onClick={() => void mutate(
                  `/api/course-sessions/${selectedSession.session_id}/status`,
                  "PATCH",
                  { session_status: "In Progress" },
                  "Session marked in progress.",
                )}>Start session</button>
              )}
              <button disabled={saving} onClick={() => void mutate(
                `/api/course-sessions/${selectedSession.session_id}/completion`,
                "PUT",
                {
                  completion_status: "Completed",
                  completion_date: new Date().toISOString(),
                },
                "Session marked completed.",
              )}>Complete session</button>
              <button className="secondary" disabled={saving} onClick={() => cancelSession(selectedSession)}>Cancel session</button>
            </div>
          )}
        </div>

        {canRequestEnrollment && <div className="framework-panel">
          <h2>Request enrolment</h2>
          <form className="framework-form" onSubmit={requestEnrollment}>
            <label>
              Employee
              <select value={enrollmentEmployeeId} onChange={(event) => {
                setEnrollmentEmployeeId(event.target.value);
                setPlanId("");
                setPlanCourseId("");
                setPlanCourses([]);
              }} required>
                <option value="">Select an employee</option>
                {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name} · {employee.employee_id}</option>)}
              </select>
            </label>
            <label>
              Approved training plan
              <select value={planId} onChange={(event) => {
                setPlanId(event.target.value);
                setPlanCourseId("");
                setPlanCourses([]);
              }} required>
                <option value="">Select an approved plan</option>
                {eligiblePlans.map((plan) => (
                  <option key={plan.plan_id} value={plan.plan_id}>
                    Plan {plan.plan_id} · {plan.plan_status}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Course in plan
              <select value={planCourseId} onChange={(event) => {
                setPlanCourseId(event.target.value);
                setSessionId("");
              }} required>
                <option value="">Select a plan course</option>
                {planCourses.map((item) => (
                  <option key={item.plan_course_id} value={item.plan_course_id}>
                    {item.sequence_order}. {courseName(item.course_id)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Scheduled session
              <select value={sessionId} onChange={(event) => setSessionId(event.target.value)} required>
                <option value="">Select a session</option>
                {sessions.filter((session) =>
                  session.session_status === "Scheduled"
                  && session.course_id === selectedPlanCourse?.course_id
                ).map((session) => (
                  <option key={session.session_id} value={session.session_id}>
                    {courseName(session.course_id)} · {session.start_datetime.slice(0, 10)}
                  </option>
                ))}
              </select>
            </label>
            <button disabled={saving || !selectedPlanCourse || !selectedSession || selectedSession.course_id !== selectedPlanCourse.course_id}>Request enrolment</button>
          </form>
          {!loading && eligiblePlans.length === 0 && <p className="framework-message">This employee has no approved training plan available for enrolment.</p>}
          {selectedSession && <p>Registration deadline: {selectedSession.registration_deadline.replace("T", " ")}</p>}
        </div>}
      </section>

      <section className="framework-panel">
        <h2>Enrolment lifecycle</h2>
        {enrollments.map((enrollment) => {
          const record = attendance.find((item) =>
            item.session_id === enrollment.session_id && item.employee_id === enrollment.employee_id,
          );
          const certificate = certificates.find((item) => item.enrollment_id === enrollment.enrollment_id);
          const course = courses.find((item) => item.id === enrollment.course_id);
          return (
            <article className="framework-item" key={enrollment.enrollment_id}>
              <strong>{employeeName(enrollment.employee_id)} · {courseName(enrollment.course_id)}</strong>
              <span>
                {enrollment.status} · Approval {enrollment.approval_status}
                {" · "}Progress {enrollment.progress_percentage}%
              </span>
              <small>{enrollment.plan_course_id === null ? "Legacy enrolment without a linked plan" : `Plan course ${enrollment.plan_course_id}`}</small>
              {enrollment.failure_reason && <small>Failure: {enrollment.failure_reason}</small>}
              {enrollment.withdrawal_reason && <small>Withdrawal: {enrollment.withdrawal_reason}</small>}
              <div className="framework-assessment-actions">
                {canReview && enrollment.approval_status === "Pending" && (
                  <>
                    <button disabled={saving} onClick={() => void mutate(
                      `/api/enrollments/${enrollment.enrollment_id}/approval`,
                      "PUT",
                      { approval_status: "Approved" },
                      "Enrollment approved.",
                    )}>Approve</button>
                    <button className="secondary" disabled={saving} onClick={() => void mutate(
                      `/api/enrollments/${enrollment.enrollment_id}/approval`,
                      "PUT",
                      { approval_status: "Rejected" },
                      "Enrollment rejected.",
                    )}>Reject</button>
                  </>
                )}
                {["Approved"].includes(enrollment.status) && (canManageEnrollment || role === "Employee") && (
                  <button disabled={saving} onClick={() => void mutate(
                    `/api/enrollments/${enrollment.enrollment_id}/start`,
                    "PATCH",
                    undefined,
                    "Enrollment started.",
                  )}>Start</button>
                )}
                {enrollment.status === "In Progress" && (canManageEnrollment || role === "Employee") && (
                  <>
                    <button className="secondary" disabled={saving} onClick={() => void mutate(
                      `/api/enrollments/${enrollment.enrollment_id}/progress`,
                      "PATCH",
                      { progress_percentage: Math.min(enrollment.progress_percentage + 10, 99) },
                      "Progress updated.",
                    )}>Update progress +10%</button>
                    {canManageEnrollment && <button disabled={saving} onClick={() => void mutate(
                      `/api/enrollments/${enrollment.enrollment_id}/complete`,
                      "PATCH",
                      undefined,
                      "Enrollment completed.",
                    )}>Mark complete</button>}
                    {canFailEnrollment && <button className="secondary" disabled={saving} onClick={() => void mutate(
                      `/api/enrollments/${enrollment.enrollment_id}/fail`,
                      "PATCH",
                      { failure_reason: "Marked failed by an authorized user." },
                      "Enrollment marked failed.",
                    )}>Mark failed</button>}
                  </>
                )}
                {!["Completed", "Withdrawn", "Rejected", "Failed"].includes(enrollment.status) && (canManageEnrollment || role === "Employee") && (
                  <button className="secondary" disabled={saving} onClick={() => void mutate(
                    `/api/enrollments/${enrollment.enrollment_id}/withdraw`,
                    "PATCH",
                    { withdrawal_reason: "Withdrawn by an authorized user." },
                    "Enrollment withdrawn.",
                  )}>Withdraw</button>
                )}
                {canManageAttendance && ["Approved", "In Progress", "Completed"].includes(enrollment.status) && !record && (
                  <button className="secondary" disabled={saving} onClick={() => void recordAttendance(enrollment)}>Create attendance record</button>
                )}
                {record && (
                  <label className="framework-select-label">
                    Attendance · {record.check_in_time ? "Checked in" : "Not checked in"}
                    {canManageAttendance && <select
                        value={record.attendance_status}
                        onChange={(event) => void mutate(
                          `/api/session-attendance/${record.attendance_id}`,
                          "PUT",
                          { attendance_status: event.target.value },
                          "Attendance status updated.",
                        )}
                      >
                        {["Pending", "Present", "Absent", "Late", "Excused"].map((status) => <option key={status}>{status}</option>)}
                      </select>}
                    <div className="client-import-actions">
                      {canCheckIn && !record.check_in_time && <button className="secondary" onClick={() => void mutate(`/api/session-attendance/${record.attendance_id}/check-in`, "PATCH", undefined, "Employee checked in.")}>Check in</button>}
                      {canCheckIn && record.check_in_time && !record.check_out_time && <button className="secondary" onClick={() => void mutate(`/api/session-attendance/${record.attendance_id}/check-out`, "PATCH", undefined, "Employee checked out.")}>Check out</button>}
                    </div>
                  </label>
                )}
                {enrollment.status === "Completed" && course?.provides_certificate && (
                  certificate
                    ? <small>Certificate issued: {certificate.certificate_number ?? "No number supplied"}</small>
                    : canManage && <>
                      <input aria-label="Certificate number" placeholder="Certificate number (optional)" value={certificateNumber} onChange={(event) => setCertificateNumber(event.target.value)} />
                      <input aria-label="Certificate URI" placeholder="Certificate URI (optional)" value={certificateUri} onChange={(event) => setCertificateUri(event.target.value)} />
                      <button className="secondary" disabled={saving} onClick={() => void issueCertificate(enrollment)}>Issue certificate</button>
                    </>
                )}
                {canAssess && ["In Progress", "Completed"].includes(enrollment.status) && (
                  <button className="secondary" onClick={() => setSelectedEnrollmentId(String(enrollment.enrollment_id))}>
                    Record/view assessment
                  </button>
                )}
              </div>
              {assessments.filter((item) => item.enrollment_id === enrollment.enrollment_id).map((item) => (
                <small key={item.assessment_id}>
                  Attempt {item.attempt_number}: {item.assessment_result}
                  {item.assessment_score === null ? "" : ` · ${item.assessment_score}%`}
                </small>
              ))}
            </article>
          );
        })}
        {!loading && enrollments.length === 0 && <p className="framework-message">No enrolments are available.</p>}
      </section>

      <section className="framework-grid">
        {canAssess && <section className="framework-panel">
          <h2>Course assessment</h2>
          <form className="framework-form" onSubmit={createAssessment}>
            <label>
              Enrollment
              <select value={selectedEnrollmentId} onChange={(event) => setSelectedEnrollmentId(event.target.value)} required>
                <option value="">Select an enrollment</option>
                {enrollments.filter((item) => ["In Progress", "Completed"].includes(item.status)).map((item) => (
                  <option key={item.enrollment_id} value={item.enrollment_id}>#{item.enrollment_id} · {employeeName(item.employee_id)} · {courseName(item.course_id)}</option>
                ))}
              </select>
            </label>
            <label>Attempt number<input type="number" min="1" value={assessmentAttempt} onChange={(event) => setAssessmentAttempt(event.target.value)} required /></label>
            <label>Score (optional)<input type="number" min="0" max="100" step="0.01" value={assessmentScore} onChange={(event) => setAssessmentScore(event.target.value)} /></label>
            <label>Result<input value={assessmentResult} onChange={(event) => setAssessmentResult(event.target.value)} required maxLength={30} /></label>
            <label>Assessor comments<textarea value={assessmentComments} onChange={(event) => setAssessmentComments(event.target.value)} /></label>
            <button disabled={saving}>Record course assessment</button>
          </form>
        </section>}

        {canSubmitFeedback && <section className="framework-panel">
          <h2>Session feedback</h2>
          <form className="framework-form" onSubmit={submitFeedback}>
            {canManage ? (
              <label>
                Employee
                <select value={feedbackEmployeeId} onChange={(event) => setFeedbackEmployeeId(event.target.value)} required>
                  <option value="">Select an employee</option>
                  {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
                </select>
              </label>
            ) : <p>Submitting as {employeeName(Number(feedbackEmployeeId))}</p>}
            <label>
              Session
              <select value={feedbackSessionId} onChange={(event) => setFeedbackSessionId(event.target.value)} required>
                <option value="">Select a session</option>
                {sessions.map((session) => <option key={session.session_id} value={session.session_id}>{courseName(session.course_id)} · {session.start_datetime.slice(0, 10)}</option>)}
              </select>
            </label>
            <label>Training rating<select value={trainingRating} onChange={(event) => setTrainingRating(event.target.value)}>{[1, 2, 3, 4, 5].map((rating) => <option key={rating}>{rating}</option>)}</select></label>
            <label>Trainer rating (optional)<select value={trainerRating} onChange={(event) => setTrainerRating(event.target.value)}><option value="">Not provided</option>{[1, 2, 3, 4, 5].map((rating) => <option key={rating}>{rating}</option>)}</select></label>
            <label>Content relevance (optional)<select value={relevanceRating} onChange={(event) => setRelevanceRating(event.target.value)}><option value="">Not provided</option>{[1, 2, 3, 4, 5].map((rating) => <option key={rating}>{rating}</option>)}</select></label>
            <label>Comments<textarea value={feedbackComments} onChange={(event) => setFeedbackComments(event.target.value)} /></label>
            <button disabled={saving || !feedbackSessionId}>Submit feedback</button>
          </form>
          {feedback.map((item) => (
            <p className="framework-item" key={item.feedback_id}>
              Session #{item.session_id}: rating {item.training_rating}
              {item.feedback_comments ? ` · ${item.feedback_comments}` : ""}
            </p>
          ))}
        </section>}
      </section>
    </main>
  );
}
