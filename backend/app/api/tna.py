import logging

from fastapi import APIRouter, Depends, HTTPException
from openai import OpenAIError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    AuthContext,
    allowed_employee_ids,
    ensure_employee_access,
    get_auth_context,
    get_db,
)
from backend.app.db.competency_framework import CompetencyFrameworkVersion
from backend.app.services.tna_service import (
    analyze_company_tna,
    analyze_framework_tna,
)
from backend.app.agents.orchestrator import (
    recommendation_orchestrator,
    training_orchestrator,
)
from backend.app.agents.course_recommendations import explain_recommendations
from backend.app.schemas.training_plan import RecommendationPlanCreate
from backend.app.services.course_recommendations import approved_course_mappings


router = APIRouter(
    prefix="/tna",
    tags=["Training Need Analysis"]
)
logger = logging.getLogger(__name__)


@router.get("/")
def get_company_tna(
    company_id: int,
    framework_version_id: int | None = None,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db)
):
    """Return the existing rule-based TNA analysis."""

    if company_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Company ID must be a positive integer"
        )

    if framework_version_id is not None:
        framework = db.query(CompetencyFrameworkVersion).filter(
            CompetencyFrameworkVersion.id == framework_version_id,
            CompetencyFrameworkVersion.company_id == company_id,
        ).first()
        if framework is None:
            raise HTTPException(404, "Competency framework version not found.")
        if framework.status != "Published":
            raise HTTPException(
                409,
                "TNA requires a published competency framework version.",
            )
        return analyze_framework_tna(
            db=db,
            company_id=company_id,
            framework_version_id=framework_version_id,
            employee_ids=allowed_employee_ids(context, db),
        )

    return analyze_company_tna(
        db=db,
        company_id=company_id,
        employee_ids=allowed_employee_ids(context, db),
    )


@router.get("/course-recommendations")
def get_tna_course_recommendations(
    company_id: int,
    framework_version_id: int | None = None,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    analysis = get_company_tna(company_id, framework_version_id, context, db)
    target_type = "competency_id" if framework_version_id is not None else "skill_id"
    target_ids = {
        gap[target_type]
        for employee in analysis["employee_analysis"]
        for gap in employee["confirmed_skill_gaps"]
    }
    mapping_rows = (
        approved_course_mappings(db, company_id, competency_ids=target_ids)
        if framework_version_id is not None
        else approved_course_mappings(db, company_id, skill_ids=target_ids)
    )
    mappings = [
        {
            "target_id": getattr(mapping, target_type),
            "course": {
                "id": course.id,
                "title": course.course_title,
                "provider": course.course_provider,
                "duration_hours": course.course_duration_hours,
            },
        }
        for mapping, course in mapping_rows
    ]
    result = recommendation_orchestrator.invoke({
        "analysis": analysis,
        "mappings": mappings,
        "target_type": target_type,
        "recommendations": [],
    })
    return {
        "analysis_status": analysis["summary"]["analysis_status"],
        "recommendations": result["recommendations"],
    }


@router.post("/course-recommendations/ai-guidance")
def get_recommendation_ai_guidance(
    company_id: int,
    selection: RecommendationPlanCreate,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ensure_employee_access(context, db, selection.employee_id)
    if len(selection.course_ids) > 20:
        raise HTTPException(422, "Select no more than 20 courses for AI guidance.")
    result = get_tna_course_recommendations(
        company_id, selection.framework_version_id, context, db,
    )
    current_ids = {
        course["id"]
        for item in result["recommendations"]
        if item["employee_id"] == selection.employee_id
        for course in item["courses"]
    }
    if not set(selection.course_ids).issubset(current_ids):
        raise HTTPException(409, "A selected course is no longer recommended. Refresh recommendations.")
    try:
        guidance = explain_recommendations(
            result["recommendations"], selection.employee_id, selection.course_ids,
        )
    except (ValueError, OpenAIError) as exc:
        logger.warning("Recommendation AI guidance failed: %s", type(exc).__name__)
        raise HTTPException(
            502, "AI guidance is unavailable or returned an invalid response. Try again later.",
        ) from exc
    return {"guidance": guidance}


@router.post("/ai-analysis")
def run_ai_tna_analysis(
    company_id: int,
    framework_version_id: int | None = None,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db)
):
    """Run rule-based TNA analysis followed by the LangGraph AI workflow."""

    if company_id <= 0:
        raise HTTPException(
            status_code=400,
            detail="Company ID must be a positive integer"
        )

    # Step 1: Run the existing deterministic analysis.
    if framework_version_id is not None:
        framework = db.query(CompetencyFrameworkVersion).filter(
            CompetencyFrameworkVersion.id == framework_version_id,
            CompetencyFrameworkVersion.company_id == company_id,
        ).first()
        if framework is None:
            raise HTTPException(404, "Competency framework version not found.")
        if framework.status != "Published":
            raise HTTPException(
                409,
                "TNA requires a published competency framework version.",
            )
        analysis = analyze_framework_tna(
            db=db,
            company_id=company_id,
            framework_version_id=framework_version_id,
            employee_ids=allowed_employee_ids(context, db),
        )
    else:
        analysis = analyze_company_tna(
            db=db,
            company_id=company_id,
            employee_ids=allowed_employee_ids(context, db),
        )

    # Step 2: Prepare the initial LangGraph state.
    initial_state = {
        "company_id": company_id,
        "tna_analysis": analysis,
        "safe_context": {},
        "ai_insights": {},
        "status": "started",
        "error": None,
    }

    # Step 3: Execute the AI workflow.
    result = training_orchestrator.invoke(initial_state)

    return {
        "company_id": company_id,
        "status": result.get("status"),
        "rule_based_analysis": analysis,
        "safe_context": result.get("safe_context"),
        "ai_insights": result.get("ai_insights"),
        "error": result.get("error"),
    }
