# AI-Powered Employee Training Management System

Company-scoped employee training management with a versioned competency
framework as the authoritative source for competencies and job requirements.
The application supports HR data import, competency assessment, deterministic
Training Needs Analysis (TNA), recommendations from the company course
catalogue, training plans, execution tracking, and operational reports.

## Objectives and workflows

- Maintain company-specific competency framework versions, technical and
  soft-skill scales, competency topics, owners, job-title requirements, career
  tracks, and assessor authorizations.
- Collect employee self-assessments, manager feedback, assessor evaluations,
  evidence, and human review. Approved framework assessments are distinct from
  legacy generic skill records.
- Calculate TNA from approved requirements and eligible assessment evidence.
  Missing requirements or evidence are reported as unknown/incomplete rather
  than treated as confirmed skill gaps.
- Suggest mappings between competencies and existing company courses. AI may
  propose a mapping for review; only approved mappings for active catalogue
  courses are used for recommendations. The system does not generate courses.
- The course catalogue can filter the saved course category as Technical,
  Soft Skills, or Other categories; it does not infer a type from course names.
- Create draft training plans, add catalogue courses, and track plan approval
  and activation. Training execution uses course sessions, enrolments,
  attendance, course assessments, certificates, and feedback.
- Show operational report summaries from records the signed-in user is allowed
  to access. These summaries are not audited financial or compliance exports.

## Implementation status

| Workflow | Status |
| --- | --- |
| Training needs analysis | Rule-based gap analysis and an optional AI insight workflow are implemented. The AI step requires a configured provider; a successful live website run was reported. |
| Course recommendations and planning | Rule-based recommendations and manager-selected pending draft plans are implemented. Optional AI guidance explains and suggests an order for selected recommended courses; it does not change or save the plan. |
| Training execution agent | Not implemented. The application has pages for manually managing sessions, enrolments, attendance, and completion. |
| Reporting agent | Not implemented. The Reports page provides operational summaries from available records. |

These are separate LangGraph workflows, not a fully automated end-to-end
orchestrator. Users start the steps separately and review decisions. The
Overview page distinguishes available application pages from agent status.
Reliable results require verified employee data, approved job requirements,
real reviewed assessments, and approved course-to-skill mappings.

## Architecture and technology

- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, Alembic, and PostgreSQL.
  The API is organized into routers, schemas, database models, services, and
  the TNA agent under `backend/app/`.
- **Frontend:** Next.js App Router, React, and TypeScript under
  `frontend/src/app/`, with shared components and authenticated API helpers.
- **AI:** LangGraph coordinates the TNA insight workflow; LangChain/OpenAI
  support TNA insight selection and course-to-competency suggestions. Backend
  code deterministically calculates official TNA findings and validates AI
  output. AI may select among verified facts for summaries; it does not
  calculate official skill gaps, set competency levels, approve requirements,
  or make HR decisions. AI endpoints require `OPENAI_API_KEY`; deterministic
  workflows do not.
- **Database:** PostgreSQL via `psycopg`, with Alembic migrations. The local
  Compose database uses a pgvector-enabled PostgreSQL image, and `pgvector` is
  a Python dependency; an active document-ingestion or retrieval/RAG workflow
  is not currently wired into the application.
- **Optional integration:** Odoo employee import is read-only and uses the
  existing employee validation and import-review workflow. It is configured
  separately from the main application database.

The Compose file at the repository root starts PostgreSQL only; the backend
and frontend are run as local development processes.

## Repository layout

| Path | Purpose |
| --- | --- |
| `backend/app/api/` | Authenticated API routers |
| `backend/app/db/` | SQLAlchemy models and database setup |
| `backend/app/schemas/` | Request and response schemas |
| `backend/app/services/` | Imports, validation, TNA, and integration services |
| `backend/app/agents/tna/` | LangGraph TNA insight workflow |
| `backend/app/agents/` | Separate TNA, rule-based recommendation, and draft-planning workflows |
| `backend/migrations/` | Alembic migration history |
| `backend/tests/` | Backend API, service, and integration tests |
| `frontend/src/app/` | Next.js pages, including framework, imports, plans, execution, and reports |
| `frontend/src/components/` | Shared frontend components |
| `frontend/tests/` | Node-based frontend component tests |

