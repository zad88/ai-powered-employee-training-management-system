"use client";

import { useAuth } from "../components/auth-provider";
import Link from "next/link";

const modules = [
  {
    number: "01",
    title: "Employee Management",
    description: "Manage employee profiles, organizational information, roles and imported company data.",
    stage: "Definition",
    status: "Next to implement",
    icon: "♙",
  },
  {
    number: "03",
    title: "Training Need Analysis",
    description: "Identify employee skill gaps using roles, required skills, assessments and performance evidence.",
    stage: "TNA",
    status: "Next to implement",
    icon: "⌕",
  },
  {
    number: "04",
    title: "Course Catalogue",
    description: "Manage company courses, prerequisites, delivery methods and course-to-skill mappings.",
    stage: "Planning",
    status: "Next to implement",
    icon: "▣",
  },
  {
    number: "05",
    title: "Training Planning",
    description: "Generate proposed training plans, review recommendations and manage manager approvals.",
    stage: "Planning",
    status: "Next to implement",
    icon: "▤",
  },
  {
    number: "06",
    title: "Training Execution",
    description: "Manage sessions, enrolments, attendance, completion and employee feedback.",
    stage: "Execution",
    status: "Next to implement",
    icon: "▷",
  },
  {
    number: "07",
    title: "Reporting & Insights",
    description: "Monitor training progress, skill development, completion and organizational insights.",
    stage: "Reporting",
    status: "Next to implement",
    icon: "▥",
  },
];

const stages = [
  { number: "01", name: "Definition", detail: "Employees, roles and skills" },
  { number: "02", name: "Training Need Analysis", detail: "Identify skill gaps" },
  { number: "03", name: "Training Planning", detail: "Recommend and approve courses" },
  { number: "04", name: "Training Execution", detail: "Deliver and track training" },
  { number: "05", name: "Reporting", detail: "Measure training outcomes" },
];

export default function Dashboard() {
  const { activeMembership } = useAuth();
  if (activeMembership && activeMembership.role !== "Training Manager") {
    return <RoleDashboard role={activeMembership.role} />;
  }
  return (
    <main className="app-shell">
      <aside className="sidebar">
        <Link href="/" className="brand">
          <div className="brand-icon">T</div>
          <div>
            <strong>TalentFlow</strong>
            <span>Training Management</span>
          </div>
        </Link>

        <div className="nav-label">WORKSPACE</div>
        <Link href="/" className="nav-item active">▦ <span>Overview</span></Link>
        <a href="/imports" className="nav-item">▤ <span>Employee Imports</span></a>
        <div className="nav-label nav-spaced">MANAGEMENT</div>
        <div className="nav-item">♙ <span>Employees</span></div>
        <a href="/frameworks" className="nav-item">◇ <span>Competency Framework</span></a>
        <div className="nav-item">▣ <span>Courses</span></div>
        <a href="/assessments" className="nav-item">? <span>Assessments</span></a>
        <a href="/job-requirements" className="nav-item">◇ <span>Job Requirements</span></a>
        <a href="/tna" className="nav-item">⌕ <span>Training Needs</span></a>
        <div className="nav-item">▤ <span>Training Plans</span></div>
        <div className="nav-item">▷ <span>Execution</span></div>
        <div className="nav-item">▥ <span>Reports</span></div>

        <div className="sidebar-bottom">
          <div className="user-avatar">TM</div>
          <div>
            <strong>Training Manager</strong>
            <span>Administrator</span>
          </div>
        </div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <div className="breadcrumb">Workspace / Overview</div>
          <div className="topbar-right">
            <span className="system-status"><i /> Application workspace</span>
            <div className="top-avatar">TM</div>
          </div>
        </header>

        <div className="content dashboard-content">
          <div className="page-heading">
            <div>
              <div className="eyebrow">MAIN WORKSPACE</div>
              <h1>Training Management Dashboard</h1>
              <p>Manage your organization&apos;s employee development and training lifecycle.</p>
            </div>
            <span className="workspace-badge">
              {activeMembership?.role ?? "Company member"}
            </span>
          </div>

          <section className="welcome-panel">
            <div>
              <div className="welcome-label">EMPLOYEE DEVELOPMENT PLATFORM</div>
              <h2>Welcome to TalentFlow</h2>
              <p>
                A centralized workspace for identifying skill gaps,
                planning employee development and tracking training outcomes.
              </p>
              <a href="/imports" className="button welcome-button">
                Open employee imports →
              </a>
            </div>
            <div className="welcome-art">
              <div className="art-circle">
                <span>✧</span>
              </div>
            </div>
          </section>

          <div className="section-heading dashboard-section-heading">
            <div>
              <h2>Training lifecycle</h2>
              <p>The five main stages of the system.</p>
            </div>
            <span className="count-pill">5 stages</span>
          </div>

          <section className="lifecycle-grid">
            {stages.map((stage, index) => (
              <div className="lifecycle-card" key={stage.number}>
                <div className="lifecycle-number">{stage.number}</div>
                <div className="lifecycle-title">{stage.name}</div>
                <div className="lifecycle-detail">{stage.detail}</div>
                {index !== stages.length - 1 && (
                  <span className="lifecycle-arrow">→</span>
                )}
              </div>
            ))}
          </section>

          <div className="section-heading dashboard-section-heading module-heading">
            <div>
              <h2>System modules</h2>
              <p>Access the available workspace and explore the planned modules.</p>
            </div>
          </div>

          <section className="module-grid">
            <Link href="/users" className="module-card available-module">
              <div className="module-card-top">
                <span className="module-icon">♙</span>
                <span className="module-status available-status">Available</span>
              </div>
              <div className="module-stage">ADMINISTRATION</div>
              <h3>User Management</h3>
              <p>Manage company accounts and invitations.</p>
              <div className="module-link">Open module →</div>
            </Link>
            <a href="/imports" className="module-card available-module">
              <div className="module-card-top">
                <span className="module-icon">▤</span>
                <span className="module-status available-status">Available</span>
              </div>
              <div className="module-stage">DATA MANAGEMENT</div>
              <h3>Employee Imports</h3>
              <p>Import company employee data, review validation issues and manage corrections.</p>
              <div className="module-link">Open module →</div>
            </a>

            <a href="/frameworks" className="module-card available-module">
              <div className="module-card-top">
                <span className="module-icon">?</span>
                <span className="module-status available-status">Available</span>
              </div>
              <div className="module-stage">DEFINITION</div>
              <h3>Company Competency Framework</h3>
              <p>Manage versioned company competencies, proficiency scales and framework requirements.</p>
              <div className="module-link">Open module ?</div>
            </a>

            <a href="/assessments" className="module-card available-module">
              <div className="module-card-top">
                <span className="module-icon">?</span>
                <span className="module-status available-status">Available</span>
              </div>
              <div className="module-stage">SKILLS DEVELOPMENT</div>
              <h3>Assessment &amp; Evidence Management</h3>
              <p>Record employee skill assessments, review supporting evidence and approve or reject proficiency records.</p>
              <div className="module-link">Open module ?</div>
            </a>

            <a href="/job-requirements" className="module-card available-module">
              <div className="module-card-top">
                <span className="module-icon">◇</span>
                <span className="module-status available-status">Available</span>
              </div>
              <div className="module-stage">DEFINITION</div>
              <h3>Job Requirements</h3>
              <p>Define required skills for each job position and review pending approvals.</p>
              <div className="module-link">Open module →</div>
            </a>

            <a href="/tna" className="module-card available-module">
              <div className="module-card-top">
                <span className="module-icon">⌕</span>
                <span className="module-status available-status">Available</span>
              </div>
              <div className="module-stage">TRAINING NEED ANALYSIS</div>
              <h3>Training Needs Analysis</h3>
              <p>Analyse employee skills, identify confirmed skill gaps and review training needs.</p>
              <div className="module-link">Open module →</div>
            </a>

            {modules.map((module) => (
              <article className="module-card" key={module.number}>
                <div className="module-card-top">
                  <span className="module-icon">{module.icon}</span>
                  <span className="module-status">{module.status}</span>
                </div>
                <div className="module-stage">{module.stage.toUpperCase()}</div>
                <h3>{module.title}</h3>
                <p>{module.description}</p>
                <div className="module-number">MODULE {module.number}</div>
              </article>
            ))}
          </section>

          <footer className="page-footer">
            TalentFlow <span>·</span> AI-Powered Employee Training Management System
          </footer>
        </div>
      </section>
    </main>
  );
}

