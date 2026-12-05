from datetime import date, datetime, timedelta, timezone
from importlib import import_module
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import backend.app.db.models
import jwt
import pytest
from openpyxl import Workbook
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.auth import router as auth_router
from backend.app.api.dependencies import (
    ACCESS_TOKEN_COOKIE,
    CSRF_COOKIE,
    authorize_business_request,
    get_db,
)
from backend.app.api.course_sessions import router as course_sessions_router
from backend.app.api.client_imports import router as client_imports_router
from backend.app.api.competency_frameworks import (
    router as competency_frameworks_router,
)
from backend.app.api.courses import router as courses_router
from backend.app.api.course_certificates import (
    router as course_certificates_router,
)
from backend.app.api.course_skills import router as course_skills_router
from backend.app.api.employee_imports import router as employee_imports_router
from backend.app.api.employees import router as employees_router
from backend.app.api.enrollment_assessments import (
    router as enrollment_assessments_router,
)
from backend.app.api.enrollments import router as enrollments_router
from backend.app.api.job_skills import router as job_skills_router
from backend.app.api.plan_courses import router as plan_courses_router
from backend.app.api.session_attendance import (
    router as session_attendance_router,
)
from backend.app.api.session_feedback import router as session_feedback_router
from backend.app.api.skills import router as skills_router
from backend.app.api.skill_assessments import router as skill_assessments_router
from backend.app.api.tna import router as tna_router
from backend.app.api.training_plans import router as training_plans_router
from backend.app.core.security import (
    JWT_ALGORITHM,
    create_access_token,
    get_secret_key,
)
from backend.app.db.auth_models import User, UserCompanyRole
from backend.app.db.base import Base
from backend.app.db.company import Company
from backend.app.db.course import Course
from backend.app.db.course_skill import CourseSkill
from backend.app.db.course_session import CourseSession
from backend.app.db.employee import Employee
from backend.app.db.enrollment import Enrollment
from backend.app.db.enrollment_assessment import EnrollmentAssessment
from backend.app.db.import_batch import ImportBatch
from backend.app.db.import_row_issue import ImportRowIssue
from backend.app.db.job_skill import JobSkill
from backend.app.db.plan_course import PlanCourse
from backend.app.db.revoked_access_token import RevokedAccessToken
from backend.app.db.session_attendance import SessionAttendance
from backend.app.db.session_feedback import SessionFeedback
from backend.app.db.skill import Skill
from backend.app.db.skill_assessment import SkillAssessment
from backend.app.db.training_plan import TrainingPlan
from backend.app.services.tna_service import analyze_company_tna
from backend.app.services.token_revocation import (
    cleanup_expired_access_tokens,
)
from backend.scripts.reconcile_manager_links import (
    reconcile_company_manager_links,
)


TABLE_NAMES = (
    "companies",
    "users",
    "revoked_access_tokens",
    "employees",
    "user_company_roles",
    "skills",
    "skill_assessments",
    "job_skills",
    "courses",
    "course_skills",
    "course_sessions",
    "enrollments",
    "course_certificates",
    "enrollment_assessments",
    "session_attendance",
    "session_feedback",
    "import_batches",
    "import_row_issues",
    "odoo_connections",
    "training_plans",
    "plan_courses",
    "competency_framework_versions",
    "competency_scales",
    "competency_levels",
    "competency_level_definitions",
    "framework_competencies",
    "competency_topics",
    "career_tracks",
    "competency_profiles",
    "competency_profile_competencies",
    "competency_profile_requirements",
    "career_track_requirements",
    "employee_career_tracks",
    "assessor_authorizations",
    "competency_assessment_topic_evidence",
    "client_import_staging_rows",
)


def _employee(
    employee_id: int,
    company_id: int,
    employee_code: str,
    *,
    manager_internal_id: int | None = None,
) -> Employee:
    return Employee(
        id=employee_id,
        company_id=company_id,
        employee_id=employee_code,
        full_name=f"Employee {employee_code}",
        email=f"{employee_code.lower()}@example.com",
        job_title="Engineer",
        department="Engineering",
        manager_id=None,
        manager_internal_id=manager_internal_id,
        employment_status="Active",
        hire_date=date(2020, 1, 1),
        job_level="Individual Contributor",
        employment_type="Full-time",
        is_active=True,
    )


@pytest.fixture
def authorization_env(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "authorization-tests-secret-key-123456")

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [Base.metadata.tables[name] for name in TABLE_NAMES]
    Base.metadata.create_all(engine, tables=tables)
    test_session = sessionmaker(bind=engine, expire_on_commit=False)

    with test_session() as db:
        db.add_all([
            Company(company_id=1, company_name="Company One"),
            Company(company_id=2, company_name="Company Two"),
        ])
        employees = [
            _employee(10, 1, "TM"),
            _employee(11, 1, "MGR"),
            _employee(12, 1, "REPORT", manager_internal_id=11),
            _employee(13, 1, "OTHER"),
            _employee(14, 1, "DIR"),
            _employee(21, 2, "FOREIGN"),
        ]
        employees[3].job_title = "Executive"
        db.add_all(employees)
        db.add_all([
            User(
                user_id=1,
                full_name="Training Manager",
                email="tm@example.test",
                password_hash="not-used",
                is_active=True,
            ),
            User(
                user_id=2,
                full_name="Director",
                email="director@example.test",
                password_hash="not-used",
                is_active=True,
            ),
            User(
                user_id=3,
                full_name="Manager",
                email="manager@example.test",
                password_hash="not-used",
                is_active=True,
            ),
            User(
                user_id=4,
                full_name="Employee",
                email="employee@example.test",
                password_hash="not-used",
                is_active=True,
            ),
            User(
                user_id=5,
                full_name="Foreign User",
                email="foreign@example.test",
                password_hash="not-used",
                is_active=True,
            ),
        ])
        db.add_all([
            UserCompanyRole(
                membership_id=1, user_id=1, company_id=1,
                employee_id=10, role="Training Manager", is_active=True,
            ),
            UserCompanyRole(
                membership_id=2, user_id=2, company_id=1,
                employee_id=14, role="Director", is_active=True,
            ),
            UserCompanyRole(
                membership_id=3, user_id=3, company_id=1,
                employee_id=11, role="Manager", is_active=True,
            ),
            UserCompanyRole(
                membership_id=4, user_id=4, company_id=1,
                employee_id=12, role="Employee", is_active=True,
            ),
            UserCompanyRole(
                membership_id=5, user_id=5, company_id=2,
                employee_id=21, role="Employee", is_active=True,
            ),
        ])
        db.add(Skill(skill_id=1, skill_name="Python"))
        db.add_all([
            JobSkill(
                id=1, company_id=1, job_title="Engineer", skill_id=1,
                required_proficiency=3, importance="Medium",
                approval_status="Pending", approved_by=14,
                approved_by_user_id=2,
            ),
            JobSkill(
                id=2, company_id=1, job_title="Executive", skill_id=1,
                required_proficiency=3, importance="Medium",
                approval_status="Pending",
            ),
            SkillAssessment(
                assessment_id=1,
                company_id=1,
                employee_id=12,
                skill_id=1,
                proficiency_level=2,
                assessment_source="Manager Assessment",
                evidence_quality="Medium",
                assessment_date=date.today(),
                evidence_status="Pending Review",
            ),
            Course(
                id=1, company_id=1, course_id="C1", course_title="Course One",
                course_category="Technical", course_duration_hours=2,
                delivery_mode="Online", is_active=True,
                has_assessment=False, provides_certificate=False,
                assessment_type="None",
            ),
            Course(
                id=2, company_id=2, course_id="C2", course_title="Course Two",
                course_category="Technical", course_duration_hours=2,
                delivery_mode="Online", is_active=True,
                has_assessment=False, provides_certificate=False,
                assessment_type="None",
            ),
            CourseSession(
                session_id=1,
                company_id=1,
                course_id=1,
                start_datetime=datetime(2030, 1, 1, 10),
                end_datetime=datetime(2030, 1, 1, 12),
                registration_deadline=datetime(2029, 12, 31, 10),
                session_status="Scheduled",
                location_type="Online",
            ),
            CourseSession(
                session_id=2,
                company_id=1,
                course_id=1,
                start_datetime=datetime(2030, 2, 1, 10),
                end_datetime=datetime(2030, 2, 1, 12),
                registration_deadline=datetime(2030, 1, 31, 10),
                session_status="Scheduled",
                location_type="Online",
            ),
            CourseSession(
                session_id=3,
                company_id=1,
                course_id=1,
                start_datetime=datetime(2030, 3, 1, 10),
                end_datetime=datetime(2030, 3, 1, 12),
                registration_deadline=datetime(2030, 2, 28, 10),
                session_status="Scheduled",
                location_type="Online",
            ),
            CourseSession(
                session_id=4,
                company_id=1,
                course_id=1,
                start_datetime=datetime(2030, 4, 1, 10),
                end_datetime=datetime(2030, 4, 1, 12),
                registration_deadline=datetime(2030, 3, 31, 10),
                session_status="Completed",
                location_type="Online",
            ),
            CourseSession(
                session_id=5,
                company_id=1,
                course_id=1,
                start_datetime=datetime(2030, 5, 1, 10),
                end_datetime=datetime(2030, 5, 1, 12),
                registration_deadline=datetime(2030, 4, 30, 10),
                session_status="Completed",
                location_type="Online",
            ),
            CourseSession(
                session_id=6,
                company_id=2,
                course_id=2,
                start_datetime=datetime(2030, 6, 1, 10),
                end_datetime=datetime(2030, 6, 1, 12),
                registration_deadline=datetime(2030, 5, 31, 10),
                session_status="Completed",
                location_type="Online",
            ),
            CourseSession(
                session_id=7,
                company_id=1,
                course_id=1,
                start_datetime=datetime(2030, 7, 1, 10),
                end_datetime=datetime(2030, 7, 1, 12),
                registration_deadline=datetime(2030, 6, 30, 10),
                session_status="Completed",
                location_type="Online",
            ),
            Enrollment(
                enrollment_id=1, company_id=1, employee_id=12, course_id=1,
                session_id=1, status="In Progress",
                approval_status="Approved", progress_percentage=25,
            ),
            Enrollment(
                enrollment_id=2, company_id=1, employee_id=12, course_id=1,
                session_id=2, status="Pending Approval",
                approval_status="Pending", progress_percentage=0,
            ),
            Enrollment(
                enrollment_id=3, company_id=1, employee_id=12, course_id=1,
                session_id=3, status="Withdrawn",
                approval_status="Rejected", progress_percentage=0,
            ),
            Enrollment(
                enrollment_id=4, company_id=1, employee_id=12, course_id=1,
                session_id=4, status="Completed",
                approval_status="Approved", progress_percentage=100,
            ),
            Enrollment(
                enrollment_id=5, company_id=1, employee_id=13, course_id=1,
                session_id=5, status="Completed",
                approval_status="Approved", progress_percentage=100,
            ),
            Enrollment(
                enrollment_id=6, company_id=2, employee_id=21, course_id=2,
                session_id=6, status="Completed",
                approval_status="Approved", progress_percentage=100,
            ),
            Enrollment(
                enrollment_id=7, company_id=1, employee_id=12, course_id=1,
                session_id=7, status="Completed",
                approval_status="Approved", progress_percentage=100,
            ),
            EnrollmentAssessment(
                assessment_id=1, company_id=1, enrollment_id=1,
                attempt_number=1, assessment_score=85,
                assessment_result="Passed",
            ),
            EnrollmentAssessment(
                assessment_id=2, company_id=2, enrollment_id=6,
                attempt_number=1, assessment_score=90,
                assessment_result="Passed",
            ),
            SessionAttendance(
                attendance_id=1, company_id=1, session_id=1,
                employee_id=12, attendance_status="Pending",
            ),
            SessionAttendance(
                attendance_id=2, company_id=1, session_id=5,
                employee_id=13, attendance_status="Present",
            ),
            SessionAttendance(
                attendance_id=3, company_id=2, session_id=6,
                employee_id=21, attendance_status="Present",
            ),
            SessionFeedback(
                feedback_id=1, company_id=1, session_id=4,
                employee_id=12, training_rating=5,
                trainer_rating=5, content_relevance_rating=4,
            ),
            SessionFeedback(
                feedback_id=2, company_id=1, session_id=5,
                employee_id=13, training_rating=4,
                trainer_rating=4, content_relevance_rating=4,
            ),
            SessionFeedback(
                feedback_id=3, company_id=2, session_id=6,
                employee_id=21, training_rating=5,
                trainer_rating=5, content_relevance_rating=5,
            ),
            ImportBatch(
                id=1, company_id=1, created_by_user_id=1,
                source_type="CSV", entity_type="employee",
                file_name="employees.csv", status="Completed",
                total_rows=1, successful_rows=0, failed_rows=1,
            ),
            ImportBatch(
                id=2, company_id=2, created_by_user_id=5,
                source_type="CSV", entity_type="employee",
                file_name="foreign.csv", status="Completed",
                total_rows=1, successful_rows=1, failed_rows=0,
            ),
            ImportBatch(
                id=3, company_id=1, created_by_user_id=1,
                source_type="CSV", entity_type="employee",
                file_name="empty-issues.csv", status="Completed",
                total_rows=1, successful_rows=1, failed_rows=0,
            ),
            ImportRowIssue(
                id=1, batch_id=1, row_number=2, field_name="email",
                issue_type="invalid_email", message="Invalid email",
                raw_value="invalid",
            ),
            ImportRowIssue(
                id=2, batch_id=2, row_number=2, field_name="email",
                issue_type="invalid_email", message="Invalid email",
                raw_value="foreign-invalid",
            ),
            TrainingPlan(
                plan_id=1, company_id=1, employee_id=12,
                plan_status="Draft", approval_status="Pending",
            ),
            TrainingPlan(
                plan_id=2, company_id=1, employee_id=13,
                plan_status="Draft", approval_status="Pending",
            ),
            TrainingPlan(
                plan_id=3, company_id=2, employee_id=21,
                plan_status="Draft", approval_status="Pending",
            ),
            TrainingPlan(
                plan_id=4, company_id=1, employee_id=12,
                plan_status="Approved", approval_status="Approved",
            ),
            PlanCourse(
                plan_course_id=1, plan_id=1, course_id=1,
                sequence_order=1, priority="Medium",
            ),
            PlanCourse(
                plan_course_id=2, plan_id=2, course_id=1,
                sequence_order=1, priority="Medium",
            ),
            PlanCourse(
                plan_course_id=3, plan_id=3, course_id=2,
                sequence_order=1, priority="Medium",
            ),
        ])
        db.commit()

    app = FastAPI()
    guard = [Depends(authorize_business_request)]
    app.include_router(auth_router)
    app.include_router(employees_router, dependencies=guard)
    app.include_router(courses_router, dependencies=guard)
    app.include_router(course_skills_router, dependencies=guard)
    app.include_router(course_certificates_router, dependencies=guard)
    app.include_router(employee_imports_router, dependencies=guard)
    app.include_router(enrollments_router, dependencies=guard)
    app.include_router(enrollment_assessments_router, dependencies=guard)
    app.include_router(session_attendance_router, dependencies=guard)
    app.include_router(session_feedback_router, dependencies=guard)
    app.include_router(skills_router, dependencies=guard)
    app.include_router(job_skills_router, dependencies=guard)
    app.include_router(skill_assessments_router, dependencies=guard)
    app.include_router(tna_router, dependencies=guard)
    app.include_router(course_sessions_router, dependencies=guard)
    app.include_router(training_plans_router, dependencies=guard)
    app.include_router(plan_courses_router, dependencies=guard)
    app.include_router(competency_frameworks_router, dependencies=guard)
    app.include_router(client_imports_router, dependencies=guard)

    def override_get_db():
        with test_session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        yield TestClient(app), test_session
    finally:
        Base.metadata.drop_all(engine, tables=list(reversed(tables)))
        engine.dispose()


