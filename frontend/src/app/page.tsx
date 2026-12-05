"use client";

import { useAuth } from "../components/auth-provider";
import Link from "next/link";

const modules = [
  {
    href: "/users",
    title: "User Management",
    description: "Manage company accounts and invitations.",
    stage: "Administration",
    icon: "♙",
  },
  {
    href: "/imports",
    title: "Employee Imports",
    description: "Import employee data, review validation issues and manage corrections.",
    stage: "Data Management",
    icon: "▤",
  },
  {
    href: "/client-imports",
    title: "Client Data Staging",
    description: "Review client workbook data before promoting approved records.",
    stage: "Data Management",
    icon: "▤",
  },
  {
    href: "/employees",
    title: "Employee Management",
    description: "View employee profiles and organizational information.",
    stage: "Definition",
    icon: "♙",
  },
  {
    href: "/frameworks",
    title: "Company Competency Framework",
    description: "Manage company competencies, proficiency scales and framework requirements.",
    stage: "Definition",
    icon: "◇",
  },
  {
    href: "/framework-assessments",
    title: "Framework Assessments",
    description: "Review competency assessments and supporting evidence.",
    stage: "Skills Development",
    icon: "◇",
  },
  {
    href: "/assessments",
    title: "Assessment & Evidence Management",
    description: "Record and review skill assessments and evidence.",
    stage: "Skills Development",
    icon: "◇",
  },
  {
    href: "/job-requirements",
    title: "Job Requirements",
    description: "Define required skills for job positions and review approvals.",
    stage: "Definition",
    icon: "◇",
  },
  {
    href: "/tna",
    title: "Training Need Analysis",
    description: "Review confirmed skill gaps and course recommendations.",
    stage: "TNA",
    icon: "⌕",
  },
  {
    href: "/courses",
    title: "Course Catalogue",
    description: "Manage company courses, prerequisites and delivery methods.",
    stage: "Planning",
    icon: "▣",
  },
  {
    href: "/training-plans",
    title: "Training Planning",
    description: "Create and review draft training plans and approvals.",
    stage: "Planning",
    icon: "▤",
  },
  {
    href: "/training-execution",
    title: "Training Execution",
    description: "Track sessions, enrolments, attendance, completion and feedback.",
    stage: "Execution",
    icon: "▷",
  },
  {
    href: "/reports",
    title: "Reporting & Insights",
    description: "Review summaries of training needs, plans and progress.",
    stage: "Reporting",
    icon: "▥",
  },
];

const agents = [
  {
    title: "Training Needs Analysis",
    status: "Implemented",
    description: "Rule-based gap analysis with optional AI insights. AI requires a configured provider.",
  },
  {
    title: "Course Recommendations & Planning",
    status: "Implemented",
    description: "Rule-based recommendations, optional AI guidance and manager-selected draft plans; no automatic enrolment.",
  },
  {
    title: "Training Execution Agent",
    status: "Planned",
    description: "The execution page is available, but its agent has not been implemented.",
  },
  {
    title: "Reporting Agent",
    status: "Planned",
    description: "The reports page is available, but its agent has not been implemented.",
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

          <div className="section-heading dashboard-section-heading">
            <div>
              <h2>Agent workflows</h2>
              <p>Steps are started separately and require human review. Reliable results depend on reviewed company data.</p>
            </div>
          </div>
          <section className="module-grid" aria-label="Agent workflows">
            {agents.map((agent) => (
              <article className="module-card" key={agent.title}>
                <span className={`module-status${agent.status === "Implemented" ? " available-status" : ""}`}>
                  {agent.status}
                </span>
                <h3>{agent.title}</h3>
                <p>{agent.description}</p>
              </article>
            ))}
          </section>

          <div className="section-heading dashboard-section-heading module-heading">
            <div>
              <h2>System modules</h2>
              <p>Open the available workspace pages.</p>
            </div>
          </div>

          <section className="module-grid">
            {modules.map((module) => (
              <Link href={module.href} className="module-card available-module" key={module.href}>
                <div className="module-card-top">
                  <span className="module-icon">{module.icon}</span>
                  <span className="module-status available-status">Available</span>
                </div>
                <div className="module-stage">{module.stage.toUpperCase()}</div>
                <h3>{module.title}</h3>
                <p>{module.description}</p>
                <div className="module-link">Open module →</div>
              </Link>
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
    { title: "Department training progress", description: "Review department training summaries.", href: "/reports" },
    { title: "Training reports", description: "View training needs and progress reports.", href: "/reports" },
  ],
  Manager: [
    { title: "Team overview", description: "View your direct reports.", href: "/employees" },
    { title: "Team skills", description: "Review team skills and evidence.", href: "/employee-skills" },
    { title: "Team training needs", description: "Review your team's training needs.", href: "/tna" },
    { title: "Team training progress", description: "View available team training reports.", href: "/reports" },
    { title: "Manager actions", description: "Review team assessments.", href: "/assessments" },
  ],
  Employee: [
    { title: "My profile", description: "View your employee profile.", href: "/employees" },
    { title: "My skills", description: "Review your skills and requirements.", href: "/employee-skills" },
    { title: "My assessments", description: "View and submit assessments.", href: "/assessments" },
    { title: "My assigned training", description: "View available training records.", href: "/training-execution" },
    { title: "My progress and feedback", description: "Review training progress and submit feedback.", href: "/training-execution" },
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
