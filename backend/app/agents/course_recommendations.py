from typing import Any, TypedDict


class CourseRecommendationState(TypedDict):
    analysis: dict[str, Any]
    mappings: list[dict[str, Any]]
    target_type: str
    recommendations: list[dict[str, Any]]


def recommend_courses(state: CourseRecommendationState) -> dict[str, Any]:
    courses_by_target: dict[int, dict[int, dict[str, Any]]] = {}
    for mapping in state["mappings"]:
        course = mapping["course"]
        courses_by_target.setdefault(mapping["target_id"], {})[course["id"]] = course

    recommendations = []
    for employee in state["analysis"]["employee_analysis"]:
        for gap in employee["confirmed_skill_gaps"]:
            target_id = gap[state["target_type"]]
            recommendations.append({
                "employee_id": employee["employee_id"],
                "employee_code": employee["employee_code"],
                "employee_name": employee["employee_name"],
                "skill_name": gap.get("competency_name") or gap["skill_name"],
                "courses": list(courses_by_target.get(target_id, {}).values()),
            })
    return {"recommendations": recommendations}