## Company isolation, roles, and approvals

Application data and imports are scoped to a company. An authenticated user
has a company membership and role; API requests derive company scope from that
membership and apply additional employee/self or manager/direct-report
boundaries where implemented. The supported roles are **Training Manager**,
**Director**, **Manager**, and **Employee**. Training Managers have dedicated
user-management and employee-import tools; Managers generally work within
their reporting scope; Employees use self-service workflows. Available pages
and API operations vary by role.

Approval is workflow-specific: framework assessments, assessor
authorizations, course mappings, and training plans have review or approval
states. Pending course mappings are not used for recommendations. Managers may
approve training plans and enrolments for their direct reports;
Training Managers and Directors retain their company-wide approval scope. The UI
restricts some actions, but role enforcement is not uniform across every
approval API: some endpoints rely on authenticated company membership and
record scope without independently requiring a particular manager role.
Review the API permission for each workflow before exposing it to untrusted
users; UI visibility alone is not an authorization boundary.

## Local development

The following is a Windows PowerShell example. Use a disposable local
development database, not a configured client or production database.

1. Copy `.env.example` to `.env`. Set a unique local `POSTGRES_PASSWORD` and a
   `JWT_SECRET_KEY` of at least 32 characters. Keep `.env` out of source
   control. Set `POSTGRES_DB=training_management` to match the root Compose
   service. If setting `DATABASE_URL`, point it at that same local database
   unless you have separately provisioned another disposable database.
2. Start the local PostgreSQL service:

   ```powershell
   docker compose up -d db
   ```

3. Create and activate a Python environment, then install backend
   requirements:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r backend/requirements.txt
   ```

4. Initialize a fresh local database by passing its URL explicitly. The
   initializer does not fall back to the `.env` database:

   ```powershell
   python -m backend.scripts.initialize_database --database-url "<SQLAlchemy URL for a disposable local database>"
   ```

   For an existing database, back it up, inspect pending migrations, and apply
   them only in a controlled environment with `python -m alembic upgrade head`.
   The historical chain assumes the legacy `companies` and `employees`
   baseline tables; the initializer creates those missing tables for a fresh
   database before applying the chain.

5. Start the backend from the repository root:

   ```powershell
   uvicorn backend.app.main:app --reload
   ```

6. In a second terminal, set `BACKEND_URL` and `FRONTEND_ORIGIN` in
   `frontend/.env.local`, install the locked frontend dependencies, and start
   Next.js:

   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```

   The default local origins are the frontend at `http://localhost:3000` and
   backend at `http://127.0.0.1:8000`. Configure backend `FRONTEND_ORIGINS` to
   include the trusted frontend origin. Production cookie authentication
   requires HTTPS and a configured trusted origin.

Optional capabilities have separate configuration. AI routes require
`OPENAI_API_KEY` and can use `OPENAI_MODEL`. Invitation email requires the
SMTP and invitation URL settings described below. Odoo import requires its
host allowlist and encryption key. Do not place real credentials in the
repository or documentation.

## Tests and checks

### Backend: isolated PostgreSQL setup

Use `docker-compose.test.yml` with Compose project `training-isolated-tests`.
Its only service, `db`, creates `training_isolated_test_db` with database
`training_management_test`, user `training_test_user`, dedicated volume
`training_isolated_tests_pgdata`, and network `training_isolated_tests_network`.
PostgreSQL is published only on `127.0.0.1:55432`. The pinned pgvector image
must already be available locally; Compose will not pull it.

**Never use the development/client or Odoo databases or their containers and
volumes for tests.** A test-suffixed name or different port alone does not
prove that a database server is disposable. Confirm Docker is targeting the
local Docker Desktop instance and that the Compose file still defines only
the test service and dedicated resources before proceeding. The examples
below use one PowerShell session at the repository root.

If the approved test container is already running and its original
`TEST_POSTGRES_PASSWORD` is still available in this session, do not generate
a replacement or start another instance. Verify it as described below, then
configure the URL. Otherwise, start with a fresh session and unused resources.
The first start initializes a new PostgreSQL data directory and test database
in the dedicated empty volume; it does not run project migrations.

