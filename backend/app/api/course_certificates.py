from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    AuthContext,
    allowed_employee_ids,
    ensure_employee_access,
    get_auth_context,
    get_db,
)
from backend.app.db.course import Course
from backend.app.db.course_certificate import CourseCertificate
from backend.app.db.employee import Employee
from backend.app.db.enrollment import Enrollment
from backend.app.schemas.course_certificate import (
    CourseCertificateIssue,
    CourseCertificateResponse,
)


router = APIRouter(
    prefix="/course-certificates",
    tags=["Course Certificates"],
)


def _certificate_query(db: Session, company_id: int):
    return db.query(CourseCertificate).join(
        Enrollment,
        CourseCertificate.enrollment_id == Enrollment.enrollment_id,
    ).join(
        Employee,
        Enrollment.employee_id == Employee.id,
    ).join(
        Course,
        Enrollment.course_id == Course.id,
    ).filter(
        CourseCertificate.company_id == company_id,
        Enrollment.company_id == company_id,
        Employee.company_id == company_id,
        Course.company_id == company_id,
    )


@router.post(
    "/enrollments/{enrollment_id}",
    response_model=CourseCertificateResponse,
    status_code=201,
)
def issue_course_certificate(
    enrollment_id: int,
    company_id: int,
    data: CourseCertificateIssue,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    enrollment = db.query(Enrollment).join(
        Employee,
        Employee.id == Enrollment.employee_id,
    ).join(
        Course,
        Course.id == Enrollment.course_id,
    ).filter(
        Enrollment.enrollment_id == enrollment_id,
        Enrollment.company_id == company_id,
        Employee.company_id == company_id,
        Course.company_id == company_id,
    ).first()
    if enrollment is None:
        raise HTTPException(404, "Enrollment not found.")
    ensure_employee_access(context, db, enrollment.employee_id)
    if enrollment.status != "Completed":
        raise HTTPException(
            409,
            "A certificate can only be issued for a completed enrollment.",
        )
    course = db.query(Course).filter(
        Course.id == enrollment.course_id,
        Course.company_id == company_id,
    ).first()
    if course is None or not course.provides_certificate:
        raise HTTPException(
            409,
            "The enrolled course is not configured to provide a certificate.",
        )
    if db.query(CourseCertificate.id).filter(
        CourseCertificate.enrollment_id == enrollment_id,
        CourseCertificate.company_id == company_id,
    ).first() is not None:
        raise HTTPException(409, "A certificate already exists for this enrollment.")

    certificate = CourseCertificate(
        company_id=company_id,
        enrollment_id=enrollment_id,
        certificate_number=data.certificate_number,
        certificate_uri=data.certificate_uri,
        issued_at=datetime.now(timezone.utc),
        issued_by_user_id=context.user.user_id,
    )
    db.add(certificate)
    try:
        db.commit()
        db.refresh(certificate)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409,
            "A certificate already exists for this enrollment.",
        ) from exc
    return certificate


@router.get("/", response_model=list[CourseCertificateResponse])
def list_course_certificates(
    company_id: int,
    employee_id: int | None = None,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    query = _certificate_query(db, company_id)
    employee_ids = allowed_employee_ids(context, db)
    if employee_ids is not None:
        query = query.filter(Enrollment.employee_id.in_(employee_ids))
    if employee_id is not None:
        query = query.filter(Enrollment.employee_id == employee_id)
    return query.order_by(CourseCertificate.issued_at.desc()).all()
