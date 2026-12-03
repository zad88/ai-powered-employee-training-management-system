from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    AuthContext,
    allowed_employee_ids,
    ensure_employee_access,
    get_auth_context,
    get_db,
    get_membership_employee,
)

from backend.app.db.competency_framework import (
    AssessorAuthorization,
    CompetencyAssessmentTopicEvidence,
    CompetencyFrameworkVersion,
    CompetencyLevel,
    CompetencyProfileCompetency,
    CompetencyScale,
    CompetencyTopic,
    FrameworkCompetency,
)
from backend.app.db.skill_assessment import SkillAssessment
from backend.app.db.employee import Employee
from backend.app.db.skill import Skill

from backend.app.schemas.skill_assessment import (
    FrameworkTopicEvidenceInput,
    FrameworkAssessmentReview,
    FrameworkAssessorEvaluation,
    FrameworkManagerAssessmentUpdate,
    FrameworkSelfAssessmentCreate,
    SkillAssessmentCreate,
    SkillAssessmentUpdate,
    SkillAssessmentReview,
    SkillAssessmentResponse,
)


router = APIRouter(
    prefix="/skill-assessments",
    tags=["Skill Assessments"]
)


def _framework_assessment(
    assessment_id: int,
    company_id: int,
    db: Session,
) -> SkillAssessment:
    assessment = db.query(SkillAssessment).filter(
        SkillAssessment.assessment_id == assessment_id,
        SkillAssessment.company_id == company_id,
        SkillAssessment.competency_id.is_not(None),
    ).first()
    if assessment is None:
        raise HTTPException(404, "Framework assessment not found.")
    return assessment


def _framework_competency(
    competency_id: int,
    company_id: int,
    db: Session,
) -> tuple[FrameworkCompetency, CompetencyFrameworkVersion, CompetencyScale]:
    result = db.query(
        FrameworkCompetency,
        CompetencyFrameworkVersion,
        CompetencyScale,
    ).join(
        CompetencyFrameworkVersion,
        CompetencyFrameworkVersion.id
        == FrameworkCompetency.framework_version_id,
    ).join(
        CompetencyScale,
        CompetencyScale.id == FrameworkCompetency.scale_id,
    ).filter(
        FrameworkCompetency.id == competency_id,
        FrameworkCompetency.company_id == company_id,
        CompetencyFrameworkVersion.company_id == company_id,
    ).first()
    if result is None:
        raise HTTPException(404, "Competency not found in this company.")
    competency, framework, scale = result
    if framework.status != "Published":
        raise HTTPException(409, "Assessments require a published framework.")
    if scale.scale_kind != competency.competency_kind:
        raise HTTPException(409, "Competency scale configuration is inconsistent.")
    return competency, framework, scale


def _framework_level(
    level_id: int,
    scale_id: int,
    db: Session,
) -> CompetencyLevel:
    level = db.query(CompetencyLevel).filter(
        CompetencyLevel.id == level_id,
        CompetencyLevel.scale_id == scale_id,
    ).first()
    if level is None:
        raise HTTPException(422, "Proficiency level does not belong to this competency.")
    return level


def _save_topic_evidence(
    assessment: SkillAssessment,
    entries: list[FrameworkTopicEvidenceInput],
    db: Session,
) -> None:
    topic_ids = [entry.topic_id for entry in entries]
    if len(topic_ids) != len(set(topic_ids)):
        raise HTTPException(422, "Topic evidence may list each topic only once.")

    for entry in entries:
        topic = db.query(CompetencyTopic).filter(
            CompetencyTopic.id == entry.topic_id,
            CompetencyTopic.competency_id == assessment.competency_id,
        ).first()
        if topic is None:
            raise HTTPException(
                422,
                "Every evidence topic must belong to the assessed competency.",
            )
        evidence = db.query(CompetencyAssessmentTopicEvidence).filter(
            CompetencyAssessmentTopicEvidence.assessment_id
            == assessment.assessment_id,
            CompetencyAssessmentTopicEvidence.topic_id == topic.id,
        ).first()
        if evidence is None:
            evidence = CompetencyAssessmentTopicEvidence(
                assessment_id=assessment.assessment_id,
                topic_id=topic.id,
            )
            db.add(evidence)
        values = entry.model_dump(exclude_unset=True)
        for field in ("evidence", "mentoring_or_lectures", "manager_feedback"):
            if field in values:
                setattr(evidence, field, values[field])


