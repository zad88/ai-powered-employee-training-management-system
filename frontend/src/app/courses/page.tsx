"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { authenticatedFetch } from "../../lib/api";
import { useAuth } from "../../components/auth-provider";

type Course = {
  id: number;
  course_id: string;
  course_title: string;
  course_description: string | null;
  course_category: string;
  course_duration_hours: number;
  course_provider: string | null;
  trainer_names: string | null;
  delivery_mode: string;
  is_active: boolean;
  target_job_levels: string | null;
  prerequisites: string | null;
  has_assessment: boolean;
  provides_certificate: boolean;
  assessment_type: string;
  course_cost: number | null;
  currency: string | null;
};

type CourseForm = {
  course_id: string;
  course_title: string;
  course_description: string;
  course_category: string;
  course_duration_hours: string;
  course_provider: string;
  trainer_names: string;
  delivery_mode: string;
  target_job_levels: string;
  prerequisites: string;
  has_assessment: boolean;
  provides_certificate: boolean;
  assessment_type: string;
  course_cost: string;
  currency: string;
};

const emptyForm: CourseForm = {
  course_id: "",
  course_title: "",
  course_description: "",
  course_category: "Technical",
  course_duration_hours: "",
  course_provider: "",
  trainer_names: "",
  delivery_mode: "Classroom",
  target_job_levels: "",
  prerequisites: "",
  has_assessment: false,
  provides_certificate: false,
  assessment_type: "None",
  course_cost: "",
  currency: "",
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await authenticatedFetch(path, init);
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!response.ok) {
    const detail = typeof body === "object" && body !== null && "detail" in body
      ? body.detail
      : body;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status}).`);
  }
  return body as T;
}

export default function CoursesPage() {
  const { activeMembership } = useAuth();
  const canManage = activeMembership?.role === "Training Manager";
  const [courses, setCourses] = useState<Course[]>([]);
  const [form, setForm] = useState<CourseForm>(emptyForm);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadCourses = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await request<Course[]>("/api/courses?active_only=false");
      setCourses(Array.isArray(data) ? data : []);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load courses.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadCourses(), 0);
    return () => window.clearTimeout(timer);
  }, [loadCourses]);

  function editCourse(course: Course) {
    setEditingId(course.id);
    setForm({
      course_id: course.course_id,
      course_title: course.course_title,
      course_description: course.course_description ?? "",
      course_category: course.course_category,
      course_duration_hours: String(course.course_duration_hours),
      course_provider: course.course_provider ?? "",
      trainer_names: course.trainer_names ?? "",
      delivery_mode: course.delivery_mode,
      target_job_levels: course.target_job_levels ?? "",
      prerequisites: course.prerequisites ?? "",
      has_assessment: course.has_assessment,
      provides_certificate: course.provides_certificate,
      assessment_type: course.assessment_type,
      course_cost: course.course_cost === null ? "" : String(course.course_cost),
      currency: course.currency ?? "",
    });
    setError("");
    setNotice("");
  }

  function cancelEdit() {
    setEditingId(null);
    setForm(emptyForm);
  }

  async function saveCourse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    const payload = {
      ...form,
      course_id: form.course_id.trim(),
      course_title: form.course_title.trim(),
      course_description: form.course_description.trim() || null,
      course_category: form.course_category.trim(),
      course_duration_hours: Number(form.course_duration_hours),
      course_provider: form.course_provider.trim() || null,
      trainer_names: form.trainer_names.trim() || null,
      delivery_mode: form.delivery_mode.trim(),
      target_job_levels: form.target_job_levels.trim() || null,
      prerequisites: form.prerequisites.trim() || null,
      assessment_type: form.assessment_type.trim() || "None",
      course_cost: form.course_cost === "" ? null : Number(form.course_cost),
      currency: form.currency.trim() || null,
    };
    if (editingId !== null) delete (payload as Partial<typeof payload>).course_id;
    try {
      await request(
        editingId === null ? "/api/courses/" : `/api/courses/${editingId}`,
        {
          method: editingId === null ? "POST" : "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
      );
      setNotice(editingId === null ? "Course added to the company catalogue." : "Course details updated.");
      cancelEdit();
      await loadCourses();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save the course.");
    } finally {
      setSaving(false);
    }
  }

  async function setCourseActive(course: Course, isActive: boolean) {
    setError("");
    setNotice("");
    try {
      await request(`/api/courses/${course.id}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: isActive }),
      });
      setNotice(isActive ? "Course activated." : "Course deactivated.");
      await loadCourses();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update course status.");
    }
  }

  const filteredCourses = courses.filter((course) => {
    const query = search.trim().toLocaleLowerCase();
    const category = course.course_category.trim().toLowerCase();
    const matchesCategory = categoryFilter === "all" ||
      (categoryFilter === "other"
        ? category !== "technical" && category !== "soft skills"
        : category === categoryFilter);
    const matchesSearch = !query || [
      course.course_title,
      course.course_id,
      course.course_category,
      course.course_provider ?? "",
      course.trainer_names ?? "",
    ].some((value) => value.toLocaleLowerCase().includes(query));
    return matchesCategory && matchesSearch;
  });

  return (
    <main className="content framework-content">
      <header className="page-heading">
        <div>
          <div className="eyebrow">TRAINING CATALOGUE</div>
          <h1>Company courses</h1>
          <p>Course titles may repeat. Duration and cost remain per catalogue record; currency is optional and is never inferred.</p>
        </div>
        <button onClick={() => void loadCourses()} disabled={loading}>
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </header>

      {error && <div className="framework-alert error" role="alert">{error}</div>}
      {notice && <div className="framework-alert success" role="status">{notice}</div>}

      {canManage && (
        <section className="framework-panel">
          <h2>{editingId === null ? "Add a course" : "Edit course"}</h2>
          <form className="framework-form" onSubmit={saveCourse}>
            <label>Internal course ID<input value={form.course_id} onChange={(event) => setForm({ ...form, course_id: event.target.value })} required disabled={editingId !== null} maxLength={100} /></label>
            <label>Course title<input value={form.course_title} onChange={(event) => setForm({ ...form, course_title: event.target.value })} required minLength={2} maxLength={200} /></label>
            <label>Category<input value={form.course_category} onChange={(event) => setForm({ ...form, course_category: event.target.value })} required /></label>
            <label>Duration (hours)<input type="number" min="0.01" step="0.01" value={form.course_duration_hours} onChange={(event) => setForm({ ...form, course_duration_hours: event.target.value })} required /></label>
            <label>Provider<input value={form.course_provider} onChange={(event) => setForm({ ...form, course_provider: event.target.value })} maxLength={150} /></label>
            <label>Trainer(s)<input value={form.trainer_names} onChange={(event) => setForm({ ...form, trainer_names: event.target.value })} maxLength={1000} /></label>
            <label>Delivery style<input value={form.delivery_mode} onChange={(event) => setForm({ ...form, delivery_mode: event.target.value })} required maxLength={30} /></label>
            <label>Target job levels<input value={form.target_job_levels} onChange={(event) => setForm({ ...form, target_job_levels: event.target.value })} maxLength={300} /></label>
            <label>Cost<input type="number" min="0" step="0.01" value={form.course_cost} onChange={(event) => setForm({ ...form, course_cost: event.target.value })} /></label>
            <label>Currency (only if supplied)<input value={form.currency} onChange={(event) => setForm({ ...form, currency: event.target.value })} maxLength={10} /></label>
            <label>Assessment type<input value={form.assessment_type} onChange={(event) => setForm({ ...form, assessment_type: event.target.value })} maxLength={50} /></label>
            <label>Description<textarea value={form.course_description} onChange={(event) => setForm({ ...form, course_description: event.target.value })} /></label>
            <label>Prerequisites<textarea value={form.prerequisites} onChange={(event) => setForm({ ...form, prerequisites: event.target.value })} /></label>
            <label className="framework-checkbox"><input type="checkbox" checked={form.has_assessment} onChange={(event) => setForm({ ...form, has_assessment: event.target.checked })} /> Includes assessment</label>
            <label className="framework-checkbox"><input type="checkbox" checked={form.provides_certificate} onChange={(event) => setForm({ ...form, provides_certificate: event.target.checked })} /> Provides certificate</label>
            <div className="client-import-actions">
              <button disabled={saving}>{saving ? "Saving..." : editingId === null ? "Add course" : "Save changes"}</button>
              {editingId !== null && <button className="secondary" type="button" onClick={cancelEdit} disabled={saving}>Cancel</button>}
            </div>
          </form>
        </section>
      )}

      <section className="framework-panel">
        <div className="framework-panel-heading">
          <div>
            <h2>Course catalogue</h2>
            <p>{filteredCourses.length} of {courses.length} records · inactive courses are shown for traceability</p>
            <p>Skill type uses the course&apos;s saved category.</p>
          </div>
          <div className="client-import-actions">
            <input type="search" aria-label="Search courses" placeholder="Search title, provider, trainer, category..." value={search} onChange={(event) => setSearch(event.target.value)} />
            <select aria-label="Filter by skill type" value={categoryFilter} onChange={(event) => setCategoryFilter(event.target.value)}>
              <option value="all">All skill types</option>
              <option value="technical">Technical</option>
              <option value="soft skills">Soft skills</option>
              <option value="other">Other categories</option>
            </select>
          </div>
        </div>
        {loading && <p className="framework-message">Loading courses...</p>}
        {!loading && filteredCourses.map((course) => (
          <article className="framework-item" key={course.id}>
            <div className="framework-panel-heading">
              <strong>{course.course_title}</strong>
              <span>{course.is_active ? "Active" : "Inactive"} · {course.course_category} · {course.delivery_mode}</span>
            </div>
            <span>Catalogue ID: {course.course_id} · {course.course_duration_hours} hours</span>
            <span>
              Provider: {course.course_provider ?? "Not specified"}
              {" · "}Trainer(s): {course.trainer_names ?? "Not specified"}
            </span>
            <span>
              Cost: {course.course_cost === null ? "Not specified" : course.course_cost}
              {course.currency ? ` ${course.currency}` : ""}
              {" · "}Certificate: {course.provides_certificate ? "Yes" : "No"}
            </span>
            {course.course_description && <p>{course.course_description}</p>}
            {canManage && (
              <div className="client-import-actions">
                <button className="secondary" onClick={() => editCourse(course)}>Edit</button>
                <button
                  className="secondary"
                  onClick={() => void setCourseActive(course, !course.is_active)}
                >
                  {course.is_active ? "Deactivate" : "Activate"}
                </button>
              </div>
            )}
          </article>
        ))}
        {!loading && filteredCourses.length === 0 && (
          <p className="framework-message">No courses match these filters.</p>
        )}
      </section>
    </main>
  );
}