def _headers(user_id: int, company_id: int = 1) -> dict[str, str]:
    return _token_headers(create_access_token(user_id), company_id)


def _token_headers(token: str, company_id: int = 1) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "X-Company-ID": str(company_id),
    }


@pytest.mark.parametrize(
    ("role_user_id", "allowed_ids"),
    [
        (1, {10, 11, 12, 13, 14}),
        (2, {10, 11, 12, 13, 14}),
        (3, {12}),
        (4, {12}),
    ],
)
def test_employee_listing_is_limited_by_role(authorization_env, role_user_id, allowed_ids):
    client, _ = authorization_env

    response = client.get(
        "/employees/?company_id=1",
        headers=_headers(role_user_id),
    )

    assert response.status_code == 200
    assert {employee["id"] for employee in response.json()} == allowed_ids


def test_reported_manager_name_does_not_grant_employee_access(authorization_env):
    client, test_session = authorization_env
    with test_session() as db:
        db.get(Employee, 13).reported_manager_name = "Employee MGR"
        db.commit()

    manager_response = client.get("/employees/?company_id=1", headers=_headers(3))
    assert {employee["id"] for employee in manager_response.json()} == {12}
    assert client.get("/employees/13?company_id=1", headers=_headers(3)).status_code == 404
    response = client.get("/employees/13?company_id=1", headers=_headers(1))
    assert response.status_code == 200
    assert response.json()["reported_manager_name"] == "Employee MGR"
    assert response.json()["manager_internal_id"] is None


def test_reported_manager_name_migration_handles_existing_compatible_column(monkeypatch):
    migration = import_module("backend.migrations.versions.a3e7d4b8c910_add_reported_manager_name")
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE employees (id INTEGER PRIMARY KEY)"))
        monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(conn)))
        migration.upgrade()
        migration.upgrade()
        column = next(
            item for item in inspect(conn).get_columns("employees")
            if item["name"] == "reported_manager_name"
        )
        assert column["nullable"]
        assert column["type"].length == 150
        migration.downgrade()
        assert "reported_manager_name" not in {
            item["name"] for item in inspect(conn).get_columns("employees")
        }
        conn.execute(text("ALTER TABLE employees ADD COLUMN reported_manager_name VARCHAR(10)"))
        with pytest.raises(RuntimeError, match="incompatible definition"):
            migration.upgrade()


def test_business_endpoint_requires_authentication(authorization_env):
    client, _ = authorization_env

    response = client.get("/employees/?company_id=1")

    assert response.status_code == 401


@pytest.mark.parametrize("role_user_id", [2, 3, 4])
def test_odoo_configuration_is_training_manager_only(
    authorization_env,
    role_user_id,
):
    client, _ = authorization_env
    response = client.get(
        "/employee-imports/odoo/status",
        headers=_headers(role_user_id),
    )
    assert response.status_code == 403


def test_logout_revokes_only_the_current_access_token(authorization_env):
    client, _ = authorization_env
    revoked_session = create_access_token(1)
    active_session = create_access_token(1)
    before_logout = client.get(
        "/employees/?company_id=1",
        headers=_token_headers(revoked_session),
    )

    logout = client.post(
        "/auth/logout",
        headers={"Authorization": f"Bearer {revoked_session}"},
    )
    revoked_request = client.get(
        "/employees/?company_id=1",
        headers=_token_headers(revoked_session),
    )
    active_session_request = client.get(
        "/employees/?company_id=1",
        headers=_token_headers(active_session),
    )

    assert before_logout.status_code == 200
    assert logout.status_code == 200
    assert revoked_request.status_code == 401
    assert active_session_request.status_code == 200


def test_logout_without_authentication_returns_unauthorized(authorization_env):
    client, _ = authorization_env

    response = client.post("/auth/logout")

    assert response.status_code == 401


def test_cookie_logout_preserves_csrf_and_origin_checks(
    authorization_env,
    monkeypatch,
):
    client, _ = authorization_env
    monkeypatch.setenv("FRONTEND_ORIGINS", "https://app.example.test")
    client.cookies.set(ACCESS_TOKEN_COOKIE, create_access_token(1))
    client.cookies.set(CSRF_COOKIE, "logout-csrf")

    missing_csrf = client.post(
        "/auth/logout",
        headers={"Origin": "https://app.example.test"},
    )
    untrusted_origin = client.post(
        "/auth/logout",
        headers={
            "Origin": "https://untrusted.example.test",
            "X-CSRF-Token": "logout-csrf",
        },
    )
    valid_request = client.post(
        "/auth/logout",
        headers={
            "Origin": "https://app.example.test",
            "X-CSRF-Token": "logout-csrf",
        },
    )

    assert missing_csrf.status_code == 403
    assert untrusted_origin.status_code == 403
    assert valid_request.status_code == 200


def test_expired_and_legacy_access_tokens_are_rejected(authorization_env):
    client, _ = authorization_env
    expired_token = jwt.encode(
        {
            "sub": "1",
            "jti": str(uuid4()),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        get_secret_key(),
        algorithm=JWT_ALGORITHM,
    )
    token_without_jti = jwt.encode(
        {
            "sub": "1",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        },
        get_secret_key(),
        algorithm=JWT_ALGORITHM,
    )

    expired_response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    legacy_response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token_without_jti}"},
    )

    assert expired_response.status_code == 401
    assert legacy_response.status_code == 401


def test_expired_revocation_records_can_be_cleaned(authorization_env):
    _, test_session = authorization_env
    cleanup_time = datetime(2030, 1, 1, tzinfo=timezone.utc)
    with test_session() as db:
        db.add_all([
            RevokedAccessToken(
                jti=str(uuid4()),
                expires_at=cleanup_time - timedelta(seconds=1),
            ),
            RevokedAccessToken(
                jti=str(uuid4()),
                expires_at=cleanup_time + timedelta(seconds=1),
            ),
        ])
        db.commit()

        deleted_count = cleanup_expired_access_tokens(
            db,
            now=cleanup_time,
        )
        db.commit()
        remaining_count = db.query(RevokedAccessToken).count()

    assert deleted_count == 1
    assert remaining_count == 1


def test_cookie_mutations_require_csrf_and_trusted_origin(
    authorization_env,
    monkeypatch,
):
    client, _ = authorization_env
    monkeypatch.setenv("FRONTEND_ORIGINS", "https://app.example.test")
    client.cookies.set("tf_access_token", create_access_token(1))
    client.cookies.set("tf_csrf_token", "csrf-value")
    endpoint = "/training-plans/?company_id=1"
    payload = {"employee_id": 12}

    missing_header = client.post(
        endpoint,
        json=payload,
        headers={"Origin": "https://app.example.test"},
    )
    untrusted_origin = client.post(
        endpoint,
        json=payload,
        headers={
            "Origin": "https://untrusted.example.test",
            "X-CSRF-Token": "csrf-value",
        },
    )
    trusted_request = client.post(
        endpoint,
        json=payload,
        headers={
            "Origin": "https://app.example.test",
            "X-CSRF-Token": "csrf-value",
        },
    )

    assert missing_header.status_code == 403
    assert untrusted_origin.status_code == 403
    assert trusted_request.status_code == 201


def test_production_cookie_mutations_fail_closed_without_origins(
    authorization_env,
    monkeypatch,
):
    client, _ = authorization_env
    monkeypatch.setenv("NODE_ENV", "production")
    monkeypatch.delenv("FRONTEND_ORIGINS", raising=False)
    client.cookies.set("tf_access_token", create_access_token(1))
    client.cookies.set("tf_csrf_token", "csrf-value")

    response = client.post(
        "/training-plans/?company_id=1",
        json={"employee_id": 12},
        headers={
            "Origin": "https://app.example.test",
            "X-CSRF-Token": "csrf-value",
        },
    )

    assert response.status_code == 500


def test_inactive_user_is_rejected(authorization_env):
    client, test_session = authorization_env
    with test_session() as db:
        db.query(User).filter(User.user_id == 3).update({"is_active": False})
        db.commit()

    response = client.get("/employees/?company_id=1", headers=_headers(3))

    assert response.status_code == 401


def test_inactive_membership_is_rejected(authorization_env):
    client, test_session = authorization_env
    with test_session() as db:
        db.query(UserCompanyRole).filter(
            UserCompanyRole.membership_id == 3
        ).update({"is_active": False})
        db.commit()

    response = client.get("/employees/?company_id=1", headers=_headers(3))

    assert response.status_code == 403


def test_client_cannot_select_an_unmatched_company(authorization_env):
    client, _ = authorization_env

    response = client.get(
        "/employees/?company_id=2",
        headers=_headers(3, company_id=2),
    )

    assert response.status_code == 403


def test_manager_and_employee_cannot_read_other_employee_profiles(authorization_env):
    client, _ = authorization_env

    unrelated_for_manager = client.get(
        "/employees/13?company_id=1",
        headers=_headers(3),
    )
    own_for_manager = client.get(
        "/employees/11?company_id=1",
        headers=_headers(3),
    )
    manager_employees = client.get(
        "/employees/?company_id=1",
        headers=_headers(3),
    )
    other_for_employee = client.get(
        "/employees/11?company_id=1",
        headers=_headers(4),
    )
    own_for_employee = client.get(
        "/employees/12?company_id=1",
        headers=_headers(4),
    )

    assert unrelated_for_manager.status_code == 404
    assert own_for_manager.status_code == 404
    assert [row["employee_id"] for row in manager_employees.json()] == [
        "REPORT"
    ]
    assert other_for_employee.status_code == 404
    assert own_for_employee.status_code == 200


def test_training_plan_role_operations_and_manager_scope(authorization_env):
    client, test_session = authorization_env

    manager_report = client.post(
        "/training-plans/?company_id=1",
        json={"employee_id": 12},
        headers=_headers(3),
    )
    manager_unrelated = client.post(
        "/training-plans/?company_id=1",
        json={"employee_id": 13},
        headers=_headers(3),
    )
    employee_cannot_create = client.post(
        "/training-plans/?company_id=1",
        json={"employee_id": 12},
        headers=_headers(4),
    )
    director_cannot_create = client.post(
        "/training-plans/?company_id=1",
        json={"employee_id": 12},
        headers=_headers(2),
    )

    assert manager_report.status_code == 201
    assert manager_unrelated.status_code == 404
    assert employee_cannot_create.status_code == 403
    assert director_cannot_create.status_code == 403

    with test_session() as db:
        created = db.query(TrainingPlan).filter(
            TrainingPlan.plan_id == manager_report.json()["plan_id"]
        ).one()
        assert created.created_by_user_id == 3
        assert created.created_by == 11


def test_enrollment_requires_approved_matching_plan_course(authorization_env):
    client, test_session = authorization_env
    with test_session() as db:
        db.add(Course(
            id=3, company_id=1, course_id="OTHER", course_title="Other",
            course_category="Technical", course_duration_hours=2,
            delivery_mode="Online", is_active=True,
            has_assessment=False, provides_certificate=False, assessment_type="None",
        ))
        for session_id, course_id in ((8, 1), (9, 1), (10, 3)):
            db.add(CourseSession(
                session_id=session_id, company_id=1, course_id=course_id,
                start_datetime=datetime(2030, 8, 1, 10),
                end_datetime=datetime(2030, 8, 1, 12),
                registration_deadline=datetime(2030, 7, 31, 10),
                session_status="Scheduled", location_type="Online",
            ))
        db.commit()

    plan_response = client.post(
        "/training-plans/?company_id=1",
        json={"employee_id": 12},
        headers=_headers(3),
    )
    assert plan_response.status_code == 201
    plan_id = plan_response.json()["plan_id"]
    plan_course_response = client.post(
        "/plan-courses/?company_id=1",
        json={"plan_id": plan_id, "course_id": 1, "sequence_order": 1},
        headers=_headers(3),
    )
    assert plan_course_response.status_code == 201
    plan_course_id = plan_course_response.json()["plan_course_id"]
    url = "/enrollments/?company_id=1"
    payload = {"employee_id": 12, "session_id": 8, "plan_course_id": plan_course_id}
    missing = client.post(url, json={"employee_id": 12, "session_id": 8}, headers=_headers(3))
    draft = client.post(url, json=payload, headers=_headers(3))
    foreign = client.post(url, json={**payload, "plan_course_id": 3}, headers=_headers(1))
    other_employee = client.post(url, json={**payload, "plan_course_id": 2}, headers=_headers(1))
    assert missing.status_code == 422
    assert draft.status_code == 409
    assert foreign.status_code == other_employee.status_code == 404

    approved = client.put(
        f"/training-plans/{plan_id}/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(3),
    )
    assert approved.status_code == 200
    mismatch = client.post(
        url, json={**payload, "session_id": 10}, headers=_headers(3),
    )
    assert mismatch.status_code == 409
    created = client.post(url, json=payload, headers=_headers(3))
    assert created.status_code == 201, created.text
    assert created.json()["plan_course_id"] == plan_course_id
    duplicate = client.post(
        url, json={**payload, "session_id": 9}, headers=_headers(3),
    )
    assert duplicate.status_code == 409
    review = client.put(
        f"/enrollments/{created.json()['enrollment_id']}/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(3),
    )
    assert review.status_code == 200
    with test_session() as db:
        enrollment = db.get(Enrollment, created.json()["enrollment_id"])
        assert enrollment.plan_course.plan_id == plan_id
        assert enrollment.employee_id == 12
        assert enrollment.course_id == enrollment.plan_course.course_id == 1
        assert enrollment.approved_by_user_id == 3


def test_workflow_link_migrations_preserve_legacy_records(monkeypatch):
    migration = import_module(
        "backend.migrations.versions.df7a891c12e3_link_enrollment_plan_course"
    )
    profile_migration = import_module(
        "backend.migrations.versions.8c41d7b6e203_link_job_requirement_source"
    )
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE plan_courses (plan_course_id INTEGER PRIMARY KEY)"
            ))
            connection.execute(text(
                "CREATE TABLE enrollments (enrollment_id INTEGER PRIMARY KEY)"
            ))
            connection.execute(text(
                "CREATE TABLE competency_profile_requirements (id INTEGER PRIMARY KEY)"
            ))
            connection.execute(text(
                "CREATE TABLE job_skills (id INTEGER PRIMARY KEY)"
            ))
            connection.execute(text("INSERT INTO enrollments VALUES (1)"))
            connection.execute(text("INSERT INTO job_skills VALUES (1)"))
            operations = Operations(MigrationContext.configure(connection))
            monkeypatch.setattr(migration, "op", operations)
            monkeypatch.setattr(profile_migration, "op", operations)
            migration.upgrade()
            profile_migration.upgrade()
            assert connection.execute(text(
                "SELECT enrollment_id, plan_course_id FROM enrollments"
            )).one() == (1, None)
            assert inspect(connection).get_foreign_keys("enrollments")[0]["referred_table"] == "plan_courses"
            assert connection.execute(text(
                "SELECT id, source_profile_requirement_id FROM job_skills"
            )).one() == (1, None)
            assert inspect(connection).get_foreign_keys("job_skills")[0]["referred_table"] == "competency_profile_requirements"
            profile_migration.downgrade()
            migration.downgrade()
            assert connection.execute(text(
                "SELECT enrollment_id FROM enrollments"
            )).one() == (1,)
    finally:
        engine.dispose()