def _require_assessor_authorization(
    assessment: SkillAssessment,
    competency: FrameworkCompetency,
    level: CompetencyLevel,
    context: AuthContext,
    db: Session,
) -> None:
    today = date.today()
    authorizations = db.query(AssessorAuthorization).filter(
        AssessorAuthorization.company_id == context.company_id,
        AssessorAuthorization.framework_version_id
        == competency.framework_version_id,
        AssessorAuthorization.assessor_user_id == context.user.user_id,
        AssessorAuthorization.authorization_status == "Approved",
        AssessorAuthorization.is_active.is_(True),
        AssessorAuthorization.maximum_level_id.is_not(None),
        or_(
            AssessorAuthorization.effective_from.is_(None),
            AssessorAuthorization.effective_from <= today,
        ),
        or_(
            AssessorAuthorization.effective_to.is_(None),
            AssessorAuthorization.effective_to >= today,
        ),
    ).all()

    for authorization in authorizations:
        if assessment.nominated_assessor_user_id not in (
            None,
            context.user.user_id,
        ):
            continue
        is_authorized = authorization.competency_id == competency.id
        if authorization.profile_id is not None:
            is_authorized = is_authorized or db.query(
                CompetencyProfileCompetency.id
            ).filter(
                CompetencyProfileCompetency.company_id == context.company_id,
                CompetencyProfileCompetency.profile_id
                == authorization.profile_id,
                CompetencyProfileCompetency.competency_id == competency.id,
            ).first() is not None
        if not is_authorized:
            continue
        maximum = db.query(CompetencyLevel).filter(
            CompetencyLevel.id == authorization.maximum_level_id,
            CompetencyLevel.scale_id == competency.scale_id,
        ).first()
        if maximum is not None and level.order_index <= maximum.order_index:
            return

    raise HTTPException(
        403,
        "No active assessor authorization permits this competency and level.",
    )


@router.post(
    "/",
    response_model=SkillAssessmentResponse,
    status_code=201
)
def create_skill_assessment(
    company_id: int,
    assessment_data: SkillAssessmentCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db)
):
    if company_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="Invalid company ID"
        )

    employee = ensure_employee_access(
        context,
        db,
        assessment_data.employee_id,
    )
    if (
        context.role == "Employee"
        and assessment_data.assessment_source != "Self-Assessment"
    ):
        raise HTTPException(
            status_code=422,
            detail="Employees may only submit self-assessments.",
        )
    actor = get_membership_employee(context, db, required=False)

    skill = db.query(Skill).filter(
        Skill.skill_id == assessment_data.skill_id
    ).first()

    if skill is None:
        raise HTTPException(
            status_code=404,
            detail="Skill not found"
        )

    new_assessment = SkillAssessment(
        **assessment_data.model_dump(),
        company_id=company_id,
        assessed_by=actor.id if actor else None,
        assessed_by_user_id=context.user.user_id,
        evidence_status="Pending Review"
    )

    try:
        db.add(new_assessment)
        db.commit()
        db.refresh(new_assessment)
    except Exception:
        db.rollback()
        raise

    return new_assessment


