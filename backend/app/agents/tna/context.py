from typing import Any


def prepare_safe_tna_context(tna_analysis: dict[str, Any]) -> dict[str, Any]:
    """
    Prepare aggregated, privacy-safe TNA information for AI analysis.

    Employee names, IDs, codes, and individual assessment records
    are deliberately excluded.
    """

    summary = tna_analysis.get("summary", {})

    safe_positions = []

    for position in tna_analysis.get("position_analysis", []):
        safe_positions.append({
            "job_title": position.get("job_title"),
            "employee_count": position.get("employee_count", 0),
            "requirement_coverage": position.get("requirement_coverage"),
            "approved_requirements": [
                {
                    "skill_name": item.get("skill_name"),
                    "category": item.get("category"),
                    "required_proficiency": item.get(
                        "required_proficiency"
                    ),
                    "importance": item.get("importance"),
                }
                for item in position.get("approved_requirements", [])
            ],
            "pending_requirement_count": position.get(
                "pending_requirement_count", 0
            ),
            "rejected_requirement_count": position.get(
                "rejected_requirement_count", 0
            ),
        })

    safe_departments = []

    for department in tna_analysis.get("department_analysis", []):
        safe_departments.append({
            "employee_count": department.get("employee_count", 0),
            "confirmed_skill_gaps": department.get(
                "confirmed_skill_gaps", 0
            ),
            "assessments_needed": department.get(
                "assessments_needed", 0
            ),
            "common_skill_gaps": department.get(
                "common_skill_gaps", []
            ),
        })

    safe_summary = {
        "active_employees": summary.get("active_employees", 0),
        "positions_analysed": summary.get("positions_analysed", 0),
        "confirmed_skill_gaps": summary.get("confirmed_skill_gaps", 0),
        "assessments_needed": summary.get("assessments_needed", 0),
        "positions_without_approved_requirements": summary.get(
            "positions_without_approved_requirements", 0
        ),
        "employees_without_approved_requirements": summary.get(
            "employees_without_approved_requirements", 0
        ),
        "analysis_status": summary.get("analysis_status", "no_data"),
    }
    if "incomplete_requirements" in summary:
        safe_summary["incomplete_requirements"] = summary["incomplete_requirements"]

    limitations = [
        "Only approved job skill requirements are treated as official requirements.",
        "Pending and rejected requirements are not used to calculate confirmed skill gaps.",
        "Missing assessments must not be interpreted as zero proficiency.",
        "Unconfigured skills cannot be confirmed by the current rule-based analysis.",
        "The AI selects from verified aggregate findings and actions; it does not propose new skills.",
    ]
    if safe_summary["analysis_status"] == "no_data":
        limitations.append(
            "No active employees are available in the current access scope; "
            "training needs cannot be determined."
        )
    elif safe_summary["analysis_status"] == "incomplete":
        limitations.append(
            "This analysis is incomplete; zero confirmed gaps does not mean "
            "there are no training needs."
        )
    if safe_summary.get("incomplete_requirements", 0):
        limitations.append(
            f"{safe_summary['incomplete_requirements']} employee-skill comparison(s) "
            "have incomplete required or assessed level definitions and cannot "
            "confirm a gap."
        )

    return {
        "analysis_date": str(tna_analysis.get("analysis_date")),
        "summary": safe_summary,
        "positions": safe_positions,
        "departments": safe_departments,
        "data_limitations": limitations,
    }