def test_employee_cannot_complete_enrollment_but_can_report_progress(
    authorization_env,
):
    client, test_session = authorization_env

    progress = client.patch(
        "/enrollments/1/progress?company_id=1",
        json={"progress_percentage": 60},
        headers=_headers(4),
    )
    employee_completion = client.patch(
        "/enrollments/1/complete?company_id=1",
        headers=_headers(4),
    )
    manager_completion = client.patch(
        "/enrollments/1/complete?company_id=1&status_updated_by_user_id=1",
        headers=_headers(3),
    )

    assert progress.status_code == 200
    assert progress.json()["progress_percentage"] == 60
    assert employee_completion.status_code == 403
    assert manager_completion.status_code == 200
    assert manager_completion.json()["status"] == "Completed"

    with test_session() as db:
        enrollment = db.query(Enrollment).filter(
            Enrollment.enrollment_id == 1
        ).one()
        assert enrollment.status_updated_by_user_id == 3


def test_employee_and_manager_cannot_read_unowned_plan_or_child(authorization_env):
    client, _ = authorization_env

    manager_plan = client.get(
        "/training-plans/2?company_id=1",
        headers=_headers(3),
    )
    employee_plan = client.get(
        "/training-plans/1?company_id=1",
        headers=_headers(4),
    )
    unrelated_nested = client.get(
        "/plan-courses/?company_id=1&plan_id=2",
        headers=_headers(3),
    )
    foreign_nested = client.get(
        "/plan-courses/3?company_id=1",
        headers=_headers(1),
    )

    assert manager_plan.status_code == 404
    assert employee_plan.status_code == 200
    assert unrelated_nested.status_code == 404
    assert foreign_nested.status_code == 404


def test_approval_actor_comes_from_authenticated_identity(authorization_env):
    client, test_session = authorization_env

    response = client.put(
        "/training-plans/1/approval?company_id=1&approved_by=11",
        json={
            "approval_status": "Approved",
            "approval_comments": "Reviewed",
            "approved_by": 11,
        },
        headers=_headers(2),
    )

    assert response.status_code == 200
    with test_session() as db:
        approved_plan = db.query(TrainingPlan).filter(
            TrainingPlan.plan_id == 1
        ).one()
        assert approved_plan.approved_by == 14
        assert approved_plan.approved_by_user_id == 2


def test_manager_approval_is_limited_to_direct_reports(authorization_env):
    client, test_session = authorization_env

    unrelated_plan = client.put(
        "/training-plans/2/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(3),
    )
    foreign_plan = client.put(
        "/training-plans/3/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(3),
    )
    report_plan = client.put(
        "/training-plans/1/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(3),
    )
    with test_session() as db:
        db.get(Enrollment, 5).status = "Pending Approval"
        db.get(Enrollment, 5).approval_status = "Pending"
        db.get(Enrollment, 6).status = "Pending Approval"
        db.get(Enrollment, 6).approval_status = "Pending"
        db.commit()
    unrelated_enrollment = client.put(
        "/enrollments/5/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(3),
    )
    foreign_enrollment = client.put(
        "/enrollments/6/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(3),
    )
    report_enrollment = client.put(
        "/enrollments/2/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(3),
    )
    employee_approval = client.put(
        "/training-plans/1/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(4),
    )

    assert unrelated_plan.status_code == foreign_plan.status_code == 404
    assert unrelated_enrollment.status_code == foreign_enrollment.status_code == 404
    assert report_plan.status_code == report_enrollment.status_code == 200
    assert employee_approval.status_code == 403
    with test_session() as db:
        assert db.get(TrainingPlan, 1).approved_by_user_id == 3
        assert db.get(Enrollment, 2).approved_by_user_id == 3
        assert db.get(TrainingPlan, 2).approval_status == "Pending"
        assert db.get(Enrollment, 5).approval_status == "Pending"


def test_plan_and_session_status_actors_come_from_authenticated_identity(
    authorization_env,
):
    client, test_session = authorization_env

    activated_plan = client.patch(
        "/training-plans/4/activate?company_id=1&status_updated_by=11",
        headers=_headers(1),
    )
    updated_session = client.patch(
        "/course-sessions/1/status?company_id=1&status_updated_by=11",
        json={"session_status": "In Progress", "status_updated_by": 11},
        headers=_headers(1),
    )

    assert activated_plan.status_code == 200
    assert activated_plan.json()["status_updated_by"] == 10
    assert activated_plan.json()["status_updated_by_user_id"] == 1
    assert updated_session.status_code == 200
    assert updated_session.json()["status_updated_by"] == 10
    assert updated_session.json()["status_updated_by_user_id"] == 1

    with test_session() as db:
        assert db.query(TrainingPlan).filter(
            TrainingPlan.plan_id == 4
        ).one().status_updated_by_user_id == 1
        assert db.query(CourseSession).filter(
            CourseSession.session_id == 1
        ).one().status_updated_by_user_id == 1


def test_assessment_creator_and_reviewer_are_authenticated_actors(authorization_env):
    client, test_session = authorization_env

    created = client.post(
        "/skill-assessments/?company_id=1&assessed_by=10&assessed_by_user_id=1",
        json={
            "employee_id": 12,
            "skill_id": 1,
            "proficiency_level": 3,
            "assessment_source": "Manager Assessment",
            "evidence_quality": "High",
            "evidence_title": "Team assessment",
            "assessment_date": date.today().isoformat(),
            "assessed_by": 10,
            "assessed_by_user_id": 1,
        },
        headers=_headers(3),
    )
    reviewed = client.put(
        "/skill-assessments/1/review?company_id=1&approved_by=10",
        json={"evidence_status": "Approved", "approved_by": 10},
        headers=_headers(3),
    )

    assert created.status_code == 201
    assert created.json()["assessed_by"] == 11
    assert created.json()["assessed_by_user_id"] == 3
    assert reviewed.status_code == 200
    assert reviewed.json()["reviewed_by"] == 11
    assert reviewed.json()["reviewed_by_user_id"] == 3

    with test_session() as db:
        assessment = db.query(SkillAssessment).filter(
            SkillAssessment.assessment_id == 1
        ).one()
        assert assessment.reviewed_by_user_id == 3


def test_employee_assessments_are_limited_to_self_assessment_source(
    authorization_env,
):
    client, _ = authorization_env
    payload = {
        "employee_id": 12,
        "skill_id": 1,
        "proficiency_level": 3,
        "assessment_source": "Manager Assessment",
        "evidence_quality": "High",
        "evidence_title": "Employee-submitted evidence",
        "assessment_date": date.today().isoformat(),
    }

    mislabeled = client.post(
        "/skill-assessments/?company_id=1",
        json=payload,
        headers=_headers(4),
    )
    payload["assessment_source"] = "Self-Assessment"
    self_assessment = client.post(
        "/skill-assessments/?company_id=1",
        json=payload,
        headers=_headers(4),
    )

    assert mislabeled.status_code == 422
    assert self_assessment.status_code == 201
    assert self_assessment.json()["assessment_source"] == "Self-Assessment"
    assert self_assessment.json()["evidence_status"] == "Pending Review"


def test_editing_assessment_evidence_clears_stale_review_attribution(
    authorization_env,
):
    client, test_session = authorization_env
    with test_session() as db:
        db.query(SkillAssessment).filter(
            SkillAssessment.assessment_id == 1
        ).update({
            "evidence_status": "Approved",
            "reviewed_by": 14,
            "reviewed_by_user_id": 2,
        })
        db.commit()

    response = client.put(
        "/skill-assessments/1?company_id=1",
        json={"assessor_comments": "Updated evidence"},
        headers=_headers(3),
    )

    assert response.status_code == 200
    assert response.json()["evidence_status"] == "Pending Review"
    assert response.json()["reviewed_by"] is None
    assert response.json()["reviewed_by_user_id"] is None


def test_job_skill_reset_clears_employee_and_user_approvers(authorization_env):
    client, test_session = authorization_env
    with test_session() as db:
        db.query(JobSkill).filter(JobSkill.id == 1).update({
            "approval_status": "Approved",
            "approved_by": 14,
            "approved_by_user_id": 2,
        })
        db.commit()

    response = client.put(
        "/job-skills/1?company_id=1",
        json={"required_proficiency": 4},
        headers=_headers(1),
    )

    assert response.status_code == 200
    with test_session() as db:
        requirement = db.query(JobSkill).filter(JobSkill.id == 1).one()
        assert requirement.approval_status == "Pending"
        assert requirement.approved_by is None
        assert requirement.approved_by_user_id is None


def test_training_plan_review_uses_authenticated_reviewer(
    authorization_env,
):
    client, test_session = authorization_env

    response = client.put(
        "/training-plans/1/review?company_id=1&reviewed_by_user_id=1",
        json={
            "plan_review_notes": "Manager review",
            "reviewed_by_user_id": 1,
        },
        headers=_headers(3),
    )

    assert response.status_code == 200
    assert response.json()["reviewed_by_user_id"] == 3
    with test_session() as db:
        plan = db.query(TrainingPlan).filter(
            TrainingPlan.plan_id == 1
        ).one()
        assert plan.reviewed_by_user_id == 3


def test_employee_session_visibility_includes_scheduled_sessions_and_assignments(
    authorization_env,
):
    client, _ = authorization_env
    manager_sessions = client.get(
        "/course-sessions/?company_id=1",
        headers=_headers(3),
    )
    employee_sessions = client.get(
        "/course-sessions/?company_id=1",
        headers=_headers(4),
    )
    own_assigned = client.get(
        "/course-sessions/1?company_id=1",
        headers=_headers(4),
    )
    own_pending = client.get(
        "/course-sessions/2?company_id=1",
        headers=_headers(4),
    )
    own_withdrawn = client.get(
        "/course-sessions/3?company_id=1",
        headers=_headers(4),
    )
    unrelated_manager_session = client.get(
        "/course-sessions/5?company_id=1",
        headers=_headers(3),
    )
    foreign_session = client.get(
        "/course-sessions/6?company_id=1",
        headers=_headers(1),
    )
    training_manager_session = client.get(
        "/course-sessions/5?company_id=1",
        headers=_headers(1),
    )

    visible_ids = {1, 2, 3, 4, 7}
    assert {row["session_id"] for row in manager_sessions.json()} == visible_ids
    assert {row["session_id"] for row in employee_sessions.json()} == visible_ids
    assert own_assigned.status_code == 200
    assert own_pending.status_code == 200
    assert own_withdrawn.status_code == 200
    assert unrelated_manager_session.status_code == 404
    assert foreign_session.status_code == 404
    assert training_manager_session.status_code == 200


def test_courses_are_company_scoped_and_training_manager_administered(
    authorization_env,
):
    client, _ = authorization_env
    employee_courses = client.get(
        "/courses/?company_id=1",
        headers=_headers(4),
    )
    foreign_course = client.get(
        "/courses/2?company_id=1",
        headers=_headers(1),
    )
    manager_create = client.post(
        "/courses/?company_id=1",
        json={
            "course_id": "NEW",
            "course_title": "New Course",
            "course_category": "Technical",
            "course_duration_hours": 2,
            "delivery_mode": "Online",
        },
        headers=_headers(3),
    )
    training_manager_create = client.post(
        "/courses/?company_id=1",
        json={
            "course_id": "NEW",
            "course_title": "New Course",
            "course_category": "Technical",
            "course_duration_hours": 2,
            "delivery_mode": "Online",
            "trainer_names": "Client Trainer",
        },
        headers=_headers(1),
    )

    assert [row["id"] for row in employee_courses.json()] == [1]
    assert foreign_course.status_code == 404
    assert manager_create.status_code == 403
    assert training_manager_create.status_code == 201
    assert training_manager_create.json()["trainer_names"] == "Client Trainer"


def test_employee_import_routes_enforce_role_and_batch_company(
    authorization_env,
):
    client, _ = authorization_env
    manager_read = client.get(
        "/employee-imports/1/issues?company_id=1",
        headers=_headers(3),
    )
    director_read = client.get(
        "/employee-imports/1/issues?company_id=1",
        headers=_headers(2),
    )
    training_manager_read = client.get(
        "/employee-imports/1/issues?company_id=1",
        headers=_headers(1),
    )
    foreign_batch = client.get(
        "/employee-imports/2/issues?company_id=1",
        headers=_headers(1),
    )
    director_reprocess = client.post(
        "/employee-imports/3/reprocess?company_id=1",
        headers=_headers(2),
    )
    training_manager_reprocess = client.post(
        "/employee-imports/3/reprocess?company_id=1",
        headers=_headers(1),
    )

    assert manager_read.status_code == 403
    assert director_read.status_code == 200
    assert training_manager_read.status_code == 200
    assert foreign_batch.status_code == 404
    assert director_reprocess.status_code == 403
    assert training_manager_reprocess.status_code == 200


def test_enrollments_are_employee_scoped_and_company_scoped(authorization_env):
    client, _ = authorization_env
    manager_list = client.get(
        "/enrollments/?company_id=1",
        headers=_headers(3),
    )
    employee_list = client.get(
        "/enrollments/?company_id=1",
        headers=_headers(4),
    )
    manager_unrelated = client.get(
        "/enrollments/5?company_id=1",
        headers=_headers(3),
    )
    employee_unrelated = client.get(
        "/enrollments/5?company_id=1",
        headers=_headers(4),
    )
    foreign_enrollment = client.get(
        "/enrollments/6?company_id=1",
        headers=_headers(1),
    )

    own_enrollment_ids = {1, 2, 3, 4, 7}
    assert {row["enrollment_id"] for row in manager_list.json()} == own_enrollment_ids
    assert {row["enrollment_id"] for row in employee_list.json()} == own_enrollment_ids
    assert manager_unrelated.status_code == 404
    assert employee_unrelated.status_code == 404
    assert foreign_enrollment.status_code == 404


def test_enrollment_assessments_check_role_parent_and_company(
    authorization_env,
):
    client, _ = authorization_env
    manager_list = client.get(
        "/enrollment-assessments/?company_id=1",
        headers=_headers(3),
    )
    employee_list = client.get(
        "/enrollment-assessments/?company_id=1",
        headers=_headers(4),
    )
    foreign_assessment = client.get(
        "/enrollment-assessments/2?company_id=1",
        headers=_headers(1),
    )
    manager_create = client.post(
        "/enrollment-assessments/?company_id=1",
        json={
            "enrollment_id": 1,
            "attempt_number": 2,
            "assessment_result": "Passed",
        },
        headers=_headers(3),
    )
    employee_create = client.post(
        "/enrollment-assessments/?company_id=1",
        json={
            "enrollment_id": 1,
            "attempt_number": 3,
            "assessment_result": "Passed",
        },
        headers=_headers(4),
    )
    manager_unrelated_parent = client.post(
        "/enrollment-assessments/?company_id=1",
        json={
            "enrollment_id": 5,
            "attempt_number": 2,
            "assessment_result": "Passed",
        },
        headers=_headers(3),
    )

    assert [row["assessment_id"] for row in manager_list.json()] == [1]
    assert [row["assessment_id"] for row in employee_list.json()] == [1]
    assert foreign_assessment.status_code == 404
    assert manager_create.status_code == 201
    assert employee_create.status_code == 403
    assert manager_unrelated_parent.status_code == 404