Before creating a new instance, the following checks refuse existing resources
and test an exclusive port bind. Stop on any error or collision; do not remove
or reuse the resources. The port check is a snapshot, so Docker's subsequent
bind must also succeed.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    if (Test-Path Env:\TEST_POSTGRES_PASSWORD) {
        throw "Use a fresh PowerShell session for a new test instance."
    }
    if (-not (Test-Path -LiteralPath 'docker-compose.test.yml' -PathType Leaf)) {
        throw "Run this command from the repository root."
    }

    function Assert-NoDockerResource([string] $description, [string[]] $dockerArgs) {
        $found = @(& docker @dockerArgs)
        if ($LASTEXITCODE -ne 0) { throw "Docker check failed: $description" }
        if ($found.Count -ne 0) { throw "Resource collision: $description" }
    }
    Assert-NoDockerResource 'container' @('ps', '-a', '-q', '--filter', 'name=training_isolated_test_db')
    Assert-NoDockerResource 'volume' @('volume', 'ls', '-q', '--filter', 'name=training_isolated_tests_pgdata')
    Assert-NoDockerResource 'network' @('network', 'ls', '-q', '--filter', 'name=training_isolated_tests_network')
    Assert-NoDockerResource 'project containers' @('ps', '-a', '-q', '--filter', 'label=com.docker.compose.project=training-isolated-tests')
    Assert-NoDockerResource 'project volumes' @('volume', 'ls', '-q', '--filter', 'label=com.docker.compose.project=training-isolated-tests')
    Assert-NoDockerResource 'project networks' @('network', 'ls', '-q', '--filter', 'label=com.docker.compose.project=training-isolated-tests')

    $image = 'pgvector/pgvector@sha256:7b822b0aac60967beb1ea5e576b8602c94c300a157d187f385ae3e0da199b90a'
    & docker image inspect --format '{{.Id}}' $image
    if ($LASTEXITCODE -ne 0) { throw "The pinned image is not available locally." }
    $listeners = @(Get-NetTCPConnection -State Listen -ErrorAction Stop |
        Where-Object { $_.LocalPort -eq 55432 })
    if ($listeners.Count) { throw "Port 55432 has a listener." }
    $probe = [System.Net.Sockets.TcpListener]::new(
        [System.Net.IPAddress]::Parse('127.0.0.1'), 55432
    )
    $probe.Server.ExclusiveAddressUse = $true
    try { $probe.Start() } finally { $probe.Stop() }

    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
        $env:TEST_POSTGRES_PASSWORD = [Convert]::ToBase64String($bytes)
    } finally {
        [Array]::Clear($bytes, 0, $bytes.Length)
        $rng.Dispose()
    }
    docker compose -p training-isolated-tests -f docker-compose.test.yml up -d --no-build db
    if ($LASTEXITCODE -ne 0) { throw "Test container startup failed; stop and inspect before proceeding." }
}
```

Keep the generated password in this PowerShell session for testing. Do not
print it, put it in a file, or reuse development or Odoo credentials. Docker
stores it in the test container configuration, which privileged Docker users
can inspect. If startup fails, do not run destructive recovery commands.

Before connecting, inspect **only** the following Docker metadata and stop if
any command fails or any value differs from the expected configuration:

```powershell
docker image inspect --format '{{.Id}}' pgvector/pgvector@sha256:7b822b0aac60967beb1ea5e576b8602c94c300a157d187f385ae3e0da199b90a
docker inspect --format '{{.Name}} {{.State.Status}} {{.Image}}' training_isolated_test_db
docker inspect --format '{{json .Config.Labels}}' training_isolated_test_db
docker inspect --format '{{json .NetworkSettings.Ports}}' training_isolated_test_db
docker inspect --format '{{json .Mounts}}' training_isolated_test_db
docker inspect --format '{{json .NetworkSettings.Networks}}' training_isolated_test_db
docker network inspect --format '{{range .Containers}}{{.Name}} {{end}}' training_isolated_tests_network
```

Confirm the container is running, its image ID matches the pinned local image,
its Compose project label is `training-isolated-tests`, and its only published
port, mount, and network are the dedicated ones listed above. The dedicated
network should contain only the test container. Do not inspect or display the
container environment. This metadata confirms the configured target, not the
database contents.

### Backend: configure and run tests

In the same PowerShell session, percent-encode the password and construct the
URL without displaying it:

```powershell
& {
    if (-not $env:TEST_POSTGRES_PASSWORD) { throw "The test password is missing." }
    $encodedPassword = [System.Uri]::EscapeDataString($env:TEST_POSTGRES_PASSWORD)
    $env:TEST_DATABASE_URL = "postgresql+psycopg2://training_test_user:${encodedPassword}@127.0.0.1:55432/training_management_test"
}
```

Do not print the URL or share unredacted environment values or test output.
The PostgreSQL probe runs only `test_database.py`: it validates the target,
connects, checks `current_database()`, and disposes its engine. It does not
create tables or run migrations. Run it separately when a connection check is
needed:

```powershell
& .\.venv\Scripts\python.exe -m pytest backend\tests\test_database.py -q
```

The full backend suite includes that probe as well as the other backend tests;
many API tests use their own in-memory SQLite fixtures. From the repository
root, run:

```powershell
& .\.venv\Scripts\python.exe -m pytest backend\tests -q
```

`backend/tests/conftest.py` bootstraps the environment before test-module
imports. It disables automatic dotenv loading, clears the application's
`POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` fallback settings and
inherited `PG*` variables, and selects the validated `TEST_DATABASE_URL`.
Dotenv files are read for development-target comparison, not loaded into the
process. Without a test URL, application imports use in-memory SQLite and
the PostgreSQL probe fails before connecting.

The guard accepts local PostgreSQL URLs without query parameters and requires
a database named `test` or ending in `_test`/`-test`; names may contain only
letters, digits, underscores, and hyphens and cannot begin with a hyphen. It
rejects names matching configured development PostgreSQL databases, even across
different ports. It cannot establish which process owns a port, prevent
arbitrary tests or plugins from opening connections, or independently identify
the Odoo database. Verify the container and port before every test run, and use
only trusted pytest plugins.

### Backend: stop the test service

After testing, stop only this Compose service:

```powershell
docker compose -p training-isolated-tests -f docker-compose.test.yml stop db
```

This leaves the dedicated container, network, and volume in place. Keep the
password in the session if you intend to resume that instance. When finished,
remove both session variables without printing them:

```powershell
Remove-Item Env:\TEST_DATABASE_URL -ErrorAction SilentlyContinue
Remove-Item Env:\TEST_POSTGRES_PASSWORD -ErrorAction SilentlyContinue
```

Removing the variables does not remove the volume or reset its database
password. Do not generate a new password and assume it changes an existing
volume. Remove the isolated resources only after separately verifying their
identity and approving the deletion of all test-volume data; never remove
development or Odoo resources.

### Other checks

The database-isolation guard tests do not connect to a database and can be
selected separately:

```powershell
& .\.venv\Scripts\python.exe -m pytest backend\tests\test_database_isolation.py -q
```

`pytest` is not pinned in `backend/requirements.txt`; install it into the
development environment if it is not already available. Run frontend checks
from `frontend/`:

```powershell
npm run lint
npm run build
node --test tests/user-management.test.mjs
```

The Odoo integration tests use mocked responses. A real Odoo connection must
be verified separately against an authorized instance. Migration validation
must use a disposable database; never use the configured client database for
test migrations.

## Authentication configuration

Copy `.env.example` to `.env` for the backend and replace the database
credentials and `JWT_SECRET_KEY` with deployment-specific values. The JWT
secret must contain at least 32 characters and must not be committed.

Configure `FRONTEND_ORIGINS` as a comma-separated list of trusted browser
origins for backend cookie-authenticated requests. Configure `FRONTEND_ORIGIN`
and `BACKEND_URL` in the frontend environment (for example,
`frontend/.env.local`). In production, use HTTPS and set `NODE_ENV=production`;
the authentication cookies will then use the Secure attribute. The backend
rejects cookie-authenticated mutations in production if `FRONTEND_ORIGINS` is
not configured.

## Database and manager-link setup

After backing up an existing database, review pending Alembic migrations and
apply them during a controlled deployment with `python -m alembic upgrade head`.
The checked-in chain assumes that legacy `companies` and `employees` tables
already exist. For a fresh database, use the explicit-target initializer below;
it creates only those missing baseline tables and then runs the full migration
chain. Migration
`82b71d3a9e40` requires exactly one membership per existing user, no duplicate
employee links, and unique emails after trimming and case normalization. It
stops rather than altering conflicting records. Review and resolve conflicts
manually before deployment. The new authentication code requires this migration;
do not deploy it against an older schema. Its downgrade removes invitation,
audit and authentication-version data and can affect active sessions; back up
and review the downgrade before using it.

Manager relationships are company-local and use `manager_internal_id`. Run
`python -m backend.scripts.reconcile_manager_links` to preview existing link
reconciliation; add `--apply` only after reviewing the dry-run output and
backing up the database.

## Training needs analysis

TNA uses approved position requirements and the latest approved, unexpired
assessment dated no later than the analysis date. Missing evidence is unknown,
not a confirmed gap. The analysis reports missing requirement coverage and an
incomplete status when positions lack approved requirements or assessments.
Confirmed gaps cover only configured requirements and are not a complete
measure of employee performance. AI findings and actions are selected from
backend-generated aggregate facts; the AI does not calculate official gaps or
set proficiency levels. The TNA agent can select among validated findings and
actions for summaries. Free-form claims and new official skill requirements
are not generated. Only human-approved course-to-competency mappings are used
for official course recommendations; training plans follow their own approval
state.

## Client competency framework and training workflows

The additive migration `b6c48371fd2a` introduces company-specific, versioned
competency frameworks, separate technical and soft-skill scales, competency
topics, career tracks, assessor authorizations, evidence, and client-workbook
staging provenance. It does not reinterpret existing generic integer skill
assessments or job requirements as client L0-L4 or soft-skill values. Create
and review new framework definitions independently; publish a version only
after its source definitions and authorizations have been checked. Migration
`c9f8d2a17b40` adds competency-specific level definitions and explicit soft-skill
profile requirements.

Framework TNA uses approved framework requirements and approved confirmed
assessments. Missing assessments remain distinct from confirmed skill gaps.
The AI analysis endpoint routes the existing TNA agent through the training
orchestrator. A separate orchestrated, rule-based course recommendation step
matches confirmed gaps to active courses using approved course-skill mappings;
it requires no AI provider and does not create plans or enrollments. A course
match is a candidate for human review, not a guarantee of proficiency. A Training
Manager or an employee's Manager may select recommended courses and explicitly
create a pending draft plan. The selected courses are checked again against
current gaps and approved mappings before saving; the draft does not enroll
anyone or automatically set dates or costs. Users can optionally select courses
and request AI explanations and a suggested priority order before creating a
plan. The server rechecks the selections against current recommendations and
sends the AI provider skill names, course titles, durations and temporary
references, not employee names, emails or IDs. These business details may be
sensitive; obtain the appropriate approval before sending them. AI explanations
may be inaccurate and do not change a plan, course order or approvals. The
rule-based workflows remain available if AI is unavailable. Training
execution and reporting agents are not yet implemented. Incomplete framework
level definitions and missing data are reported as limitations, not as zero
proficiency or proof of no training need.
Competency-specific level definitions take precedence over a scale-level
definition when checking completeness. The TNA and Reports pages allow users
to select a published framework; their legacy option uses legacy requirements
and assessments instead.
The client's Core-point and experience-overlap rules remain disabled until
their exact interpretation is confirmed. AI course-to-competency suggestions
are pending until a human approves them; only approved mappings may be used
for official recommendations. Training attendance, course assessments, and
certificates do not automatically change competency proficiency.

The **Client Data Staging** workflow records workbook checksums, worksheet,
source row, raw values, and review decisions. Managers Only `Catalog` rows can
be promoted to company courses with stable source keys; duplicate titles and
different durations/costs remain distinct, and currency is not inferred.
All Staff is treated as secondary: exact-title company matches are displayed
for review, and a reviewer must explicitly mark each row as already represented
or add it as a distinct course. No primary course is overwritten. Formula
values are not mapped; a reviewer must supply corrected literal values before
promotion.

Client workbook uploads accept `.xlsx`, `.xls`, and `.csv` files up to 20 MiB
and 10,000 rows. The workbook-specific sheet mappings require `.xlsx`; `.xls`
and `.csv` are parsed as generic tabular input and do not receive those
workbook-specific mappings. Select a worksheet when required. Supported
workbook kinds are Skill Matrix, Managers Only, and All Staff. The staged
workflow supports correction, review, comparison of the secondary catalogue,
and explicit promotion; staging alone does not create production records.

Skill Matrix promotion creates a draft framework with separate technical
L0-L4 and soft-skill Level 1-5 scales. Technical points are 0, 1, 4, 8, and 12.
Per-competency level definitions and topic rows retain source provenance;
missing technical L4 definitions remain incomplete. Exact parent-skill matches
are required for topics. Soft job-title requirements are imported as explicit
profile-level requirements. In Job Requirements, a Training Manager can
explicitly map a published profile requirement to a selected job title and
importance; the resulting requirement remains pending until approved. Its
source profile requirement is retained for provenance. Employee job titles
are not changed by this mapping. Migration `8c41d7b6e203` is required for
the source link. Career-track source text is preserved, but its
threshold/experience rules remain unconfirmed and disabled. Assessor rows
promote only as inactive pending authorizations; a company account must be
explicitly linked before a reviewer can approve them. The 14 technical names
without category/level definitions remain pending correction.

Managers Only Reporting rows 3-53 can only be reconciled to an existing
employee by exact company HR Code and exact normalized name; this workbook
does not create employees or infer manager links. Rows 54-57 and summary rows
are excluded. Planning rows remain aggregates and are never converted into
individual enrolments. Blank assessment templates are not imported as evidence.
These controls do not constitute a complete client pilot import; unresolved
identities and source gaps require human follow-up.

The **Training Execution** page uses the existing session and enrollment APIs
for approval, progress, attendance, course assessments, certificates, and
feedback. Scheduled sessions are visible to same-company users so they can be
discovered before enrolment; assignments, attendance, and enrollment details
remain restricted by company and role. New enrolment requests must select an
approved plan course for the employee and a session of that course. Existing
enrolments remain unlinked rather than being automatically assigned to plans;
the database migration must be applied before using the updated API.
The enrolment link is added by migration `df7a891c12e3`.
Enrolment completion currently does not validate attendance or assessment
outcomes; it must not be used as evidence of completion until those rules are
implemented and agreed. **Reports** combines visible employee,
course, enrollment, plan, and deterministic TNA data. Its totals reflect the
current user's permitted records and are not a substitute for an audited
financial export.

## Competency framework authority and ESCO retirement

The company-specific, versioned competency framework is the authoritative
source for client competencies, proficiency levels, job requirements,
assessments, and framework-aware TNA. ESCO occupation browsing, ingestion,
synchronization, and occupation-to-job-title mapping are not part of the active
application. The old `/skills` page redirects to the company framework.

Legacy generic skill, assessment, and requirement records remain supported for
backward compatibility; they are not used to define or populate the client
framework. No ESCO lookup or synchronization is required by framework,
training, planning, execution, or reporting workflows.

Historical Alembic migrations are intentionally unchanged. They create legacy
ESCO tables and nullable source columns on fresh databases, and existing
databases may contain ESCO records. The application no longer maps or accesses
those ESCO tables/columns; they are preserved rather than dropped because their
contents have not been inspected and no database data should be destroyed as
part of this removal. No database migration is required for the application
code change.

To initialize a fresh database, pass its URL explicitly; the initializer never
falls back to the configured `.env` database:

```powershell
python -m backend.scripts.initialize_database --database-url "<explicit disposable development database URL>"
```

The script creates only the legacy baseline `companies` and `employees` tables
when missing, then invokes Alembic through `head`. Existing tables are not
recreated or altered by the bootstrap step. The full migration chain was
validated on a disposable PostgreSQL database from fresh initialization,
re-run against an existing initialized database with a sentinel record, and
downgrade/re-upgrade of `c9f8d2a17b40`. No configured database was used.

## Current limitations

- The company framework contains source definitions that are incomplete;
  notably, some technical competencies lack detailed definitions and missing
  L4 criteria remain marked incomplete. These require client review.
- Test-only framework definitions and demonstration records must not be used
  for real decisions. Review and replace placeholder employee details with
  verified client information before operational use.
- Course records with matching titles and different details require human
  review; a matching title alone does not establish that records are duplicates.
- A successful live website test of optional course guidance was reported;
  deterministic TNA, recommendations, and draft planning do not require an AI
  provider.
- The Core-point promotion threshold and experience-overlap rules remain
  disabled because their interpretation is unconfirmed.
- Some workbook rows are intentionally excluded or left for identity
  reconciliation. Imports must be reviewed; historical planning aggregates
  are not individual enrolments.
- Attendance, course assessment, and certificates do not automatically
  establish competency achievement.
- Odoo synchronization is manual; scheduled/background synchronization is
  not implemented.
- The Reports page presents operational summaries from available APIs; an
  audited financial export and comprehensive effectiveness analytics are not
  implemented.
- Role checks are inconsistent on some approval APIs, as noted above; verify
  server-side authorization before a client pilot.
- ESCO has been retired from active application code, but its historical
  migrations remain and may create legacy tables/columns in a fresh database.
- No active RAG/document-ingestion pipeline is implemented.

## Access-token revocation

Logout revokes only the current JWT by its `jti`; tokens without a valid `jti`
are rejected and users must sign in again. Revocation records are retained only
until their token expiry. Schedule
`python -m backend.scripts.cleanup_expired_token_revocations` to run daily so
expired records are removed without affecting active sessions.

## User invitations

Training Managers can invite users from User Management. Each account belongs to
one company. Linking an existing, same-company employee is optional and does not
create an employee. Employee-specific features require an appropriate employee
link. Reporting managers must be active linked accounts with a Manager, Training
Manager, or Director role.

Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_SECURITY` (`starttls` or
`ssl`) and `INVITATION_BASE_URL` in the backend environment. Set `SMTP_USERNAME`
and `SMTP_PASSWORD` together if the mail server requires authentication.
Restart the backend after changing its environment. SMTP failures are logged by
stage without credentials, addresses, tokens, or the mail server's raw response.
The invitation base must be an HTTPS origin except for loopback development.
Keep credentials out of source control. Links expire after 72 hours, are
single-use, and can be revoked or rotated by resending. SMTP acceptance does not
guarantee delivery; if the database transaction fails after SMTP accepts a
message, that link will not work and a new invitation must be sent.

