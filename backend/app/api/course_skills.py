import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    AuthContext,
    ensure_employee_access,
    get_auth_context,
    get_db,
    get_membership_employee,
)
from backend.app.db.course import Course
from backend.app.db.course_skill import CourseSkill
from backend.app.db.skill import Skill
from backend.app.db.competency_framework import (
    CompetencyFrameworkVersion,
    CompetencyLevel,
    CompetencyScale,
    FrameworkCompetency,
)
from backend.app.core.llm import get_llm
from backend.app.schemas.course_skill import (
    CourseSkillCreate,
    CourseSkillApproval,
    CourseSkillAISuggestionRequest,
    CourseSkillResponse
)


router = APIRouter(
    prefix="/course-skills",
    tags=["Course Skills"]
)


def _validate_framework_mapping(
    competency_id: int,
    level_id: int | None,
    company_id: int,
    db: Session,
) -> None:
    competency = db.query(FrameworkCompetency).filter(
        FrameworkCompetency.id == competency_id,
        FrameworkCompetency.company_id == company_id,
    ).first()
    if competency is None:
        raise HTTPException(404, "Competency not found in this company.")
    framework = db.query(CompetencyFrameworkVersion).filter(
        CompetencyFrameworkVersion.id == competency.framework_version_id,
        CompetencyFrameworkVersion.company_id == company_id,
    ).first()
    if framework is None or framework.status != "Published":
        raise HTTPException(
            409,
            "Course mappings require a published competency framework.",
        )
    if level_id is not None:
        level = db.query(CompetencyLevel).join(
            CompetencyScale,
            CompetencyScale.id == CompetencyLevel.scale_id,
        ).filter(
            CompetencyLevel.id == level_id,
            CompetencyLevel.scale_id == competency.scale_id,
            CompetencyScale.framework_version_id == framework.id,
        ).first()
        if level is None:
            raise HTTPException(
                422,
                "Mapped level must belong to the competency's proficiency scale.",
            )


# 1. CONNECT COURSE TO SKILL
@router.post("/ai-suggestions", status_code=201)
def suggest_framework_course_mappings(
    company_id: int,
    data: CourseSkillAISuggestionRequest,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    framework = db.query(CompetencyFrameworkVersion).filter(
        CompetencyFrameworkVersion.id == data.framework_version_id,
        CompetencyFrameworkVersion.company_id == company_id,
        CompetencyFrameworkVersion.status == "Published",
    ).first()
    if framework is None:
        raise HTTPException(
            404,
            "Published competency framework version not found.",
        )
    courses = db.query(Course).filter(
        Course.company_id == company_id,
        Course.is_active.is_(True),
    ).order_by(Course.id).limit(100).all()
    competency_query = db.query(FrameworkCompetency).filter(
        FrameworkCompetency.company_id == company_id,
        FrameworkCompetency.framework_version_id == framework.id,
    )
    if data.competency_ids is not None:
        competency_query = competency_query.filter(
            FrameworkCompetency.id.in_(set(data.competency_ids))
        )
    competencies = competency_query.order_by(
        FrameworkCompetency.id
    ).limit(100).all()
    if data.competency_ids is not None and len(competencies) != len(
        set(data.competency_ids)
    ):
        raise HTTPException(
            422,
            "Every requested competency must belong to this company and framework.",
        )
    if not courses or not competencies:
        return {"suggestions": [], "created_count": 0}

    course_candidates = [
        {
            "course_id": course.id,
            "title": course.course_title,
            "category": course.course_category,
            "description": (course.course_description or "")[:1000],
        }
        for course in courses
    ]
    competency_candidates = [
        {
            "competency_id": competency.id,
            "name": competency.competency_name,
            "kind": competency.competency_kind,
            "description": (competency.description or "")[:1000],
        }
        for competency in competencies
    ]
    prompt = (
        "Suggest only plausible training-course to competency mappings from "
        "the exact candidates below. Do not invent IDs, courses, competencies, "
        "proficiency levels, or official outcomes. Return JSON only as an array "
        'of objects with exactly "course_id", "competency_id", and "reason". '
        "The reason must be concise and grounded in the supplied text. "
        "Return an empty array when there is no clear match.\n"
        f"COURSES: {json.dumps(course_candidates, ensure_ascii=False)}\n"
        f"COMPETENCIES: {json.dumps(competency_candidates, ensure_ascii=False)}"
    )
    response = get_llm().invoke(prompt)
    if not isinstance(response.content, str) or not response.content.strip():
        raise HTTPException(502, "The AI provider returned an empty suggestion response.")
    raw = response.content.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        raw = raw.rsplit("```", 1)[0].strip()
    try:
        suggestions = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(502, "The AI provider returned malformed JSON.") from exc
    if not isinstance(suggestions, list):
        raise HTTPException(502, "The AI response must be a JSON array.")

    valid_course_ids = {course.id for course in courses}
    valid_competency_ids = {competency.id for competency in competencies}
    seen_pairs = set()
    pending = []
    for suggestion in suggestions:
        if (
            not isinstance(suggestion, dict)
            or set(suggestion) != {"course_id", "competency_id", "reason"}
            or not isinstance(suggestion["course_id"], int)
            or not isinstance(suggestion["competency_id"], int)
            or not isinstance(suggestion["reason"], str)
            or not suggestion["reason"].strip()
            or len(suggestion["reason"]) > 2000
        ):
            raise HTTPException(502, "The AI response contains an invalid mapping.")
        course_id = suggestion["course_id"]
        competency_id = suggestion["competency_id"]
        pair = (course_id, competency_id)
        if (
            course_id not in valid_course_ids
            or competency_id not in valid_competency_ids
            or pair in seen_pairs
        ):
            raise HTTPException(
                502,
                "The AI response referenced an unknown or duplicate candidate.",
            )
        seen_pairs.add(pair)
        existing = db.query(CourseSkill.id).filter(
            CourseSkill.company_id == company_id,
            CourseSkill.course_id == course_id,
            CourseSkill.competency_id == competency_id,
        ).first()
        if existing is None:
            pending.append(CourseSkill(
                company_id=company_id,
                course_id=course_id,
                competency_id=competency_id,
                mapping_origin="AI Suggested",
                mapping_notes=suggestion["reason"].strip(),
                approval_status="Pending",
            ))

    db.add_all(pending)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409,
            "Course mapping suggestions conflicted with another update.",
        ) from exc
    return {
        "suggestions": [
            {
                "id": item.id,
                "course_id": item.course_id,
                "competency_id": item.competency_id,
                "mapping_origin": item.mapping_origin,
                "approval_status": item.approval_status,
                "mapping_notes": item.mapping_notes,
            }
            for item in pending
        ],
        "created_count": len(pending),
    }