def test_attendance_checks_direct_reports_employee_self_and_company(
    authorization_env,
):
    client, test_session = authorization_env
    manager_list = client.get(
        "/session-attendance/?company_id=1",
        headers=_headers(3),
    )
    employee_list = client.get(
        "/session-attendance/?company_id=1",
        headers=_headers(4),
    )
    employee_other_record = client.get(
        "/session-attendance/2?company_id=1",
        headers=_headers(4),
    )
    foreign_record = client.get(
        "/session-attendance/3?company_id=1",
        headers=_headers(1),
    )
    employee_check_in = client.patch(
        "/session-attendance/1/check-in?company_id=1",
        headers=_headers(4),
    )
    employee_record_attendance = client.post(
        "/session-attendance/?company_id=1",
        json={
            "session_id": 7,
            "employee_id": 12,
            "attendance_status": "Present",
            "recorded_by": 10,
            "recorded_by_user_id": 1,
        },
        headers=_headers(4),
    )
    manager_record_attendance = client.post(
        "/session-attendance/?company_id=1",
        json={
            "session_id": 7,
            "employee_id": 12,
            "attendance_status": "Present",
            "recorded_by": 10,
            "recorded_by_user_id": 1,
        },
        headers=_headers(3),
    )
    manager_other_record = client.put(
        "/session-attendance/2?company_id=1",
        json={"attendance_notes": "Not in manager's team"},
        headers=_headers(3),
    )

    assert [row["attendance_id"] for row in manager_list.json()] == [1]
    assert [row["attendance_id"] for row in employee_list.json()] == [1]
    assert employee_other_record.status_code == 404
    assert foreign_record.status_code == 404
    assert employee_check_in.status_code == 200
    assert employee_record_attendance.status_code == 403
    assert manager_record_attendance.status_code == 201
    assert manager_other_record.status_code == 404
    with test_session() as db:
        record = db.query(SessionAttendance).filter(
            SessionAttendance.session_id == 7
        ).one()
        assert record.recorded_by == 11
        assert record.recorded_by_user_id == 3


def test_feedback_checks_self_direct_report_role_and_company(
    authorization_env,
):
    client, _ = authorization_env
    employee_list = client.get(
        "/session-feedback/?company_id=1",
        headers=_headers(4),
    )
    manager_list = client.get(
        "/session-feedback/?company_id=1",
        headers=_headers(3),
    )
    employee_other_record = client.get(
        "/session-feedback/2?company_id=1",
        headers=_headers(4),
    )
    manager_other_record = client.get(
        "/session-feedback/2?company_id=1",
        headers=_headers(3),
    )
    foreign_record = client.get(
        "/session-feedback/3?company_id=1",
        headers=_headers(1),
    )
    manager_submit = client.post(
        "/session-feedback/?company_id=1&employee_id=12",
        json={"session_id": 7, "training_rating": 5},
        headers=_headers(3),
    )
    employee_submit_own = client.post(
        "/session-feedback/?company_id=1&employee_id=13",
        json={"session_id": 7, "training_rating": 5},
        headers=_headers(4),
    )

    assert [row["feedback_id"] for row in employee_list.json()] == [1]
    assert [row["feedback_id"] for row in manager_list.json()] == [1]
    assert employee_other_record.status_code == 404
    assert manager_other_record.status_code == 404
    assert foreign_record.status_code == 404
    assert manager_submit.status_code == 403
    assert employee_submit_own.status_code == 201
    assert employee_submit_own.json()["employee_id"] == 12


@pytest.mark.parametrize("role_user_id", [1, 2, 3, 4])
def test_shared_skills_are_readable_but_not_mutable(authorization_env, role_user_id):
    client, _ = authorization_env

    read_response = client.get("/skills/", headers=_headers(role_user_id))
    write_response = client.post(
        "/skills/",
        json={"skill_name": "New shared skill"},
        headers=_headers(role_user_id),
    )

    assert read_response.status_code == 200
    assert read_response.json()[0]["skill_name"] == "Python"
    assert write_response.status_code == 403


def test_non_training_manager_cannot_administer_employees(authorization_env):
    client, _ = authorization_env

    response = client.post(
        "/employees/?company_id=1",
        json={
            "employee_id": "NEW-1",
            "full_name": "New Employee",
            "email": "new@example.test",
            "job_title": "Engineer",
            "department": "Engineering",
            "employment_status": "Active",
            "hire_date": "2024-01-01",
            "job_level": "Individual Contributor",
            "employment_type": "Full-time",
        },
        headers=_headers(2),
    )

    assert response.status_code == 403


def test_unresolved_legacy_manager_reference_cannot_leave_a_stale_link(authorization_env):
    _, test_session = authorization_env

    with test_session() as db:
        report = db.query(Employee).filter(Employee.id == 12).one()
        report.manager_id = "missing-manager"
        report.manager_internal_id = 11
        db.flush()

        updated, unresolved = reconcile_company_manager_links(db, 1)

        assert updated == 1
        assert unresolved == 1
        assert report.manager_internal_id is None


def test_tna_results_exclude_positions_and_employees_outside_scope(authorization_env):
    _, test_session = authorization_env

    with test_session() as db:
        results = analyze_company_tna(db, company_id=1, employee_ids={12})

    assert results["summary"]["active_employees"] == 1
    assert {row["employee_id"] for row in results["employee_analysis"]} == {12}
    assert {row["job_title"] for row in results["position_analysis"]} == {"Engineer"}
    assert {row["department"] for row in results["department_analysis"]} == {
        "Engineering"
    }


def test_tna_matches_title_variants_without_changing_originals(authorization_env):
    _, test_session = authorization_env

    with test_session() as db:
        employee = db.get(Employee, 12)
        employee.job_title = "  senior   SOFTWARE\tEngineer  "
        db.get(Employee, 13).job_title = "Architect"
        approved = db.get(JobSkill, 1)
        approved.job_title = "Senior Software Engineer"
        approved.approval_status = "Approved"
        pending = db.get(JobSkill, 2)
        pending.job_title = " SENIOR SOFTWARE  ENGINEER "
        assessment = db.get(SkillAssessment, 1)
        assessment.evidence_status = "Approved"
        db.flush()

        results = analyze_company_tna(db, company_id=1, employee_ids={12, 13})
        employees = {row["employee_id"]: row for row in results["employee_analysis"]}
        assert employees[12]["job_title"] == "  senior   SOFTWARE\tEngineer  "
        assert employees[12]["skills"][0]["status"] == "Skill Gap"
        assert employees[12]["skills"][0]["gap"] == 1
        assert employees[12]["skills"][0]["priority_score"] == 2
        assert employees[13]["skills"] == []
        assert len(results["position_analysis"]) == 2
        position = next(
            row for row in results["position_analysis"]
            if row["approved_requirement_count"]
        )
        assert position["job_title"] == employee.job_title.strip()
        assert position["employee_count"] == 1
        assert position["pending_requirement_count"] == 1
        assert employee.job_title == "  senior   SOFTWARE\tEngineer  "
        assert approved.job_title == "Senior Software Engineer"
        assert pending.job_title == " SENIOR SOFTWARE  ENGINEER "


def test_tna_normalized_matching_remains_company_scoped(authorization_env):
    _, test_session = authorization_env

    with test_session() as db:
        db.get(Employee, 12).job_title = "  SENIOR  engineer "
        db.get(Employee, 21).job_title = "senior engineer"
        local = db.get(JobSkill, 1)
        local.job_title = "Senior Engineer"
        local.approval_status = "Approved"
        db.add(Skill(skill_id=2, skill_name="Foreign skill"))
        db.add(JobSkill(
            company_id=2, job_title="Senior Engineer", skill_id=2,
            required_proficiency=4, importance="High", approval_status="Approved",
        ))
        db.flush()

        local_results = analyze_company_tna(db, 1, employee_ids={12})
        foreign_results = analyze_company_tna(db, 2, employee_ids={21})
        assert [item["skill_id"] for item in local_results["employee_analysis"][0]["skills"]] == [1]
        assert [item["skill_id"] for item in foreign_results["employee_analysis"][0]["skills"]] == [2]
        assert local_results["position_analysis"][0]["approved_requirement_count"] == 1
        assert foreign_results["position_analysis"][0]["approved_requirement_count"] == 1


def test_tna_groups_position_variants_and_includes_unstaffed_requirements(authorization_env):
    _, test_session = authorization_env

    with test_session() as db:
        db.get(Employee, 11).job_title = "Senior Engineer"
        db.get(Employee, 12).job_title = " SENIOR  ENGINEER "
        db.get(JobSkill, 1).job_title = "senior engineer"
        db.get(JobSkill, 2).job_title = "Unstaffed Role"
        db.flush()

        results = analyze_company_tna(db, 1)
        positions = results["position_analysis"]
        senior = [
            row for row in positions
            if " ".join(row["job_title"].split()).casefold() == "senior engineer"
        ]
        assert len(senior) == 1
        assert senior[0]["job_title"] in {"Senior Engineer", "SENIOR  ENGINEER"}
        assert senior[0]["employee_count"] == 2
        assert senior[0]["pending_requirement_count"] == 1
        unstaffed = next(row for row in positions if row["job_title"] == "Unstaffed Role")
        assert unstaffed["employee_count"] == 0
        assert unstaffed["pending_requirement_count"] == 1


@pytest.mark.parametrize("title", ["", "  \t ", None])
def test_tna_missing_titles_do_not_match_blank_requirements(authorization_env, title):
    _, test_session = authorization_env

    with test_session() as db:
        requirement = db.get(JobSkill, 1)
        requirement.job_title = "   "
        requirement.approval_status = "Approved"
        db.flush()
        employee = db.get(Employee, 12)
        employee.job_title = title
        with db.no_autoflush:
            results = analyze_company_tna(db, 1, employee_ids={12})
        assert results["employee_analysis"][0]["job_title"] == title
        assert results["employee_analysis"][0]["skills"] == []
        assert results["employee_analysis"][0]["requirement_coverage"] == "missing"
        assert results["summary"]["confirmed_skill_gaps"] == 0
        assert results["summary"]["assessments_needed"] == 0
        assert results["summary"]["analysis_status"] == "incomplete"
        assert results["summary"]["employees_without_approved_requirements"] == 1


@pytest.mark.parametrize(
    ("status", "assessment_offset", "expiry_offset"),
    [
        ("Pending Review", -1, None),
        ("Rejected", -1, None),
        ("Approved", -2, -1),
        ("Approved", 1, None),
    ],
)
def test_tna_unusable_evidence_is_unknown(
    authorization_env, status, assessment_offset, expiry_offset
):
    _, test_session = authorization_env
    with test_session() as db:
        db.get(JobSkill, 1).approval_status = "Approved"
        assessment = db.get(SkillAssessment, 1)
        assessment.evidence_status = status
        assessment.assessment_date = date.today() + timedelta(days=assessment_offset)
        assessment.expiry_date = (
            date.today() + timedelta(days=expiry_offset)
            if expiry_offset is not None else None
        )
        db.flush()

        result = analyze_company_tna(db, 1, {12})
        skill = result["employee_analysis"][0]["skills"][0]
        assert skill["status"] == "Assessment Needed"
        assert skill["current_proficiency"] is None
        assert skill["gap"] is None
        assert result["summary"]["analysis_status"] == "incomplete"
        assert result["summary"]["confirmed_skill_gaps"] == 0


def test_tna_uses_latest_eligible_assessment_not_future_or_foreign(authorization_env):
    _, test_session = authorization_env
    with test_session() as db:
        db.get(JobSkill, 1).approval_status = "Approved"
        assessment = db.get(SkillAssessment, 1)
        assessment.evidence_status = "Approved"
        assessment.assessment_date = date.today() - timedelta(days=2)
        assessment.proficiency_level = 1
        db.add_all([
            SkillAssessment(
                assessment_id=50, company_id=1, employee_id=12, skill_id=1,
                proficiency_level=3, assessment_source="Manager Assessment",
                evidence_quality="Medium", assessment_date=date.today(),
                expiry_date=date.today(), evidence_status="Approved",
            ),
            SkillAssessment(
                assessment_id=51, company_id=1, employee_id=12, skill_id=1,
                proficiency_level=1, assessment_source="Manager Assessment",
                evidence_quality="Medium",
                assessment_date=date.today() + timedelta(days=1),
                evidence_status="Approved",
            ),
            SkillAssessment(
                assessment_id=52, company_id=2, employee_id=12, skill_id=1,
                proficiency_level=1, assessment_source="Manager Assessment",
                evidence_quality="Medium", assessment_date=date.today(),
                evidence_status="Approved",
            ),
        ])
        db.flush()

        result = analyze_company_tna(db, 1, {12})
        skill = result["employee_analysis"][0]["skills"][0]
        assert skill["current_proficiency"] == 3
        assert skill["status"] == "Meets Requirement"
        assert result["summary"]["analysis_status"] == "complete"


def test_tna_missing_requirements_are_explicitly_incomplete(authorization_env):
    _, test_session = authorization_env
    with test_session() as db:
        db.get(JobSkill, 1).approval_status = "Approved"
        assessment = db.get(SkillAssessment, 1)
        assessment.evidence_status = "Approved"
        db.flush()
        result = analyze_company_tna(db, 1, {12, 13})
        employees = {row["employee_id"]: row for row in result["employee_analysis"]}
        positions = {row["job_title"]: row for row in result["position_analysis"]}
        assert employees[12]["requirement_coverage"] == "configured"
        assert employees[13]["requirement_coverage"] == "missing"
        assert employees[13]["skills"] == []
        assert positions["Executive"]["requirement_coverage"] == "missing"
        assert result["summary"]["positions_without_approved_requirements"] == 1
        assert result["summary"]["employees_without_approved_requirements"] == 1
        assert result["summary"]["analysis_status"] == "incomplete"

        empty = analyze_company_tna(db, 1, set())
        assert empty["summary"]["analysis_status"] == "no_data"


@pytest.mark.parametrize(
    ("user_id", "expected_ids"),
    [(1, {10, 11, 12, 14}), (3, {12}), (4, {12})],
)
def test_tna_api_scopes_roles_and_excludes_inactive_employees(
    authorization_env, user_id, expected_ids
):
    client, test_session = authorization_env
    with test_session() as db:
        db.get(Employee, 13).is_active = False
        db.commit()
    response = client.get("/tna/?company_id=1", headers=_headers(user_id))
    assert response.status_code == 200
    assert {row["employee_id"] for row in response.json()["employee_analysis"]} == expected_ids
    foreign = client.get("/tna/?company_id=2", headers=_headers(user_id, 2))
    assert foreign.status_code == 403


def test_tna_ai_endpoint_rejects_unsupported_claims(authorization_env, monkeypatch):
    client, _ = authorization_env
    monkeypatch.setattr(
        "backend.app.agents.tna.nodes.get_llm",
        lambda: SimpleNamespace(invoke=lambda prompt: SimpleNamespace(
            content='{"finding_ids":["Employee is unskilled"],"action_ids":[]}'
        )),
    )
    response = client.post("/tna/ai-analysis?company_id=1", headers=_headers(1))
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "failed"
    assert not result["ai_insights"]
    assert "Employee is unskilled" not in result["error"]