## Employee imports

Training Managers can upload CSV, Excel (`.xlsx` or `.xls`), and JSON files
from the Employee Imports page. Uploads are limited to 20 MiB and 10,000 data
rows. When an Excel workbook has multiple worksheets, select the worksheet
containing employee records.

JSON input must be a non-empty array of flat employee objects. For example:

```json
[
  {
    "employee_id": "EMP-001",
    "full_name": "Example Employee",
    "email": "employee@example.com",
    "job_title": "Analyst",
    "department": "Operations",
    "employment_status": "Active",
    "hire_date": "2024-01-15",
    "job_level": "Individual Contributor",
    "employment_type": "Full-time"
  }
]
```

The upload workflow stages each file, suggests mappings, and previews row-level
validation before requiring explicit confirmation. Supported mappings include
employee ID, name, email, department, job title, manager ID/name, employment
status/type, hire date, job level, working and learning hours, years of
experience, and preferred learning mode. A `company_id` in a file is not
imported; the active authenticated company membership determines ownership.
Invalid rows are not silently discarded: their errors and warnings are shown
in the preview and retained with the import history.

The legacy importer's `reported_manager_name` is informational; it does not
establish a reporting relationship or grant access. The Employee Imports
workflow can resolve manager names or IDs to company-local employee relationships
after validation and confirmation. Review those links before importing; manager
access also depends on the applicable authorization rules.