const roleModules: Record<string, { title: string; description: string; href?: string }[]> = {
  Director: [
    { title: "Organizational overview", description: "Review company training needs.", href: "/tna" },
    { title: "Pending approvals", description: "Review job requirements and assessments.", href: "/job-requirements" },
    { title: "Department training progress", description: "A dedicated progress dashboard is not available yet." },
    { title: "Training reports", description: "A dedicated reporting page is not available yet." },
  ],
  Manager: [
    { title: "Team overview", description: "View your direct reports.", href: "/employees" },
    { title: "Team skills", description: "Review team skills and evidence.", href: "/employee-skills" },
    { title: "Team training needs", description: "Review your team's training needs.", href: "/tna" },
    { title: "Team training progress", description: "A dedicated progress dashboard is not available yet." },
    { title: "Manager actions", description: "Review team assessments.", href: "/assessments" },
  ],
  Employee: [
    { title: "My profile", description: "View your employee profile.", href: "/employees" },
    { title: "My skills", description: "Review your skills and requirements.", href: "/employee-skills" },
    { title: "My assessments", description: "View and submit assessments.", href: "/assessments" },
    { title: "My assigned training", description: "A dedicated training page is not available yet." },
    { title: "My progress and feedback", description: "A dedicated progress page is not available yet." },
  ],
};

function RoleDashboard({ role }: { role: string }) {
  return (
    <main className="content dashboard-content">
      <div className="page-heading">
        <div>
          <div className="eyebrow">MY WORKSPACE</div>
          <h1>{role} Dashboard</h1>
          <p>Access the information available to your role.</p>
        </div>
      </div>
      <section className="module-grid">
        {(roleModules[role] ?? []).map((module) => (
          module.href ? (
            <Link href={module.href} className="module-card available-module" key={module.title}>
              <span className="module-status available-status">Available</span>
              <h2>{module.title}</h2><p>{module.description}</p>
            </Link>
          ) : (
            <article className="module-card" key={module.title}>
              <span className="module-status">Not available yet</span>
              <h2>{module.title}</h2><p>{module.description}</p>
            </article>
          )
        ))}
      </section>
    </main>
  );
}
