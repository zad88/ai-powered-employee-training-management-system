from typing import Any, TypedDict


class TrainingPlanningState(TypedDict):
    recommendations: list[dict[str, Any]]
    employee_id: int
    course_ids: list[int]
    draft_courses: list[dict[str, Any]]


class RecommendationChangedError(ValueError):
    pass


def prepare_draft_courses(state: TrainingPlanningState) -> dict[str, Any]:
    reasons: dict[int, list[str]] = {}
    for recommendation in state["recommendations"]:
        if recommendation["employee_id"] != state["employee_id"]:
            continue
        for course in recommendation["courses"]:
            reasons.setdefault(course["id"], []).append(recommendation["skill_name"])

    if any(course_id not in reasons for course_id in state["course_ids"]):
        raise RecommendationChangedError(
            "A selected course is no longer recommended for this employee. "
            "Refresh recommendations and try again."
        )

    return {
        "draft_courses": [
            {
                "course_id": course_id,
                "sequence_order": index,
                "recommendation_reason": (
                    "Approved course mapping for confirmed skill gap(s): "
                    + ", ".join(dict.fromkeys(reasons[course_id]))
                ),
            }
            for index, course_id in enumerate(state["course_ids"], start=1)
        ]
    }