@router.post(
    "/framework",
    response_model=SkillAssessmentResponse,
    status_code=201,
)
def create_framework_self_assessment(
    data: FrameworkSelfAssessmentCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    employee = ensure_employee_access(context, db, data.employee_id)
    actor = get_membership_employee(context, db)
    if actor.id != employee.id:
        raise HTTPException(
            403,
            "Self-assessments can only be submitted for the signed-in employee.",
        )
    competency, _, scale = _framework_competency(
        data.competency_id,
        context.company_id,
        db,
    )
    _framework_level(data.level_id, scale.id, db)
    if data.nominated_assessor_user_id is not None:
        authorizations = db.query(AssessorAuthorization).filter(
            AssessorAuthorization.company_id == context.company_id,
            AssessorAuthorization.framework_version_id
            == competency.framework_version_id,
            AssessorAuthorization.assessor_user_id
            == data.nominated_assessor_user_id,
            AssessorAuthorization.authorization_status == "Approved",
            AssessorAuthorization.is_active.is_(True),
            or_(
                AssessorAuthorization.effective_from.is_(None),
                AssessorAuthorization.effective_from <= date.today(),
            ),
            or_(
                AssessorAuthorization.effective_to.is_(None),
                AssessorAuthorization.effective_to >= date.today(),
            ),
        ).all()
        authorized = False
        for authorization in authorizations:
            authorized = authorization.competency_id == competency.id
            if authorization.profile_id is not None:
                authorized = authorized or db.query(
                    CompetencyProfileCompetency.id
                ).filter(
                    CompetencyProfileCompetency.company_id == context.company_id,
                    CompetencyProfileCompetency.profile_id
                    == authorization.profile_id,
                    CompetencyProfileCompetency.competency_id == competency.id,
                ).first() is not None
            if authorized:
                break
        if not authorized:
            raise HTTPException(
                422,
                "The nominated assessor has no approved authorization for this competency.",
            )

    assessment = SkillAssessment(
        company_id=context.company_id,
        employee_id=employee.id,
        competency_id=competency.id,
        self_assessed_level_id=data.level_id,
        nominated_assessor_user_id=data.nominated_assessor_user_id,
        assessment_source="Self-Assessment",
        evidence_quality="Medium",
        evidence_title=data.evidence_title,
        evidence_description=data.evidence_description,
        assessment_date=data.assessment_date,
        evidence_status="Pending Review",
        assessed_by=actor.id,
        assessed_by_user_id=context.user.user_id,
    )
    db.add(assessment)
    db.flush()
    _save_topic_evidence(assessment, data.topic_evidence, db)
    db.commit()
    db.refresh(assessment)
    return assessment


@router.put(
    "/framework/{assessment_id}/manager-assessment",
    response_model=SkillAssessmentResponse,
)
def update_framework_manager_assessment(
    assessment_id: int,
    data: FrameworkManagerAssessmentUpdate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    assessment = _framework_assessment(
        assessment_id,
        context.company_id,
        db,
    )
    ensure_employee_access(context, db, assessment.employee_id)
    competency, _, scale = _framework_competency(
        assessment.competency_id,
        context.company_id,
        db,
    )
    _framework_level(data.level_id, scale.id, db)
    if assessment.evidence_status == "Approved":
        raise HTTPException(409, "Approved assessments are immutable.")
    assessment.manager_assessed_level_id = data.level_id
    assessment.manager_feedback = data.manager_feedback
    assessment.mentoring_or_lectures = data.mentoring_or_lectures
    assessment.evidence_status = "Pending Review"
    assessment.confirmed_level_id = None
    assessment.reviewed_by = None
    assessment.reviewed_by_user_id = None
    assessment.review_comments = None
    actor = get_membership_employee(context, db, required=False)
    assessment.assessed_by = actor.id if actor else None
    assessment.assessed_by_user_id = context.user.user_id
    _save_topic_evidence(assessment, data.topic_evidence, db)
    db.commit()
    db.refresh(assessment)
    return assessment


@router.put(
    "/framework/{assessment_id}/assessor-evaluation",
    response_model=SkillAssessmentResponse,
)
def submit_framework_assessor_evaluation(
    assessment_id: int,
    data: FrameworkAssessorEvaluation,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    assessment = _framework_assessment(
        assessment_id,
        context.company_id,
        db,
    )
    ensure_employee_access(context, db, assessment.employee_id)
    competency, _, scale = _framework_competency(
        assessment.competency_id,
        context.company_id,
        db,
    )
    level = _framework_level(data.level_id, scale.id, db)
    _require_assessor_authorization(
        assessment,
        competency,
        level,
        context,
        db,
    )
    if assessment.evidence_status == "Approved":
        raise HTTPException(409, "Approved assessments are immutable.")
    assessment.assessor_evaluation_level_id = level.id
    assessment.nominated_assessor_user_id = context.user.user_id
    assessment.assessor_comments = data.assessor_comments
    assessment.evidence_status = "Pending Review"
    assessment.confirmed_level_id = None
    assessment.reviewed_by = None
    assessment.reviewed_by_user_id = None
    assessment.review_comments = None
    actor = get_membership_employee(context, db, required=False)
    assessment.assessed_by = actor.id if actor else None
    assessment.assessed_by_user_id = context.user.user_id
    _save_topic_evidence(assessment, data.topic_evidence, db)
    db.commit()
    db.refresh(assessment)
    return assessment


@router.put(
    "/framework/{assessment_id}/review",
    response_model=SkillAssessmentResponse,
)
def review_framework_assessment(
    assessment_id: int,
    data: FrameworkAssessmentReview,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    if context.role not in {"Training Manager", "Director"}:
        raise HTTPException(403, "Only a training manager or director may approve assessments.")
    assessment = _framework_assessment(
        assessment_id,
        context.company_id,
        db,
    )
    ensure_employee_access(context, db, assessment.employee_id)
    if assessment.evidence_status != "Pending Review":
        raise HTTPException(409, "Only pending assessments can be reviewed.")
    if data.evidence_status == "Approved":
        if assessment.assessor_evaluation_level_id is None:
            raise HTTPException(
                422,
                "An authorized assessor evaluation is required before approval.",
            )
        assessment.confirmed_level_id = assessment.assessor_evaluation_level_id
    else:
        assessment.confirmed_level_id = None
    assessment.evidence_status = data.evidence_status
    assessment.review_comments = data.review_comments
    reviewer = get_membership_employee(context, db, required=False)
    assessment.reviewed_by = reviewer.id if reviewer else None
    assessment.reviewed_by_user_id = context.user.user_id
    db.commit()
    db.refresh(assessment)
    return assessment


@router.get(
    "/",
    response_model=list[SkillAssessmentResponse]
)
def get_skill_assessments(
    company_id: int,
    employee_id: int | None = None,
    skill_id: int | None = None,
    competency_id: int | None = None,
    evidence_status: str | None = None,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db)
):
    query = db.query(SkillAssessment).filter(
        SkillAssessment.company_id == company_id
    )
    employee_ids = allowed_employee_ids(context, db)
    if employee_ids is not None:
        query = query.filter(SkillAssessment.employee_id.in_(employee_ids))

    if employee_id is not None:
        query = query.filter(
            SkillAssessment.employee_id == employee_id
        )

    if skill_id is not None:
        query = query.filter(
            SkillAssessment.skill_id == skill_id
        )

    if competency_id is not None:
        query = query.filter(
            SkillAssessment.competency_id == competency_id
        )

    if evidence_status is not None:
        if evidence_status not in (
            "Pending Review",
            "Approved",
            "Rejected"
        ):
            raise HTTPException(
                status_code=422,
                detail="Invalid evidence status"
            )

        query = query.filter(
            SkillAssessment.evidence_status == evidence_status
        )

    return query.order_by(
        SkillAssessment.assessment_date.desc(),
        SkillAssessment.assessment_id.desc()
    ).all()


@router.get(
    "/{assessment_id}",
    response_model=SkillAssessmentResponse
)
def get_skill_assessment(
    assessment_id: int,
    company_id: int,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db)
):
    assessment = db.query(SkillAssessment).filter(
        SkillAssessment.assessment_id == assessment_id,
        SkillAssessment.company_id == company_id
    ).first()

    if assessment is None:
        raise HTTPException(
            status_code=404,
            detail="Skill assessment not found"
        )

    ensure_employee_access(context, db, assessment.employee_id)
    return assessment


@router.put(
    "/{assessment_id}",
    response_model=SkillAssessmentResponse
)
def update_skill_assessment(
    assessment_id: int,
    company_id: int,
    assessment_data: SkillAssessmentUpdate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db)
):
    assessment = db.query(SkillAssessment).filter(
        SkillAssessment.assessment_id == assessment_id,
        SkillAssessment.company_id == company_id
    ).first()

    if assessment is None:
        raise HTTPException(
            status_code=404,
            detail="Skill assessment not found"
        )

    ensure_employee_access(context, db, assessment.employee_id)
    if assessment.competency_id is not None:
        raise HTTPException(
            409,
            "Framework assessments must use the framework-specific workflow.",
        )
    update_data = assessment_data.model_dump(
        exclude_unset=True
    )

    new_assessment_date = update_data.get(
        "assessment_date",
        assessment.assessment_date
    )

    new_expiry_date = update_data.get(
        "expiry_date",
        assessment.expiry_date
    )

    if (
        new_expiry_date is not None
        and new_expiry_date < new_assessment_date
    ):
        raise HTTPException(
            status_code=422,
            detail="Expiry date cannot be before assessment date"
        )

    evidence_fields = {
        "proficiency_level",
        "assessment_source",
        "assessment_score",
        "evidence_quality",
        "evidence_title",
        "evidence_description",
        "assessment_date",
        "expiry_date",
        "assessor_comments",
    }

    evidence_changed = any(
        field in evidence_fields
        for field in update_data
    )

    for field, value in update_data.items():
        setattr(assessment, field, value)

    if evidence_changed:
        assessment.evidence_status = "Pending Review"
        assessment.reviewed_by = None
        assessment.reviewed_by_user_id = None

    try:
        db.commit()
        db.refresh(assessment)
    except Exception:
        db.rollback()
        raise

    return assessment


@router.put(
    "/{assessment_id}/review",
    response_model=SkillAssessmentResponse
)
def review_skill_assessment(
    assessment_id: int,
    company_id: int,
    review_data: SkillAssessmentReview,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db)
):
    assessment = db.query(SkillAssessment).filter(
        SkillAssessment.assessment_id == assessment_id,
        SkillAssessment.company_id == company_id
    ).first()

    if assessment is None:
        raise HTTPException(
            status_code=404,
            detail="Skill assessment not found"
        )

    ensure_employee_access(context, db, assessment.employee_id)
    if assessment.competency_id is not None:
        raise HTTPException(
            409,
            "Framework assessments must use the framework-specific workflow.",
        )
    assessment.evidence_status = review_data.evidence_status
    reviewer = get_membership_employee(context, db, required=False)
    assessment.reviewed_by = reviewer.id if reviewer else None
    assessment.reviewed_by_user_id = context.user.user_id

    try:
        db.commit()
        db.refresh(assessment)
    except Exception:
        db.rollback()
        raise

    return assessment


@router.delete("/{assessment_id}")
def delete_skill_assessment(
    assessment_id: int,
    company_id: int,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db)
):
    assessment = db.query(SkillAssessment).filter(
        SkillAssessment.assessment_id == assessment_id,
        SkillAssessment.company_id == company_id
    ).first()

    if assessment is None:
        raise HTTPException(
            status_code=404,
            detail="Skill assessment not found"
        )

    ensure_employee_access(context, db, assessment.employee_id)
    if assessment.competency_id is not None:
        raise HTTPException(
            409,
            "Framework assessment history cannot be deleted.",
        )
    try:
        db.delete(assessment)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Skill assessment deleted successfully"
    }