For completed file imports with errors, saved email corrections can be
reprocessed only after explicit confirmation and are revalidated against the
current company employees and manager relationships. Other issue types require
separate review. Odoo batches cannot use this legacy reprocessing route: fetch
a fresh Odoo preview and review source changes before confirming it.

Git saves project files, not the PostgreSQL database. Back up the database
separately and store backups securely; do not commit employee data, credentials,
or database dumps to the repository.

## Odoo 17 employee import integration

Training Managers configure one Odoo source per application company from
**Employee Imports**. The API key is encrypted before it is stored; connection
responses never return the key. Set these backend environment variables before
using company-managed connections:

```dotenv
ODOO_ALLOWED_HOSTS=localhost:8069,odoo.example.com:443
ODOO_CREDENTIAL_ENCRYPTION_KEY=<persistent-fernet-key>
ODOO_API_TIMEOUT=30
```

Generate a Fernet key with:

```powershell
& .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep the key in the backend secret store, keep it stable across restarts, and
back it up securely. Existing encrypted connection credentials cannot be read
if this key is lost or replaced. `ODOO_ALLOWED_HOSTS` is a server-managed
allowlist of exact `hostname:port` values; add a company's approved Odoo host
there before configuring it in the UI. The service rejects unapproved hosts,
URL credentials, paths, query strings, and redirects. Use HTTPS for remote
Odoo servers; plain HTTP is accepted only for loopback development.

In the UI, enter the Odoo origin, database, integration username, and API key,
save the connection, then test it. An independently provisioned local Odoo 17
instance may use `http://localhost:8069`; add `localhost:8069` to the allowlist.
The Odoo version is detected from the server rather than assumed.

