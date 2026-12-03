from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.api.dependencies import (
    AuthContext,
    allowed_employee_ids,
    get_auth_context,
    get_db,
)
from backend.app.db.competency_framework import CompetencyFrameworkVersion
from backend.app.services.tna_service import (
    analyze_company_tna,
    analyze_framework_tna,
)
from backend.app.agents.tna.graph import tna_graph


router = APIRouter(
    prefix="/tna",
    tags=["Training Need Analysis"]
)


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
    result = tna_graph.invoke(initial_state)

    return {
        "company_id": company_id,
        "status": result.get("status"),
        "rule_based_analysis": analysis,
        "safe_context": result.get("safe_context"),
        "ai_insights": result.get("ai_insights"),
        "error": result.get("error"),
    }
