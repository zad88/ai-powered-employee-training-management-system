from sqlalchemy.orm import Session

from backend.app.db.course import Course
from backend.app.db.course_skill import CourseSkill


def approved_course_mappings(
    db: Session,
    company_id: int,
    *,
    skill_ids: set[int] | None = None,
    competency_ids: set[int] | None = None,
) -> list[tuple[CourseSkill, Course]]:
    if (skill_ids is None) == (competency_ids is None):
        raise ValueError("Provide either skill IDs or competency IDs.")
    ids = skill_ids if skill_ids is not None else competency_ids
    if not ids:
        return []
    target_column = CourseSkill.skill_id if skill_ids is not None else CourseSkill.competency_id
    rows = db.query(CourseSkill, Course).join(
        Course, Course.id == CourseSkill.course_id
    ).filter(
        CourseSkill.company_id == company_id,
        target_column.in_(ids),
        CourseSkill.approval_status == "Approved",
        Course.company_id == company_id,
        Course.is_active.is_(True),
    ).order_by(Course.course_title, Course.id, CourseSkill.id).all()
    return [(mapping, course) for mapping, course in rows]