Create a dedicated Odoo integration user and grant read-only access to
`hr.employee`, `hr.department`, `hr.job`, and `res.company`. Generate its API
key under the Odoo user's Preferences / Account Security / New API Key. The
integration only calls read methods; it does not create, update, or delete
Odoo records. Imported records belong to the authenticated application company.
The optional Odoo company filter can otherwise include all companies visible
to the integration account; confirm the intended source-company scope.

The connector supports Odoo 17 only, using the documented XML-RPC common and
object endpoints. External API access depends on the Odoo deployment and plan.
Version detection is read-only.

The Odoo data is fetched in pages, normalized through the existing employee
column mapping and validation pipeline, and staged as a normal company-scoped
`ODOO` import batch. Preview does not write Employee records. Explicit
confirmation is still required. Each source record is identified by its Odoo
record ID within the company connection. New records are checked against
company employee IDs and emails to avoid duplicates. Subsequent fetches compare
source snapshots with previously imported data; changed rows require an
explicit **Update** or **Keep unchanged** decision. A confirmed update changes
only mapped, non-empty fields; unmapped and empty source fields retain their
local values. An existing application's `employee_id` is not overwritten by
Odoo updates. The archived-record option does not currently disable Odoo's
default active-record filter. Employees missing from Odoo are never deleted.

Each fetch and its outcome appear in company-scoped import history, including
the last confirmed import time and status. Manual fetch is the synchronization
mechanism; scheduled/background synchronization is not implemented. Automated
Odoo tests use mocked responses. A real connection must be tested separately
against the company's Odoo instance and account.

For deployments still using server-managed environment credentials, set
`ODOO_COMPANY_ID` to the one application company that owns that connection.
This legacy mode is deliberately restricted to that company; prefer the
company-specific UI configuration.

Existing local Odoo containers and volumes are not modified by removing the
obsolete Odoo 19 Compose definition. Do not use them to validate Odoo 17.

Common PowerShell commands:

```powershell
cd C:\Users\ZAD MAHMOUD\Downloads\ai-powered-employee-training-management-system
Copy-Item .env.example .env -ErrorAction SilentlyContinue
# Edit .env, then start the existing application
uvicorn backend.app.main:app --reload
cd frontend
npm.cmd run dev
```

Test with mocked APIs using:

```powershell
& .\.venv\Scripts\python.exe -m pytest backend/tests/test_odoo_integration.py -q
```