def test_tna_ai_endpoint_returns_orchestrated_insights(authorization_env, monkeypatch):
    client, _ = authorization_env
    monkeypatch.setattr(
        "backend.app.agents.tna.nodes.get_llm",
        lambda: SimpleNamespace(invoke=lambda prompt: SimpleNamespace(
            content='{"finding_ids":["assessment_coverage"],"action_ids":[]}'
        )),
    )
    response = client.post("/tna/ai-analysis?company_id=1", headers=_headers(1))

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "insights_generated"
    assert result["error"] is None
    assert result["ai_insights"]["key_findings"][0]["finding"].startswith(
        "Assessment evidence coverage"
    )
    assert result["rule_based_analysis"]["company_id"] == 1


def test_versioned_framework_keeps_scales_and_topics_separate(authorization_env):
    client, _ = authorization_env
    headers = _headers(1)

    framework_response = client.post(
        "/competency-frameworks/",
        json={"framework_name": "Client Competencies", "version_label": "2026.1"},
        headers=headers,
    )
    assert framework_response.status_code == 201
    framework_id = framework_response.json()["id"]

    technical_scale = client.post(
        f"/competency-frameworks/{framework_id}/scales",
        json={"scale_kind": "Technical", "scale_name": "Technical L0-L4"},
        headers=headers,
    )
    soft_scale = client.post(
        f"/competency-frameworks/{framework_id}/scales",
        json={"scale_kind": "Soft", "scale_name": "Soft behavior scale"},
        headers=headers,
    )
    assert technical_scale.status_code == 201
    assert soft_scale.status_code == 201

    l0 = client.post(
        f"/competency-frameworks/{framework_id}/scales/"
        f"{technical_scale.json()['id']}/levels",
        json={
            "level_code": "L0",
            "order_index": 0,
            "points": 0,
            "experience_months": 6,
        },
        headers=headers,
    )
    l4 = client.post(
        f"/competency-frameworks/{framework_id}/scales/"
        f"{technical_scale.json()['id']}/levels",
        json={
            "level_code": "L4",
            "order_index": 4,
            "points": 12,
            "definition_complete": False,
        },
        headers=headers,
    )
    assert l0.status_code == 201
    assert l0.json()["points"] == "0.00"
    assert l4.status_code == 201
    assert l4.json()["definition_complete"] is False

    soft_level = client.post(
        f"/competency-frameworks/{framework_id}/scales/"
        f"{soft_scale.json()['id']}/levels",
        json={"level_code": "S1", "order_index": 0},
        headers=headers,
    )
    assert soft_level.status_code == 201

    technical = client.post(
        f"/competency-frameworks/{framework_id}/competencies",
        json={
            "scale_id": technical_scale.json()["id"],
            "competency_name": "Secure Coding",
            "competency_kind": "Technical",
            "category": "Core",
            "definition_status": "Complete",
        },
        headers=headers,
    )
    soft = client.post(
        f"/competency-frameworks/{framework_id}/competencies",
        json={
            "scale_id": soft_scale.json()["id"],
            "competency_name": "Communication Skills",
            "competency_kind": "Soft",
            "definition_status": "Complete",
        },
        headers=headers,
    )
    mismatched_scale = client.post(
        f"/competency-frameworks/{framework_id}/competencies",
        json={
            "scale_id": soft_scale.json()["id"],
            "competency_name": "Invalid Technical Scale",
            "competency_kind": "Technical",
            "category": "Specialized",
        },
        headers=headers,
    )
    assert technical.status_code == 201
    assert soft.status_code == 201
    assert mismatched_scale.status_code == 422

    topic_one = client.post(
        f"/competency-frameworks/{framework_id}/competencies/"
        f"{technical.json()['id']}/topics",
        json={"topic_name": "Requirements analysis", "source_row": 11},
        headers=headers,
    )
    topic_two = client.post(
        f"/competency-frameworks/{framework_id}/competencies/"
        f"{soft.json()['id']}/topics",
        json={"topic_name": "Requirements analysis", "source_row": 12},
        headers=headers,
    )
    assert topic_one.status_code == 201
    assert topic_two.status_code == 201
    assert topic_one.json()["competency_id"] != topic_two.json()["competency_id"]

    track = client.post(
        f"/competency-frameworks/{framework_id}/career-tracks",
        json={"track_name": "SW Architecture"},
        headers=headers,
    )
    requirement = client.post(
        f"/competency-frameworks/{framework_id}/career-tracks/"
        f"{track.json()['id']}/requirements",
        json={
            "competency_id": technical.json()["id"],
            "minimum_level_id": l4.json()["id"],
        },
        headers=headers,
    )
    assert requirement.status_code == 201
    assert requirement.json()["is_enabled"] is False

    published = client.post(
        f"/competency-frameworks/{framework_id}/publish",
        headers=headers,
    )
    assert published.status_code == 200
    foreign_read = client.get(
        f"/competency-frameworks/{framework_id}",
        headers=_headers(5, company_id=2),
    )
    assert foreign_read.status_code == 404