@router.post("/", response_model=CourseSkillResponse, status_code=201)
def create_course_skill(
    company_id: int,
    association_data: CourseSkillCreate,
    db: Session = Depends(get_db)
):
    course = db.query(Course).filter(
        Course.id == association_data.course_id,
        Course.company_id == company_id
    ).first()

    if course is None:
        raise HTTPException(
            status_code=404,
            detail="Course not found in this company"
        )

    if association_data.skill_id is not None:
        skill = db.query(Skill).filter(
            Skill.skill_id == association_data.skill_id
        ).first()
        if skill is None:
            raise HTTPException(404, "Skill not found")
    else:
        if association_data.competency_id is None:
            raise HTTPException(422, "A skill or competency mapping is required.")
        _validate_framework_mapping(
            association_data.competency_id,
            association_data.competency_level_id,
            company_id,
            db,
        )

    existing_query = db.query(CourseSkill).filter(
        CourseSkill.company_id == company_id,
        CourseSkill.course_id == association_data.course_id,
    )
    if association_data.skill_id is not None:
        existing_query = existing_query.filter(
            CourseSkill.skill_id == association_data.skill_id
        )
    else:
        existing_query = existing_query.filter(
            CourseSkill.competency_id == association_data.competency_id
        )
    existing = existing_query.first()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="This course is already connected to this skill"
        )

    new_association = CourseSkill(
        **association_data.model_dump(),
        company_id=company_id,
        approval_status="Pending"
    )

    db.add(new_association)
    db.commit()
    db.refresh(new_association)

    return new_association


# 2. GET COURSE-SKILL ASSOCIATIONS
@router.get("/", response_model=list[CourseSkillResponse])
def get_course_skills(
    company_id: int,
    course_id: int | None = None,
    competency_id: int | None = None,
    approval_status: str | None = None,
    db: Session = Depends(get_db)
):
    query = db.query(CourseSkill).join(
        Course,
        CourseSkill.course_id == Course.id,
    ).filter(
        CourseSkill.company_id == company_id,
        Course.company_id == company_id,
    )

    if course_id is not None:
        query = query.filter(
            CourseSkill.course_id == course_id
        )

    if competency_id is not None:
        query = query.filter(CourseSkill.competency_id == competency_id)

    if approval_status is not None:
        query = query.filter(
            CourseSkill.approval_status == approval_status
        )

    return query.all()


@router.get("/recommendations")
def get_approved_course_recommendations(
    company_id: int,
    competency_id: int,
    employee_id: int,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ensure_employee_access(context, db, employee_id)
    mappings = db.query(CourseSkill, Course).join(
        Course,
        Course.id == CourseSkill.course_id,
    ).filter(
        CourseSkill.company_id == company_id,
        CourseSkill.competency_id == competency_id,
        CourseSkill.approval_status == "Approved",
        Course.company_id == company_id,
        Course.is_active.is_(True),
    ).order_by(Course.course_title, Course.id).all()
    return [
        {
            "course_id": course.id,
            "course_title": course.course_title,
            "course_category": course.course_category,
            "course_duration_hours": course.course_duration_hours,
            "course_provider": course.course_provider,
            "course_cost": course.course_cost,
            "currency": course.currency,
            "mapping_id": mapping.id,
            "competency_id": mapping.competency_id,
        }
        for mapping, course in mappings
    ]


# 3. APPROVE OR REJECT COURSE-SKILL ASSOCIATION
@router.put("/{association_id}/approval", response_model=CourseSkillResponse)
def approve_course_skill(
    association_id: int,
    company_id: int,
    approval_data: CourseSkillApproval,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db)
):
    association = db.query(CourseSkill).join(
        Course,
        CourseSkill.course_id == Course.id,
    ).filter(
        CourseSkill.id == association_id,
        CourseSkill.company_id == company_id,
        Course.company_id == company_id,
    ).first()

    if association is None:
        raise HTTPException(
            status_code=404,
            detail="Course-skill association not found"
        )

    association.approval_status = approval_data.approval_status
    approver = get_membership_employee(context, db, required=False)
    association.approved_by = approver.id if approver else None
    association.approved_by_user_id = context.user.user_id

    db.commit()
    db.refresh(association)

    return association