def test_assessor_authorization_requires_review_before_activation(authorization_env):
    client, _ = authorization_env
    headers = _headers(1)
    framework_id = client.post(
        "/competency-frameworks/",
        json={"framework_name": "Assessor Framework", "version_label": "1"},
        headers=headers,
    ).json()["id"]
    scale_id = client.post(
        f"/competency-frameworks/{framework_id}/scales",
        json={"scale_kind": "Technical", "scale_name": "Technical"},
        headers=headers,
    ).json()["id"]
    level_id = client.post(
        f"/competency-frameworks/{framework_id}/scales/{scale_id}/levels",
        json={"level_code": "L2", "order_index": 2, "points": 4},
        headers=headers,
    ).json()["id"]
    competency_id = client.post(
        f"/competency-frameworks/{framework_id}/competencies",
        json={
            "scale_id": scale_id,
            "competency_name": "Embedded Software",
            "competency_kind": "Technical",
            "category": "Core",
        },
        headers=headers,
    ).json()["id"]

    created = client.post(
        f"/competency-frameworks/{framework_id}/assessor-authorizations",
        json={
            "assessor_user_id": 3,
            "assessor_name_source": "Mapped Manager",
            "competency_id": competency_id,
            "maximum_level_id": level_id,
        },
        headers=headers,
    )
    assert created.status_code == 201
    assert created.json()["authorization_status"] == "Pending Review"
    assert created.json()["is_active"] is False

    reviewed = client.put(
        f"/competency-frameworks/{framework_id}/assessor-authorizations/"
        f"{created.json()['id']}/review",
        json={"authorization_status": "Approved"},
        headers=_headers(2),
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["authorization_status"] == "Approved"
    assert reviewed.json()["is_active"] is True


def test_framework_assessment_enforces_authorization_and_human_approval(
    authorization_env,
):
    client, _ = authorization_env
    tm_headers = _headers(1)
    framework_id = client.post(
        "/competency-frameworks/",
        json={"framework_name": "Assessment Framework", "version_label": "1"},
        headers=tm_headers,
    ).json()["id"]
    scale_id = client.post(
        f"/competency-frameworks/{framework_id}/scales",
        json={"scale_kind": "Technical", "scale_name": "L0-L4"},
        headers=tm_headers,
    ).json()["id"]
    level_ids = {}
    for code, order_index, points in (
        ("L0", 0, 0),
        ("L2", 2, 4),
        ("L4", 4, 12),
    ):
        response = client.post(
            f"/competency-frameworks/{framework_id}/scales/{scale_id}/levels",
            json={
                "level_code": code,
                "order_index": order_index,
                "points": points,
            },
            headers=tm_headers,
        )
        assert response.status_code == 201
        level_ids[code] = response.json()["id"]
    competency_id = client.post(
        f"/competency-frameworks/{framework_id}/competencies",
        json={
            "scale_id": scale_id,
            "competency_name": "Embedded Software",
            "competency_kind": "Technical",
            "category": "Core",
        },
        headers=tm_headers,
    ).json()["id"]
    topic = client.post(
        f"/competency-frameworks/{framework_id}/competencies/"
        f"{competency_id}/topics",
        json={"topic_name": "Requirements analysis"},
        headers=tm_headers,
    ).json()
    authorization = client.post(
        f"/competency-frameworks/{framework_id}/assessor-authorizations",
        json={
            "assessor_user_id": 3,
            "assessor_name_source": "Authorized Manager",
            "competency_id": competency_id,
            "maximum_level_id": level_ids["L2"],
        },
        headers=tm_headers,
    ).json()
    approved_authorization = client.put(
        f"/competency-frameworks/{framework_id}/assessor-authorizations/"
        f"{authorization['id']}/review",
        json={"authorization_status": "Approved"},
        headers=_headers(2),
    )
    assert approved_authorization.status_code == 200
    assert client.post(
        f"/competency-frameworks/{framework_id}/publish",
        headers=tm_headers,
    ).status_code == 200

    created = client.post(
        "/skill-assessments/framework",
        json={
            "employee_id": 12,
            "competency_id": competency_id,
            "level_id": level_ids["L0"],
            "assessment_date": date.today().isoformat(),
            "nominated_assessor_user_id": 3,
            "topic_evidence": [
                {"topic_id": topic["id"], "evidence": "Reviewed design documents"}
            ],
        },
        headers=_headers(4),
    )
    assert created.status_code == 201
    assessment_id = created.json()["assessment_id"]
    assert created.json()["proficiency_level"] is None
    assert created.json()["self_assessed_level_id"] == level_ids["L0"]
    assert created.json()["topic_evidence"] == [
        {
            "topic_id": topic["id"],
            "evidence": "Reviewed design documents",
            "mentoring_or_lectures": None,
            "manager_feedback": None,
        }
    ]

    manager_update = client.put(
        f"/skill-assessments/framework/{assessment_id}/manager-assessment",
        json={
            "level_id": level_ids["L2"],
            "manager_feedback": "Demonstrated the required engineering practice.",
        },
        headers=_headers(3),
    )
    assert manager_update.status_code == 200
    assert manager_update.json()["manager_assessed_level_id"] == level_ids["L2"]

    over_authorized_evaluation = client.put(
        f"/skill-assessments/framework/{assessment_id}/assessor-evaluation",
        json={"level_id": level_ids["L4"]},
        headers=_headers(3),
    )
    assert over_authorized_evaluation.status_code == 403

    evaluation = client.put(
        f"/skill-assessments/framework/{assessment_id}/assessor-evaluation",
        json={"level_id": level_ids["L2"], "assessor_comments": "Verified."},
        headers=_headers(3),
    )
    assert evaluation.status_code == 200
    assert evaluation.json()["evidence_status"] == "Pending Review"

    approval = client.put(
        f"/skill-assessments/framework/{assessment_id}/review",
        json={
            "evidence_status": "Approved",
            "review_comments": "Human review completed.",
        },
        headers=tm_headers,
    )
    assert approval.status_code == 200
    assert approval.json()["confirmed_level_id"] == level_ids["L2"]
    assert approval.json()["review_comments"] == "Human review completed."

    legacy_update = client.put(
        f"/skill-assessments/{assessment_id}?company_id=1",
        json={"proficiency_level": 5},
        headers=tm_headers,
    )
    assert legacy_update.status_code == 409


def test_imported_profile_requirement_requires_mapping_and_approval_for_tna(
    authorization_env,
):
    from backend.app.db.competency_framework import (
        CompetencyProfile,
        CompetencyProfileRequirement,
    )

    client, test_session = authorization_env
    headers = _headers(1)
    framework_id = client.post(
        "/competency-frameworks/",
        json={"framework_name": "Imported Framework", "version_label": "1"},
        headers=headers,
    ).json()["id"]
    scale_id = client.post(
        f"/competency-frameworks/{framework_id}/scales",
        json={"scale_kind": "Soft", "scale_name": "Soft levels"},
        headers=headers,
    ).json()["id"]
    level_id = client.post(
        f"/competency-frameworks/{framework_id}/scales/{scale_id}/levels",
        json={"level_code": "L2", "order_index": 2, "points": 2},
        headers=headers,
    ).json()["id"]
    level_zero_id = client.post(
        f"/competency-frameworks/{framework_id}/scales/{scale_id}/levels",
        json={"level_code": "L0", "order_index": 0, "points": 0},
        headers=headers,
    ).json()["id"]
    competency_id = client.post(
        f"/competency-frameworks/{framework_id}/competencies",
        json={
            "scale_id": scale_id,
            "competency_name": "Communication",
            "competency_kind": "Soft",
        },
        headers=headers,
    ).json()["id"]
    with test_session() as db:
        profile = CompetencyProfile(
            company_id=1,
            framework_version_id=framework_id,
            profile_name="Imported title",
        )
        db.add(profile)
        db.flush()
        source = CompetencyProfileRequirement(
            company_id=1,
            profile_id=profile.id,
            competency_id=competency_id,
            minimum_level_id=level_id,
            source_sheet="Titles vs Levels",
            source_row=3,
            is_enabled=True,
        )
        db.add(source)
        db.get(UserCompanyRole, 5).role = "Training Manager"
        db.commit()
        source_id = source.id
    detail = client.get(f"/competency-frameworks/{framework_id}", headers=headers)
    assert detail.json()["profiles"][0]["requirements"][0]["id"] == source_id
    mapping = {
        "profile_requirement_id": source_id,
        "job_title": "Engineer",
        "importance": "Unspecified",
    }
    before_publication = client.post(
        "/job-skills/from-profile?company_id=1", json=mapping, headers=headers,
    )
    assert before_publication.status_code == 409
    authorization = client.post(
        f"/competency-frameworks/{framework_id}/assessor-authorizations",
        json={
            "assessor_user_id": 3,
            "assessor_name_source": "Authorized Manager",
            "competency_id": competency_id,
            "maximum_level_id": level_id,
        },
        headers=headers,
    )
    assert authorization.status_code == 201
    assert client.put(
        f"/competency-frameworks/{framework_id}/assessor-authorizations/"
        f"{authorization.json()['id']}/review",
        json={"authorization_status": "Approved"},
        headers=_headers(2),
    ).status_code == 200
    assert client.post(
        f"/competency-frameworks/{framework_id}/publish", headers=headers,
    ).status_code == 200
    unauthorized = client.post(
        "/job-skills/from-profile?company_id=1", json=mapping, headers=_headers(3),
    )
    assert unauthorized.status_code == 403
    cross_company = client.post(
        "/job-skills/from-profile?company_id=2",
        json=mapping,
        headers=_headers(5, 2),
    )
    assert cross_company.status_code == 404
    created = client.post(
        "/job-skills/from-profile?company_id=1", json=mapping, headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["approval_status"] == "Pending"
    assert created.json()["source_profile_requirement_id"] == source_id
    assert client.post(
        "/job-skills/from-profile?company_id=1", json=mapping, headers=headers,
    ).status_code == 409
    with test_session() as db:
        requirement = db.get(JobSkill, created.json()["id"])
        assert requirement.competency_id == competency_id
        assert requirement.required_level_id == level_id

    tna_path = f"/tna/?company_id=1&framework_version_id={framework_id}"
    pending = client.get(tna_path, headers=headers).json()
    employee = next(row for row in pending["employee_analysis"] if row["employee_id"] == 12)
    assert employee["requirement_coverage"] == "missing"
    approval = client.put(
        f"/job-skills/{created.json()['id']}/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(2),
    )
    assert approval.status_code == 200
    approved = client.get(tna_path, headers=headers).json()
    employee = next(row for row in approved["employee_analysis"] if row["employee_id"] == 12)
    assert employee["skills"][0]["status"] == "Assessment Needed"
    assert employee["skills"][0]["competency_id"] == competency_id
    assessment = client.post(
        "/skill-assessments/framework",
        json={
            "employee_id": 12,
            "competency_id": competency_id,
            "level_id": level_zero_id,
            "assessment_date": date.today().isoformat(),
            "nominated_assessor_user_id": 3,
        },
        headers=_headers(4),
    )
    assert assessment.status_code == 201, assessment.text
    assessment_id = assessment.json()["assessment_id"]
    assert client.put(
        f"/skill-assessments/framework/{assessment_id}/assessor-evaluation",
        json={"level_id": level_zero_id},
        headers=_headers(3),
    ).status_code == 200
    before_assessment_review = client.get(tna_path, headers=headers).json()
    employee = next(row for row in before_assessment_review["employee_analysis"] if row["employee_id"] == 12)
    assert employee["skills"][0]["status"] == "Assessment Needed"
    assert client.put(
        f"/skill-assessments/framework/{assessment_id}/review",
        json={"evidence_status": "Approved", "review_comments": "Reviewed."},
        headers=headers,
    ).status_code == 200
    after_assessment_review = client.get(tna_path, headers=headers).json()
    employee = next(row for row in after_assessment_review["employee_analysis"] if row["employee_id"] == 12)
    assert employee["skills"][0]["status"] == "Skill Gap"
    assert employee["skills"][0]["gap_levels"] == 2


def test_tna_course_recommendations_respect_evidence_mappings_and_scope(
    authorization_env,
):
    client, test_session = authorization_env
    path = "/tna/course-recommendations?company_id=1"
    with test_session() as db:
        db.get(JobSkill, 1).approval_status = "Approved"
        db.get(JobSkill, 2).approval_status = "Approved"
        db.add(CourseSkill(
            company_id=1, course_id=1, skill_id=1, approval_status="Approved",
        ))
        db.commit()
        original_counts = (db.query(TrainingPlan).count(), db.query(Enrollment).count())

    missing = client.get(path, headers=_headers(1))
    assert missing.status_code == 200
    assert missing.json()["analysis_status"] == "incomplete"
    assert missing.json()["recommendations"] == []

    with test_session() as db:
        db.get(SkillAssessment, 1).evidence_status = "Approved"
        db.add(SkillAssessment(
            company_id=1, employee_id=13, skill_id=1,
            proficiency_level=1, assessment_source="Manager Assessment",
            evidence_quality="High", assessment_date=date.today(),
            evidence_status="Approved",
        ))
        for course_id, active, status in (
            (3, True, "Pending"), (4, True, "Rejected"), (5, False, "Approved"),
        ):
            db.add(Course(
                id=course_id, company_id=1, course_id=f"C{course_id}",
                course_title=f"Course {course_id}", course_category="Technical",
                course_duration_hours=2, delivery_mode="Online", is_active=active,
                has_assessment=False, provides_certificate=False, assessment_type="None",
            ))
            db.add(CourseSkill(
                company_id=1, course_id=course_id, skill_id=1,
                approval_status=status,
            ))
        db.add(CourseSkill(
            company_id=1, course_id=2, skill_id=1, approval_status="Approved",
        ))
        db.commit()

    response = client.get(path, headers=_headers(1))
    assert response.status_code == 200
    recommendations = response.json()["recommendations"]
    assert {item["employee_id"] for item in recommendations} == {12, 13}
    assert all([course["id"] for course in item["courses"]] == [1]
               for item in recommendations)
    for user_id in (3, 4):
        scoped = client.get(path, headers=_headers(user_id))
        assert scoped.status_code == 200
        assert [item["employee_id"] for item in scoped.json()["recommendations"]] == [12]
    assert client.get(
        "/tna/course-recommendations?company_id=2", headers=_headers(1, 2)
    ).status_code == 403

    with test_session() as db:
        db.query(CourseSkill).filter_by(company_id=1, course_id=1).one().approval_status = "Rejected"
        db.commit()
    unmatched = client.get(path, headers=_headers(1)).json()["recommendations"]
    assert len(unmatched) == 2
    assert all(not item["courses"] for item in unmatched)
    with test_session() as db:
        assert (db.query(TrainingPlan).count(), db.query(Enrollment).count()) == original_counts


def test_create_draft_from_manually_selected_recommendations(authorization_env):
    client, test_session = authorization_env
    with test_session() as db:
        db.get(JobSkill, 1).approval_status = "Approved"
        db.get(SkillAssessment, 1).evidence_status = "Approved"
        db.add_all([
            Course(
                id=3, company_id=1, course_id="C3", course_title="Another Course",
                course_category="Technical", course_duration_hours=3,
                delivery_mode="Online", is_active=True, has_assessment=False,
                provides_certificate=False, assessment_type="None",
            ),
            CourseSkill(company_id=1, course_id=1, skill_id=1, approval_status="Approved"),
            CourseSkill(company_id=1, course_id=3, skill_id=1, approval_status="Approved"),
        ])
        db.commit()
        original_plan_count = db.query(TrainingPlan).count()
        original_enrollment_count = db.query(Enrollment).count()

    path = "/training-plans/from-recommendations?company_id=1"
    payload = {"employee_id": 12, "course_ids": [3]}
    for user_id in (2, 4):
        assert client.post(path, json=payload, headers=_headers(user_id)).status_code == 403
    assert client.post(
        path, json={"employee_id": 13, "course_ids": [3]}, headers=_headers(3)
    ).status_code == 404
    assert client.post(
        path, json={"employee_id": 12, "course_ids": [1, 1]}, headers=_headers(1)
    ).status_code == 422
    assert client.post(
        path, json={"employee_id": 12, "course_ids": []}, headers=_headers(1)
    ).status_code == 422
    assert client.post(
        path, json={"employee_id": 12, "course_ids": [1, 2]}, headers=_headers(1)
    ).status_code == 409
    with test_session() as db:
        assert db.query(TrainingPlan).count() == original_plan_count

    created = client.post(path, json=payload, headers=_headers(3))
    assert created.status_code == 201
    plan_id = created.json()["plan_id"]
    assert created.json()["plan_status"] == "Draft"
    assert created.json()["approval_status"] == "Pending"
    with test_session() as db:
        plan = db.get(TrainingPlan, plan_id)
        assert plan.employee_id == 12
        assert plan.created_by_user_id == 3
        assert plan.plan_start_date is None
        assert plan.target_completion_date is None
        assert plan.estimated_total_cost is None
        items = db.query(PlanCourse).filter_by(plan_id=plan_id).all()
        assert [(item.course_id, item.sequence_order) for item in items] == [(3, 1)]
        assert "Python" in items[0].recommendation_reason
        assert db.query(Enrollment).count() == original_enrollment_count
        db.query(CourseSkill).filter_by(company_id=1, course_id=3).one().approval_status = "Rejected"
        db.commit()

    stale = client.post(path, json=payload, headers=_headers(1))
    assert stale.status_code == 409
    assert "Refresh recommendations" in stale.json()["detail"]
    with test_session() as db:
        assert db.query(TrainingPlan).count() == original_plan_count + 1


def test_ai_course_guidance_requires_current_scoped_recommendations(authorization_env, monkeypatch):
    client, test_session = authorization_env
    with test_session() as db:
        db.get(JobSkill, 1).approval_status = "Approved"
        db.get(SkillAssessment, 1).evidence_status = "Approved"
        db.add(CourseSkill(
            company_id=1, course_id=1, skill_id=1, approval_status="Approved",
        ))
        db.commit()
        original_counts = (db.query(TrainingPlan).count(), db.query(Enrollment).count())

    calls = []
    def invoke(prompt):
        calls.append(prompt)
        return SimpleNamespace(content='[{"reference":"1","explanation":"Review this match."}]')
    monkeypatch.setattr(
        "backend.app.agents.course_recommendations.get_llm",
        lambda: SimpleNamespace(invoke=invoke),
    )
    path = "/tna/course-recommendations/ai-guidance?company_id=1"
    payload = {"employee_id": 12, "course_ids": [1]}
    assert client.post(path, headers=_headers(4), json=payload).status_code == 403
    assert client.post(path, headers=_headers(3), json={**payload, "employee_id": 13}).status_code == 404
    assert client.post(path, headers=_headers(1), json={**payload, "course_ids": [2]}).status_code == 409
    assert not calls
    response = client.post(path, headers=_headers(3), json=payload)
    assert response.status_code == 200
    assert response.json()["guidance"][0]["course_id"] == 1
    assert len(calls) == 1
    with test_session() as db:
        employee = db.get(Employee, 12)
        assert employee.full_name not in calls[0]
        assert employee.email not in calls[0]
        assert employee.employee_id not in calls[0]
        assert (db.query(TrainingPlan).count(), db.query(Enrollment).count()) == original_counts
    monkeypatch.setattr(
        "backend.app.agents.course_recommendations.get_llm",
        lambda: SimpleNamespace(invoke=lambda prompt: SimpleNamespace(content="invalid")),
    )
    assert client.post(path, headers=_headers(3), json=payload).status_code == 502
    with test_session() as db:
        assert (db.query(TrainingPlan).count(), db.query(Enrollment).count()) == original_counts


def test_framework_tna_uses_only_approved_framework_levels(
    authorization_env,
    monkeypatch,
):
    client, test_session = authorization_env
    headers = _headers(1)
    framework_id = client.post(
        "/competency-frameworks/",
        json={"framework_name": "TNA Framework", "version_label": "1"},
        headers=headers,
    ).json()["id"]
    assert client.get(
        f"/tna/course-recommendations?company_id=1&framework_version_id={framework_id}",
        headers=headers,
    ).status_code == 409
    scale_id = client.post(
        f"/competency-frameworks/{framework_id}/scales",
        json={"scale_kind": "Technical", "scale_name": "L0-L4"},
        headers=headers,
    ).json()["id"]
    levels = {}
    for code, order_index, points in (("L0", 0, 0), ("L2", 2, 4)):
        level = client.post(
            f"/competency-frameworks/{framework_id}/scales/{scale_id}/levels",
            json={
                "level_code": code,
                "order_index": order_index,
                "points": points,
            },
            headers=headers,
        ).json()
        levels[code] = level
    competency_id = client.post(
        f"/competency-frameworks/{framework_id}/competencies",
        json={
            "scale_id": scale_id,
            "competency_name": "Embedded Software",
            "competency_kind": "Technical",
            "category": "Core",
        },
        headers=headers,
    ).json()["id"]
    track_competency_id = client.post(
        f"/competency-frameworks/{framework_id}/competencies",
        json={
            "scale_id": scale_id,
            "competency_name": "Bootloader OTA",
            "competency_kind": "Technical",
            "category": "Specialized",
        },
        headers=headers,
    ).json()["id"]
    track_id = client.post(
        f"/competency-frameworks/{framework_id}/career-tracks",
        json={"track_name": "Bootloader/OTA"},
        headers=headers,
    ).json()["id"]
    track_requirement = client.post(
        f"/competency-frameworks/{framework_id}/career-tracks/{track_id}/requirements",
        json={
            "competency_id": track_competency_id,
            "minimum_level_id": levels["L2"]["id"],
        },
        headers=headers,
    )
    assert track_requirement.status_code == 201
    assert client.post(
        f"/competency-frameworks/{framework_id}/publish",
        headers=headers,
    ).status_code == 200
    track_assignment = client.post(
        "/competency-frameworks/assignments",
        json={"employee_id": 13, "track_id": track_id},
        headers=headers,
    )
    assert track_assignment.status_code == 201

    class FakeResponse:
        content = (
            '[{"course_id":1,"competency_id":'
            f'{competency_id},"reason":"Course description matches."}}]'
        )

    class FakeLLM:
        def invoke(self, prompt):
            assert "Do not invent IDs" in prompt
            return FakeResponse()

    monkeypatch.setattr(
        "backend.app.api.course_skills.get_llm",
        lambda: FakeLLM(),
    )
    suggestions = client.post(
        "/course-skills/ai-suggestions?company_id=1",
        json={
            "framework_version_id": framework_id,
            "competency_ids": [competency_id],
        },
        headers=headers,
    )
    assert suggestions.status_code == 201
    suggestion = suggestions.json()["suggestions"][0]
    assert suggestion["mapping_origin"] == "AI Suggested"
    assert suggestion["approval_status"] == "Pending"
    recommendation_path = (
        f"/course-skills/recommendations?company_id=1"
        f"&competency_id={competency_id}&employee_id=12"
    )
    assert client.get(recommendation_path, headers=headers).json() == []
    approved_mapping = client.put(
        f"/course-skills/{suggestion['id']}/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(2),
    )
    assert approved_mapping.status_code == 200
    recommendations = client.get(recommendation_path, headers=headers)
    assert [item["course_id"] for item in recommendations.json()] == [1]

    requirement = client.post(
        "/job-skills/?company_id=1",
        json={
            "job_title": "Engineer",
            "competency_id": competency_id,
            "required_level_id": levels["L2"]["id"],
            "importance": "High",
        },
        headers=headers,
    )
    assert requirement.status_code == 201
    approved_requirement = client.put(
        f"/job-skills/{requirement.json()['id']}/approval?company_id=1",
        json={"approval_status": "Approved"},
        headers=_headers(2),
    )
    assert approved_requirement.status_code == 200

    with test_session() as db:
        legacy_assessment = db.get(SkillAssessment, 1)
        legacy_assessment.evidence_status = "Approved"
        db.commit()
    initial = client.get(
        f"/tna/?company_id=1&framework_version_id={framework_id}",
        headers=headers,
    )
    assert initial.status_code == 200
    employee_result = next(
        item for item in initial.json()["employee_analysis"]
        if item["employee_id"] == 12
    )
    assert employee_result["skills"][0]["status"] == "Assessment Needed"
    initial_recommendations = client.get(
        f"/tna/course-recommendations?company_id=1&framework_version_id={framework_id}",
        headers=headers,
    )
    assert initial_recommendations.status_code == 200
    assert initial_recommendations.json()["recommendations"] == []
    assert initial.json()["summary"]["assessments_needed"] == 5
    tracked_employee = next(
        item for item in initial.json()["employee_analysis"]
        if item["employee_id"] == 13
    )
    track_result = next(
        item for item in tracked_employee["skills"]
        if item["competency_name"] == "Bootloader OTA"
    )
    assert track_result["importance"] is None
    assert track_result["requirement_source"] == "Career Track: Bootloader/OTA"

    with test_session() as db:
        db.add(SkillAssessment(
            company_id=1,
            employee_id=12,
            competency_id=competency_id,
            confirmed_level_id=levels["L0"]["id"],
            assessment_source="Framework Assessment",
            evidence_quality="High",
            assessment_date=date.today(),
            evidence_status="Approved",
        ))
        db.add(CourseSkill(
            company_id=1, course_id=1, competency_id=competency_id,
            competency_level_id=levels["L2"]["id"], approval_status="Approved",
        ))
        db.commit()
    evaluated = client.get(
        f"/tna/?company_id=1&framework_version_id={framework_id}",
        headers=headers,
    )
    employee_result = next(
        item for item in evaluated.json()["employee_analysis"]
        if item["employee_id"] == 12
    )
    result = employee_result["skills"][0]
    assert result["status"] == "Skill Gap"
    assert result["gap_levels"] == 2
    assert result["gap_points"] == 4
    assert result["category"] == "Core"
    assert evaluated.json()["summary"]["assessments_needed"] == 4
    framework_recommendations = client.get(
        f"/tna/course-recommendations?company_id=1&framework_version_id={framework_id}",
        headers=headers,
    )
    assert framework_recommendations.status_code == 200
    assert [
        (item["employee_id"], item["skill_name"], [course["id"] for course in item["courses"]])
        for item in framework_recommendations.json()["recommendations"]
    ] == [(12, "Embedded Software", [1])]
    framework_plan = client.post(
        "/training-plans/from-recommendations?company_id=1",
        json={"employee_id": 12, "framework_version_id": framework_id, "course_ids": [1]},
        headers=_headers(1),
    )
    assert framework_plan.status_code == 201
    with test_session() as db:
        items = db.query(PlanCourse).filter_by(plan_id=framework_plan.json()["plan_id"]).all()
        assert len(items) == 1
        assert "Embedded Software" in items[0].recommendation_reason

    from backend.app.db.competency_framework import (
        CompetencyLevel,
        CompetencyLevelDefinition,
    )

    with test_session() as db:
        for code in ("L0", "L2"):
            level_id = levels[code]["id"]
            db.get(CompetencyLevel, level_id).definition_complete = False
            db.add(CompetencyLevelDefinition(
                competency_id=competency_id,
                level_id=level_id,
                definition=f"Defined {code}",
                definition_complete=True,
            ))
        db.commit()
    specific_definitions = client.get(
        f"/tna/?company_id=1&framework_version_id={framework_id}",
        headers=headers,
    ).json()
    employee_result = next(
        item for item in specific_definitions["employee_analysis"]
        if item["employee_id"] == 12
    )
    assert employee_result["skills"][0]["status"] == "Skill Gap"

    with test_session() as db:
        definition = db.query(CompetencyLevelDefinition).filter_by(
            competency_id=competency_id,
            level_id=levels["L2"]["id"],
        ).one()
        definition.definition_complete = False
        db.get(CompetencyLevel, levels["L2"]["id"]).definition_complete = True
        db.commit()
    incomplete = client.get(
        f"/tna/?company_id=1&framework_version_id={framework_id}",
        headers=headers,
    ).json()
    employee_result = next(
        item for item in incomplete["employee_analysis"]
        if item["employee_id"] == 12
    )
    assert employee_result["skills"][0]["status"] == "Requirement Definition Incomplete"
    assert client.get(
        f"/tna/course-recommendations?company_id=1&framework_version_id={framework_id}",
        headers=headers,
    ).json()["recommendations"] == []
    assert client.post(
        "/training-plans/from-recommendations?company_id=1",
        json={"employee_id": 12, "framework_version_id": framework_id, "course_ids": [1]},
        headers=_headers(1),
    ).status_code == 409

    with test_session() as db:
        db.query(CompetencyLevelDefinition).filter_by(
            competency_id=competency_id,
            level_id=levels["L2"]["id"],
        ).one().definition_complete = True
        db.query(CompetencyLevelDefinition).filter_by(
            competency_id=competency_id,
            level_id=levels["L0"]["id"],
        ).one().definition_complete = False
        db.get(CompetencyLevel, levels["L0"]["id"]).definition_complete = True
        db.commit()
    incomplete_assessment = client.get(
        f"/tna/?company_id=1&framework_version_id={framework_id}",
        headers=headers,
    ).json()
    employee_result = next(
        item for item in incomplete_assessment["employee_analysis"]
        if item["employee_id"] == 12
    )
    assert employee_result["skills"][0]["status"] == "Assessment Definition Incomplete"


def test_track_requirement_uses_competency_specific_definition(authorization_env):
    from backend.app.db.competency_framework import CompetencyLevelDefinition

    client, test_session = authorization_env
    headers = _headers(1)
    framework_id = client.post(
        "/competency-frameworks/",
        json={"framework_name": "Imported Framework", "version_label": "1"},
        headers=headers,
    ).json()["id"]
    scale_id = client.post(
        f"/competency-frameworks/{framework_id}/scales",
        json={"scale_kind": "Technical", "scale_name": "Technical"},
        headers=headers,
    ).json()["id"]
    level_id = client.post(
        f"/competency-frameworks/{framework_id}/scales/{scale_id}/levels",
        json={"level_code": "L2", "order_index": 2, "definition_complete": False},
        headers=headers,
    ).json()["id"]
    competency_ids = []
    for name in ("Defined", "Missing"):
        competency_ids.append(client.post(
            f"/competency-frameworks/{framework_id}/competencies",
            json={
                "scale_id": scale_id,
                "competency_name": name,
                "competency_kind": "Technical",
                "category": "Core",
            },
            headers=headers,
        ).json()["id"])
    with test_session() as db:
        db.add(CompetencyLevelDefinition(
            competency_id=competency_ids[0],
            level_id=level_id,
            definition="Source definition",
            definition_complete=True,
        ))
        db.commit()
    track_id = client.post(
        f"/competency-frameworks/{framework_id}/career-tracks",
        json={"track_name": "Expert"},
        headers=headers,
    ).json()["id"]
    enabled = client.post(
        f"/competency-frameworks/{framework_id}/career-tracks/{track_id}/requirements",
        json={"competency_id": competency_ids[0], "minimum_level_id": level_id},
        headers=headers,
    )
    missing = client.post(
        f"/competency-frameworks/{framework_id}/career-tracks/{track_id}/requirements",
        json={"competency_id": competency_ids[1], "minimum_level_id": level_id},
        headers=headers,
    )
    assert enabled.status_code == missing.status_code == 201
    assert enabled.json()["is_enabled"] is True
    assert missing.json()["is_enabled"] is False


def test_client_workbook_staging_is_idempotent_and_company_scoped(
    authorization_env,
):
    client, _ = authorization_env
    upload = {
        "file": (
            "Training_Catalog_2025_-_All_Staff.csv",
            b"Course,Duration\nEmbedded C,16\nEmbedded C,24\n",
            "text/csv",
        )
    }
    data = {"workbook_kind": "all_staff"}
    staged = client.post(
        "/client-imports/staging",
        data=data,
        files=upload,
        headers=_headers(1),
    )
    assert staged.status_code == 201
    batch = staged.json()
    assert batch["total_rows"] == 2
    assert batch["entity_type"] == "secondary_course_catalogue"

    repeated = client.post(
        "/client-imports/staging",
        data=data,
        files=upload,
        headers=_headers(1),
    )
    assert repeated.status_code == 201
    assert repeated.json()["id"] == batch["id"]
    rows = client.get(
        f"/client-imports/batches/{batch['id']}/rows",
        headers=_headers(1),
    )
    assert rows.status_code == 200
    assert [row["row_number"] for row in rows.json()] == [2, 3]
    assert all(row["review_status"] == "Pending" for row in rows.json())

    correction = client.patch(
        f"/client-imports/rows/{rows.json()[0]['id']}/correction",
        json={"normalized_payload": {"course_title": "Embedded C", "duration": 16}},
        headers=_headers(1),
    )
    assert correction.status_code == 200
    accepted = client.put(
        f"/client-imports/rows/{rows.json()[0]['id']}/review",
        json={"review_status": "Accepted"},
        headers=_headers(1),
    )
    assert accepted.status_code == 200
    assert accepted.json()["review_status"] == "Accepted"

    foreign_read = client.get(
        f"/client-imports/batches/{batch['id']}/rows",
        headers=_headers(5, company_id=2),
    )
    assert foreign_read.status_code == 403


def test_client_catalogue_import_promotes_duplicate_titles_idempotently(
    authorization_env,
):
    client, test_session = authorization_env
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Catalog"
    sheet.append([
        "Name", "Content", "Provider", "Category", "Certificate",
        "Duration (hrs)", "Commitent", "Level", "Delivery Style",
        "Trainer 1", "Cost ($)", "Cost ($) Monetrary",
    ])
    sheet.append([
        "Embedded C", "Course description", "Provider A", "Technical",
        "Yes", 16, "No", "Basic", "Instructor-Lead", "Trainer A", 60, 60,
    ])
    sheet.append([
        "Embedded C", "Course description", "Provider B", "Technical",
        "No", 24, "No", "Intermediate", "Self-Paced", "Trainer B", 120, None,
    ])
    content = BytesIO()
    workbook.save(content)
    upload_bytes = content.getvalue()

    staged = client.post(
        "/client-imports/staging",
        data={"workbook_kind": "managers_only"},
        files={
            "file": (
                "Training Management 2025 - Managers Only.xlsx",
                upload_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=_headers(1),
    )
    assert staged.status_code == 201
    batch_id = staged.json()["id"]
    rows = client.get(
        f"/client-imports/batches/{batch_id}/rows",
        headers=_headers(1),
    ).json()
    assert [row["row_classification"] for row in rows] == [
        "Course Catalogue",
        "Course Catalogue",
    ]
    assert rows[0]["normalized_payload"]["course_cost"] == 60
    assert rows[1]["normalized_payload"]["course_cost"] == 120

    for row in rows:
        accepted = client.put(
            f"/client-imports/rows/{row['id']}/review",
            json={"review_status": "Accepted"},
            headers=_headers(1),
        )
        assert accepted.status_code == 200

    promoted = client.post(
        f"/client-imports/batches/{batch_id}/promote",
        headers=_headers(1),
    )
    assert promoted.status_code == 200
    assert promoted.json()["created_rows"] == 2
    with test_session() as db:
        imported = db.query(Course).filter(
            Course.company_id == 1,
            Course.source_workbook == "Training Management 2025 - Managers Only.xlsx",
        ).all()
        assert len(imported) == 2
        assert len({course.course_id for course in imported}) == 2
        assert {course.course_duration_hours for course in imported} == {16, 24}
        assert {course.course_cost for course in imported} == {60, 120}
        assert all(course.currency is None for course in imported)
        assert all(course.source_row in {2, 3} for course in imported)

    repeated = client.post(
        f"/client-imports/batches/{batch_id}/promote",
        headers=_headers(1),
    )
    assert repeated.status_code == 200
    assert repeated.json()["created_rows"] == 0
    assert repeated.json()["already_promoted_rows"] == 2

    foreign = client.post(
        f"/client-imports/batches/{batch_id}/promote",
        headers=_headers(5, company_id=2),
    )
    assert foreign.status_code == 403


def test_secondary_catalogue_requires_human_reconciliation_and_preserves_variants(
    authorization_env,
):
    client, test_session = authorization_env
    with test_session() as db:
        primary = Course(
            company_id=1,
            course_id="primary-duplicate",
            course_title="Duplicate Course",
            course_description="Primary record",
            course_category="Technical",
            course_duration_hours=8,
            delivery_mode="Online",
            is_active=True,
            has_assessment=False,
            provides_certificate=False,
            assessment_type="None",
            course_cost=40,
            currency=None,
            source_workbook="Training Management 2025 - Managers Only.xlsx",
            source_worksheet="Catalog",
            source_row=3,
        )
        db.add(primary)
        db.commit()
        primary_id = primary.id

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Catalog"
    sheet.append([
        "Name", "Content", "Provider", "Category", "Certificate",
        "Duration (hrs)", "Commitent", "Level", "Delivery Style",
        "Trainer 1", "Cost ($)",
    ])
    sheet.append([
        "Duplicate Course", "Secondary variant", "Provider", "Technical",
        "No", 16, "No", "Basic", "Online", None, 60,
    ])
    sheet.append([
        "Duplicate Course", "Different variant", "Provider", "Technical",
        "No", 24, "No", "Intermediate", "Online", None, 120,
    ])
    content = BytesIO()
    workbook.save(content)
    staged = client.post(
        "/client-imports/staging",
        data={"workbook_kind": "all_staff"},
        files={
            "file": (
                "Training Catalog 2025 - All Staff.xlsx",
                content.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=_headers(1),
    )
    assert staged.status_code == 201
    batch_id = staged.json()["id"]
    rows = client.get(
        f"/client-imports/batches/{batch_id}/rows",
        headers=_headers(1),
    ).json()
    assert all(row["row_classification"] == "Secondary Course Candidate" for row in rows)

    comparisons = client.get(
        f"/client-imports/batches/{batch_id}/reconciliation",
        headers=_headers(1),
    )
    assert comparisons.status_code == 200
    assert all(
        [match["course_id"] for match in row["candidate_courses"]] == [primary_id]
        for row in comparisons.json()
    )
    for index, row in enumerate(rows):
        normalized = dict(row["normalized_payload"])
        normalized["reconciliation_action"] = (
            "already_represented" if index == 0 else "add_distinct"
        )
        normalized["reconciliation_course_id"] = (
            primary_id if index == 0 else None
        )
        corrected = client.patch(
            f"/client-imports/rows/{row['id']}/correction",
            json={"normalized_payload": normalized, "validation_issues": []},
            headers=_headers(1),
        )
        assert corrected.status_code == 200
        accepted = client.put(
            f"/client-imports/rows/{row['id']}/review",
            json={"review_status": "Accepted"},
            headers=_headers(1),
        )
        assert accepted.status_code == 200

    promoted = client.post(
        f"/client-imports/batches/{batch_id}/promote",
        headers=_headers(1),
    )
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["created_rows"] == 1
    assert promoted.json()["already_promoted_rows"] == 1
    with test_session() as db:
        courses = db.query(Course).filter(
            Course.company_id == 1,
            Course.course_title == "Duplicate Course",
        ).order_by(Course.id).all()
        assert len(courses) == 2
        assert courses[0].course_duration_hours == 8
        assert courses[0].course_cost == 40
        assert courses[1].course_duration_hours == 24
        assert courses[1].course_cost == 120
        assert courses[1].currency is None


def test_reporting_employee_candidates_only_reconcile_exact_company_identity(
    authorization_env,
):
    client, test_session = authorization_env

    def stage_reporting(employee_code, employee_name):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Reporting"
        sheet.append(["Client reporting preamble"])
        sheet.append(["HR Code", "Name", "Manager"])
        sheet.append([employee_code, employee_name, "Unmatched manager source"])
        content = BytesIO()
        workbook.save(content)
        response = client.post(
            "/client-imports/staging",
            data={
                "workbook_kind": "managers_only",
                "worksheet": "Reporting",
            },
            files={
                "file": (
                    "Training Management 2025 - Managers Only.xlsx",
                    content.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            headers=_headers(1),
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    batch_id = stage_reporting("TM", "Employee TM")
    row = client.get(
        f"/client-imports/batches/{batch_id}/rows",
        headers=_headers(1),
    ).json()[0]
    assert row["normalized_payload"]["employee_id_source"] == "TM"
    assert row["review_status"] == "Pending"
    corrected = client.patch(
        f"/client-imports/rows/{row['id']}/correction",
        json={
            "normalized_payload": row["normalized_payload"],
            "validation_issues": [],
        },
        headers=_headers(1),
    )
    assert corrected.status_code == 200
    accepted = client.put(
        f"/client-imports/rows/{row['id']}/review",
        json={"review_status": "Accepted"},
        headers=_headers(1),
    )
    assert accepted.status_code == 200
    promoted = client.post(
        f"/client-imports/batches/{batch_id}/promote",
        headers=_headers(1),
    )
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["created_rows"] == 0
    assert promoted.json()["already_promoted_rows"] == 1

    unmatched_batch = stage_reporting("UNKNOWN-001", "Unmatched Employee")
    unmatched_row = client.get(
        f"/client-imports/batches/{unmatched_batch}/rows",
        headers=_headers(1),
    ).json()[0]
    correction = client.patch(
        f"/client-imports/rows/{unmatched_row['id']}/correction",
        json={
            "normalized_payload": unmatched_row["normalized_payload"],
            "validation_issues": [],
        },
        headers=_headers(1),
    )
    assert correction.status_code == 200
    accepted = client.put(
        f"/client-imports/rows/{unmatched_row['id']}/review",
        json={"review_status": "Accepted"},
        headers=_headers(1),
    )
    assert accepted.status_code == 200
    unresolved = client.post(
        f"/client-imports/batches/{unmatched_batch}/promote",
        headers=_headers(1),
    )
    assert unresolved.status_code == 422
    with test_session() as db:
        assert db.query(Employee).filter(
            Employee.company_id == 1,
            Employee.employee_id == "UNKNOWN-001",
        ).count() == 0


def test_client_workbook_mapping_rejects_formula_cost_conflicts_and_aggregates():
    from backend.app.services.client_workbook_import import (
        classify_and_map_client_row,
    )

    classification, normalized, issues = classify_and_map_client_row(
        "managers_only",
        "Catalog",
        2,
        {
            "Name": "Course",
            "Content": None,
            "Provider": "Provider",
            "Category": "Technical",
            "Certificate": "No",
            "Duration (hrs)": 8,
            "Delivery Style": "Online",
            "Cost ($)": 10,
            "Cost ($) Monetrary": 20,
        },
        "source-key",
    )
    assert classification == "Course Catalogue"
    assert normalized is not None
    assert normalized["course_cost"] is None
    assert issues[0]["code"] == "conflicting_cost_columns"

    formula_classification, formula_payload, formula_issues = (
        classify_and_map_client_row(
            "all_staff",
            "Catalog",
            2,
            {
                "Name": '=IMPORT("remote")',
                "Duration (hrs)": 16,
            },
            "formula-key",
        )
    )
    assert formula_classification == "Secondary Course Candidate"
    assert formula_payload is None
    assert formula_issues[0]["code"] == "formula_value_not_importable"

    secondary_classification, secondary_payload, secondary_issues = (
        classify_and_map_client_row(
            "all_staff",
            "Catalog",
            3,
            {
                "Name": "Course",
                "Duration (hrs)": 16,
                "Category": "Technical",
                "Delivery Style": "Online",
            },
            "secondary-key",
        )
    )
    assert secondary_classification == "Secondary Course Candidate"
    assert secondary_payload is not None
    assert secondary_issues[0]["code"] == "secondary_catalogue_reconciliation_required"

    artifact_classification, artifact_payload, artifact_issues = (
        classify_and_map_client_row(
            "all_staff",
            "Catalog",
            500,
            {"Trainer 1": True, "Trainer 2": True},
            "artifact-key",
        )
    )
    assert artifact_classification == "Validation Artifact - Excluded"
    assert artifact_payload is None
    assert artifact_issues[0]["code"] == "non_course_validation_artifact"

    planning_classification, _, planning_issues = classify_and_map_client_row(
        "managers_only",
        "Planning",
        2,
        {"Name": "Course", "Total Tainees": 20},
        "planning-key",
    )
    assert planning_classification == "Planning Aggregate - Excluded"
    assert planning_issues[0]["code"] == "aggregate_not_enrolment"


def test_formula_cells_are_retained_as_provenance_but_not_mapped(
    authorization_env,
):
    client, _ = authorization_env
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Catalog"
    sheet.append(["Name", "Duration (hrs)", "Category", "Delivery Style"])
    sheet.append(["=1+1", 16, "Technical", "Online"])
    content = BytesIO()
    workbook.save(content)

    staged = client.post(
        "/client-imports/staging",
        data={"workbook_kind": "all_staff"},
        files={
            "file": (
                "Training Catalog 2025 - All Staff.xlsx",
                content.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=_headers(1),
    )
    assert staged.status_code == 201
    row = client.get(
        f"/client-imports/batches/{staged.json()['id']}/rows",
        headers=_headers(1),
    ).json()[0]
    assert row["raw_payload"]["Name"] == "=1+1"
    assert row["normalized_payload"] is None
    assert row["row_classification"] == "Secondary Course Candidate"


def test_client_framework_parser_preserves_preamble_and_column_provenance():
    from backend.app.services.client_workbook_import import parse_client_workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Skill Matrix Definition"
    sheet.append(["Levels summary", "Technical scale guidance"])
    sheet.append(["Skill", "Who", None])
    sheet.append(["Bootloader/OTA", "Owner", "Specialized"])
    content = BytesIO()
    workbook.save(content)

    parsed = parse_client_workbook(
        content.getvalue(),
        "Skill Matrix.xlsx",
        "skill_matrix",
        "Skill Matrix Definition",
    )
    assert parsed["header_row"] == 2
    assert parsed["row_numbers"] == [3]
    assert parsed["columns"] == ["Skill", "Who", "Column C"]
    assert parsed["column_map"][2] == {
        "source_column": "C",
        "header": "Column C",
    }
    assert parsed["preamble_rows"] == [{
        "row_number": 1,
        "values": {"A": "Levels summary", "B": "Technical scale guidance"},
    }]


def test_skill_matrix_import_promotes_scoped_framework_data_idempotently(
    authorization_env,
):
    client, test_session = authorization_env
    workbook = Workbook()

    technical = workbook.active
    technical.title = "Skill Matrix Definition"
    technical.append(["Technical levels"])
    technical.append([
        "Skill", "Who", "Activity", "Technical Training", None,
        "L0 (Scored points: 0)", "L1 (Scored points: 1)",
        "L2 (Scored points: 4)", "L3 (Scored points: 8)",
        "L4 (Scored points: 12)",
    ])
    for skill, category in [("Skill Alpha", "Core Skill"), ("Skill Beta", "Specialized Skill")]:
        technical.append([
            skill, "Source owner", None, None, category,
            "L0 definition", "L1 definition", "L2 definition",
            "L3 definition", None,
        ])

    topics = workbook.create_sheet("Help File")
    topics.append(["Skill", "Technical Topic", "Definition"])
    topics.append(["Skill Alpha", "Common topic", "Alpha context"])
    topics.append(["Skill Beta", "Common topic", "Beta context"])

    soft = workbook.create_sheet("Soft Skills competences")
    soft.append([
        None, "Competency Framework", "Level 1", "Level 2", "Level 3",
        "Level 4", "Level 5",
    ])
    soft.append([
        None, "Communication", "Soft 1", "Soft 2", "Soft 3", "Soft 4", "Soft 5",
    ])

    requirements = workbook.create_sheet("Soft Skills reqtitle")
    requirements.append([
        "SW", "Competency/ Title", "Junior Engineer", None,
        "Senior Engineer", None,
    ])
    requirements.append([
        "1", "Communication", 1, "Junior expectation", 3, "Senior expectation",
    ])

    tracks = workbook.create_sheet("Titles vs Levels")
    tracks.append(["Expert track source"])
    tracks.append([
        None, "Experts' tracks",
        "Requriements(overall 13 scored core skill points among them:",
    ])
    tracks.append([None, "Classic AUTOSAR", "Unconfirmed source rule"])

    assessors = workbook.create_sheet("Assessors list")
    assessors.append(["Skill/Job Profile", "Assessor A", None])
    assessors.append(["Skill Alpha", True, "L2"])

    content = BytesIO()
    workbook.save(content)
    workbook_bytes = content.getvalue()
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    def stage_and_approve(sheet_name):
        response = client.post(
            "/client-imports/staging",
            data={
                "workbook_kind": "skill_matrix",
                "worksheet": sheet_name,
            },
            files={"file": ("Skill Matrix.xlsx", workbook_bytes, mime)},
            headers=_headers(1),
        )
        assert response.status_code == 201, response.text
        batch_id = response.json()["id"]
        rows = client.get(
            f"/client-imports/batches/{batch_id}/rows",
            headers=_headers(1),
        ).json()
        for row in rows:
            if row["normalized_payload"] is not None:
                reviewed = client.put(
                    f"/client-imports/rows/{row['id']}/review",
                    json={"review_status": "Accepted"},
                    headers=_headers(1),
                )
                assert reviewed.status_code == 200, reviewed.text
            else:
                rejected = client.put(
                    f"/client-imports/rows/{row['id']}/review",
                    json={"review_status": "Rejected"},
                    headers=_headers(1),
                )
                assert rejected.status_code == 200, rejected.text
        promoted = client.post(
            f"/client-imports/batches/{batch_id}/promote",
            headers=_headers(1),
        )
        assert promoted.status_code == 200, promoted.text
        return batch_id, promoted.json()

    technical_batch, technical_promotion = stage_and_approve("Skill Matrix Definition")
    assert technical_promotion["created_rows"] == 2
    _, topic_promotion = stage_and_approve("Help File")
    assert topic_promotion["created_rows"] == 2
    _, soft_promotion = stage_and_approve("Soft Skills competences")
    assert soft_promotion["created_rows"] == 1
    _, requirement_promotion = stage_and_approve("Soft Skills reqtitle")
    assert requirement_promotion["created_rows"] == 2
    _, track_promotion = stage_and_approve("Titles vs Levels")
    assert track_promotion["created_rows"] == 1
    _, assessor_promotion = stage_and_approve("Assessors list")
    assert assessor_promotion["created_rows"] == 1

    repeated = client.post(
        f"/client-imports/batches/{technical_batch}/promote",
        headers=_headers(1),
    )
    assert repeated.status_code == 200
    assert repeated.json()["created_rows"] == 0
    assert repeated.json()["already_promoted_rows"] == 2

    with test_session() as db:
        from backend.app.db.competency_framework import (
            AssessorAuthorization,
            CareerTrack,
            CompetencyFrameworkVersion,
            CompetencyLevel,
            CompetencyLevelDefinition,
            CompetencyProfileRequirement,
            CompetencyScale,
            CompetencyTopic,
            FrameworkCompetency,
        )

        framework = db.query(CompetencyFrameworkVersion).filter(
            CompetencyFrameworkVersion.company_id == 1,
        ).one()
        technical_scale = db.query(CompetencyScale).filter(
            CompetencyScale.framework_version_id == framework.id,
            CompetencyScale.scale_kind == "Technical",
        ).one()
        technical_levels = db.query(CompetencyLevel).filter(
            CompetencyLevel.scale_id == technical_scale.id,
        ).order_by(CompetencyLevel.order_index).all()
        assert [int(level.points) for level in technical_levels] == [0, 1, 4, 8, 12]
        assert framework.core_rule_enabled is False
        assert framework.experience_overlap_rule_enabled is False

        alpha = db.query(FrameworkCompetency).filter_by(
            framework_version_id=framework.id,
            competency_name="Skill Alpha",
        ).one()
        alpha_definitions = db.query(CompetencyLevelDefinition).filter_by(
            competency_id=alpha.id,
        ).all()
        l4 = next(
            definition for definition in alpha_definitions
            if definition.source_column == "L4"
        )
        assert l4.definition is None
        assert l4.definition_complete is False
        assert l4.source_row == 3

        same_named_topics = db.query(CompetencyTopic).filter_by(
            topic_name="Common topic",
        ).all()
        assert len(same_named_topics) == 2
        assert len({topic.competency_id for topic in same_named_topics}) == 2
        assert db.query(CompetencyProfileRequirement).count() == 2
        track = db.query(CareerTrack).filter_by(track_name="Classic AUTOSAR").one()
        assert track.rule_status == "Unconfirmed"
        assert track.core_points_threshold is None
        assert track.core_rule_enabled is False
        authorization = db.query(AssessorAuthorization).one()
        assert authorization.assessor_user_id is None
        assert authorization.authorization_status == "Pending Review"
        assert authorization.is_active is False

    framework_response = client.get(
        "/competency-frameworks/",
        headers=_headers(1),
    )
    assert framework_response.status_code == 200
    framework_id = framework_response.json()[0]["id"]
    framework_detail = client.get(
        f"/competency-frameworks/{framework_id}",
        headers=_headers(1),
    )
    assert framework_detail.status_code == 200
    imported_alpha = next(
        item for item in framework_detail.json()["competencies"]
        if item["competency_name"] == "Skill Alpha"
    )
    assert any(
        item["level_code"] == "L4" and not item["definition_complete"]
        for item in imported_alpha["level_definitions"]
    )
    owner_link = client.patch(
        f"/competency-frameworks/{framework_id}/competencies/{imported_alpha['id']}/owner",
        json={"employee_id": 10},
        headers=_headers(1),
    )
    assert owner_link.status_code == 200
    assert owner_link.json()["owner_employee_id"] == 10
    assert owner_link.json()["owner_source"] == "Source owner"
    foreign_owner = client.patch(
        f"/competency-frameworks/{framework_id}/competencies/{imported_alpha['id']}/owner",
        json={"employee_id": 21},
        headers=_headers(1),
    )
    assert foreign_owner.status_code == 404
    assert framework_detail.json()["career_tracks"][0]["rule_status"] == "Unconfirmed"
    authorizations = client.get(
        f"/competency-frameworks/{framework_id}/assessor-authorizations",
        headers=_headers(1),
    )
    assert authorizations.status_code == 200
    authorization = authorizations.json()[0]
    assert authorization["assessor_user_id"] is None
    linked = client.patch(
        f"/competency-frameworks/{framework_id}/assessor-authorizations/"
        f"{authorization['id']}/reconcile",
        json={"assessor_user_id": 1},
        headers=_headers(1),
    )
    assert linked.status_code == 200
    assert linked.json()["authorization_status"] == "Pending Review"
    assert linked.json()["is_active"] is False
    approved = client.put(
        f"/competency-frameworks/{framework_id}/assessor-authorizations/"
        f"{authorization['id']}/review",
        json={"authorization_status": "Approved"},
        headers=_headers(1),
    )
    assert approved.status_code == 200
    assert approved.json()["is_active"] is True


def test_certificate_issuance_requires_completed_certificate_course(
    authorization_env,
):
    client, test_session = authorization_env
    with test_session() as db:
        db.query(Course).filter(Course.id == 1).update(
            {"provides_certificate": True}
        )
        db.commit()

    incomplete = client.post(
        "/course-certificates/enrollments/1?company_id=1",
        json={"certificate_number": "CERT-1"},
        headers=_headers(1),
    )
    assert incomplete.status_code == 409

    issued = client.post(
        "/course-certificates/enrollments/4?company_id=1",
        json={"certificate_number": "CERT-4"},
        headers=_headers(1),
    )
    assert issued.status_code == 201
    assert issued.json()["enrollment_id"] == 4
    assert issued.json()["certificate_number"] == "CERT-4"

    duplicate = client.post(
        "/course-certificates/enrollments/4?company_id=1",
        json={"certificate_number": "CERT-4"},
        headers=_headers(1),
    )
    assert duplicate.status_code == 409
