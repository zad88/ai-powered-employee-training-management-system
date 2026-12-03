from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from backend.app.db.competency_framework import (
    CareerTrack,
    CareerTrackRequirement,
    CompetencyFrameworkVersion,
    CompetencyLevel,
    CompetencyLevelDefinition,
    CompetencyScale,
    EmployeeCareerTrack,
    FrameworkCompetency,
)
from backend.app.db.employee import Employee
from backend.app.db.job_skill import JobSkill
from backend.app.db.skill import Skill
from backend.app.db.skill_assessment import SkillAssessment


IMPORTANCE_WEIGHTS = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
}

FRAMEWORK_IMPORTANCE_WEIGHTS = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
}


def _normalize_job_title(title: str | None) -> str:
    return " ".join((title or "").split()).casefold()


def analyze_company_tna(
    db: Session,
    company_id: int,
    employee_ids: set[int] | None = None,
) -> dict:
    """
    Analyse approved job requirements and valid employee assessments.

    This function is read-only. It does not create or update database records.
    """

    today = date.today()

    employee_query = db.query(Employee).filter(
        Employee.company_id == company_id,
        Employee.is_active.is_(True),
    )
    if employee_ids is not None:
        employee_query = employee_query.filter(Employee.id.in_(employee_ids))
    employees = employee_query.all()

    requirements = (
        db.query(JobSkill, Skill)
        .join(Skill, Skill.skill_id == JobSkill.skill_id)
        .filter(JobSkill.company_id == company_id)
        .all()
    )

    assessment_query = (
        db.query(SkillAssessment, Employee)
        .join(Employee, Employee.id == SkillAssessment.employee_id)
        .filter(
            SkillAssessment.company_id == company_id,
            Employee.company_id == company_id,
            Employee.is_active.is_(True),
            SkillAssessment.evidence_status == "Approved",
            SkillAssessment.assessment_date <= today,
            (
                SkillAssessment.expiry_date.is_(None)
                | (SkillAssessment.expiry_date >= today)
            ),
        )
    )
    if employee_ids is not None:
        assessment_query = assessment_query.filter(
            Employee.id.in_(employee_ids)
        )
    assessments = (
        assessment_query
        .order_by(
            SkillAssessment.assessment_date.desc(),
            SkillAssessment.assessment_id.desc(),
        )
        .all()
    )

    # Keep the most recent valid, approved assessment per employee and skill.
    current_assessments = {}

    for assessment, employee in assessments:
        key = (employee.id, assessment.skill_id)

        if key not in current_assessments:
            current_assessments[key] = assessment

    employee_requirements = defaultdict(list)
    position_requirements = defaultdict(list)
    position_status_counts = defaultdict(
        lambda: {"approved": 0, "pending": 0, "rejected": 0}
    )

    for requirement, skill in requirements:
        position = _normalize_job_title(requirement.job_title)
        if not position:
            continue
        requirement_data = {
            "requirement_id": requirement.id,
            "skill_id": skill.skill_id,
            "skill_name": skill.skill_name,
            "category": skill.category,
            "required_proficiency": requirement.required_proficiency,
            "importance": requirement.importance,
            "approval_status": requirement.approval_status,
        }

        position_requirements[position].append(requirement_data)

        status = requirement.approval_status.lower()
        if status in position_status_counts[position]:
            position_status_counts[position][status] += 1

        if requirement.approval_status == "Approved":
            employee_requirements[position].append(requirement_data)

    # Position-level analysis includes positions with employees and
    # positions that have configured requirements but no active employees.
    position_names = {}
    for employee in employees:
        position = _normalize_job_title(employee.job_title)
        position_names.setdefault(position, (employee.job_title or "").strip())
    if employee_ids is None:
        for requirement, _ in requirements:
            position = _normalize_job_title(requirement.job_title)
            if position:
                position_names.setdefault(position, requirement.job_title.strip())

    position_analysis = []

    for position in sorted(position_names, key=lambda key: position_names[key].lower()):
        position_employees = [
            employee for employee in employees
            if _normalize_job_title(employee.job_title) == position
        ]

        approved_items = [
            item for item in position_requirements[position]
            if item["approval_status"] == "Approved"
        ]

        pending_items = [
            item for item in position_requirements[position]
            if item["approval_status"] == "Pending"
        ]

        rejected_items = [
            item for item in position_requirements[position]
            if item["approval_status"] == "Rejected"
        ]

        position_analysis.append({
            "job_title": position_names[position],
            "employee_count": len(position_employees),
            "approved_requirements": approved_items,
            "pending_requirements": pending_items,
            "rejected_requirements": rejected_items,
            "approved_requirement_count": len(approved_items),
            "pending_requirement_count": len(pending_items),
            "rejected_requirement_count": len(rejected_items),
            "requirement_coverage": (
                "configured" if approved_items else "missing"
            ),
            "note": (
                "Configured requirements only. Unconfigured skills "
                "cannot be identified by this rule-based analysis."
            ),
        })

    employee_analysis = []
    department_stats = defaultdict(
        lambda: {
            "employee_count": 0,
            "confirmed_skill_gaps": 0,
            "assessments_needed": 0,
            "gap_skills": defaultdict(int),
        }
    )

    for employee in employees:
        department = employee.department or "Unspecified"
        department_stats[department]["employee_count"] += 1

        job_requirements = employee_requirements[
            _normalize_job_title(employee.job_title)
        ]

        employee_gaps = []
        employee_skill_results = []

        for requirement in job_requirements:
            skill_id = requirement["skill_id"]
            assessment = current_assessments.get(
                (employee.id, skill_id)
            )

            if assessment is None:
                result = {
                    **requirement,
                    "current_proficiency": None,
                    "gap": None,
                    "status": "Assessment Needed",
                    "priority_score": None,
                }
                department_stats[department]["assessments_needed"] += 1

            else:
                current_level = assessment.proficiency_level
                gap = max(
                    requirement["required_proficiency"] - current_level,
                    0,
                )

                if gap > 0:
                    status = "Skill Gap"
                    weight = IMPORTANCE_WEIGHTS.get(
                        requirement["importance"].lower(), 1
                    )
                    priority_score = gap * weight

                    employee_gaps.append({
                        "skill_id": skill_id,
                        "skill_name": requirement["skill_name"],
                        "gap": gap,
                        "importance": requirement["importance"],
                        "priority_score": priority_score,
                    })

                    department_stats[department]["confirmed_skill_gaps"] += 1
                    department_stats[department]["gap_skills"][
                        requirement["skill_name"]
                    ] += 1
                else:
                    status = "Meets Requirement"
                    priority_score = 0

                result = {
                    **requirement,
                    "current_proficiency": current_level,
                    "gap": gap,
                    "assessment_date": assessment.assessment_date,
                    "status": status,
                    "priority_score": priority_score,
                }

            employee_skill_results.append(result)

        employee_gaps.sort(
            key=lambda item: item["priority_score"],
            reverse=True,
        )

        employee_analysis.append({
            "employee_id": employee.id,
            "employee_code": employee.employee_id,
            "employee_name": employee.full_name,
            "job_title": employee.job_title,
            "department": department,
            "requirement_coverage": (
                "configured" if job_requirements else "missing"
            ),
            "skills": employee_skill_results,
            "confirmed_skill_gaps": employee_gaps,
            "confirmed_gap_count": len(employee_gaps),
            "assessment_needed_count": sum(
                1 for item in employee_skill_results
                if item["status"] == "Assessment Needed"
            ),
        })

    department_analysis = []

    for department, stats in sorted(department_stats.items()):
        common_gaps = sorted(
            [
                {"skill_name": skill_name, "employee_count": count}
                for skill_name, count in stats["gap_skills"].items()
            ],
            key=lambda item: item["employee_count"],
            reverse=True,
        )

        department_analysis.append({
            "department": department,
            "employee_count": stats["employee_count"],
            "confirmed_skill_gaps": stats["confirmed_skill_gaps"],
            "assessments_needed": stats["assessments_needed"],
            "common_skill_gaps": common_gaps,
        })

    total_confirmed_gaps = sum(
        item["confirmed_gap_count"] for item in employee_analysis
    )
    total_assessments_needed = sum(
        item["assessment_needed_count"] for item in employee_analysis
    )
    positions_without_requirements = sum(
        1 for item in position_analysis
        if item["requirement_coverage"] == "missing"
    )
    employees_without_requirements = sum(
        1 for item in employee_analysis
        if item["requirement_coverage"] == "missing"
    )
    if not employees:
        analysis_status = "no_data"
    elif positions_without_requirements or total_assessments_needed:
        analysis_status = "incomplete"
    else:
        analysis_status = "complete"

    return {
        "company_id": company_id,
        "analysis_date": today,
        "summary": {
            "active_employees": len(employees),
            "positions_analysed": len(position_analysis),
            "confirmed_skill_gaps": total_confirmed_gaps,
            "assessments_needed": total_assessments_needed,
            "positions_without_approved_requirements": positions_without_requirements,
            "employees_without_approved_requirements": employees_without_requirements,
            "analysis_status": analysis_status,
        },
        "position_analysis": position_analysis,
        "employee_analysis": employee_analysis,
        "department_analysis": department_analysis,
    }


def analyze_framework_tna(
    db: Session,
    company_id: int,
    framework_version_id: int,
    employee_ids: set[int] | None = None,
) -> dict:
    """Compare approved framework requirements with confirmed assessments."""

    today = date.today()
    framework = db.query(CompetencyFrameworkVersion).filter(
        CompetencyFrameworkVersion.id == framework_version_id,
        CompetencyFrameworkVersion.company_id == company_id,
    ).first()
    if framework is None:
        raise ValueError("Published competency framework version not found.")
    if framework.status != "Published":
        raise ValueError("TNA requires a published competency framework version.")

    definitions = {
        (definition.competency_id, definition.level_id): definition.definition_complete
        for definition in db.query(CompetencyLevelDefinition).join(
            FrameworkCompetency,
            FrameworkCompetency.id == CompetencyLevelDefinition.competency_id,
        ).filter(
            FrameworkCompetency.company_id == company_id,
            FrameworkCompetency.framework_version_id == framework_version_id,
        ).all()
    }

    def definition_complete(competency_id: int, level: CompetencyLevel) -> bool:
        return definitions.get(
            (competency_id, level.id),
            level.definition_complete,
        )

    employee_query = db.query(Employee).filter(
        Employee.company_id == company_id,
        Employee.is_active.is_(True),
    )
    if employee_ids is not None:
        employee_query = employee_query.filter(Employee.id.in_(employee_ids))
    employees = employee_query.all()

    requirements_by_position = defaultdict(list)
    position_requirement_status = defaultdict(
        lambda: {"approved": 0, "pending": 0, "rejected": 0}
    )
    all_job_requirements = db.query(JobSkill).join(
        FrameworkCompetency,
        FrameworkCompetency.id == JobSkill.competency_id,
    ).filter(
        JobSkill.company_id == company_id,
        FrameworkCompetency.company_id == company_id,
        FrameworkCompetency.framework_version_id == framework_version_id,
    ).all()
    for requirement in all_job_requirements:
        position = _normalize_job_title(requirement.job_title)
        status = requirement.approval_status.casefold()
        if position and status in position_requirement_status[position]:
            position_requirement_status[position][status] += 1

    job_requirements = db.query(
        JobSkill,
        FrameworkCompetency,
        CompetencyLevel,
    ).join(
        FrameworkCompetency,
        FrameworkCompetency.id == JobSkill.competency_id,
    ).join(
        CompetencyLevel,
        CompetencyLevel.id == JobSkill.required_level_id,
    ).join(
        CompetencyScale,
        CompetencyScale.id == FrameworkCompetency.scale_id,
    ).filter(
        JobSkill.company_id == company_id,
        FrameworkCompetency.company_id == company_id,
        FrameworkCompetency.framework_version_id == framework_version_id,
        CompetencyScale.framework_version_id == framework_version_id,
        JobSkill.approval_status == "Approved",
        JobSkill.skill_id.is_(None),
        JobSkill.required_proficiency.is_(None),
        CompetencyLevel.scale_id == FrameworkCompetency.scale_id,
    ).all()

    for requirement, competency, level in job_requirements:
        position = _normalize_job_title(requirement.job_title)
        if not position:
            continue
        requirements_by_position[position].append({
            "competency_id": competency.id,
            "competency_name": competency.competency_name,
            "competency_kind": competency.competency_kind,
            "category": competency.category,
            "required_level_id": level.id,
            "required_level_code": level.level_code,
            "required_level_order": level.order_index,
            "required_points": level.points,
            "required_definition_complete": definition_complete(competency.id, level),
            "importance": requirement.importance,
            "requirement_source": "Job Title",
        })

    employee_requirements = defaultdict(dict)
    for employee in employees:
        for requirement in requirements_by_position.get(
            _normalize_job_title(employee.job_title),
            [],
        ):
            employee_requirements[employee.id][
                requirement["competency_id"]
            ] = dict(requirement)

    track_query = db.query(
        EmployeeCareerTrack,
        CareerTrackRequirement,
        FrameworkCompetency,
        CompetencyLevel,
        CareerTrack,
    ).join(
        CareerTrack,
        CareerTrack.id == EmployeeCareerTrack.track_id,
    ).join(
        CareerTrackRequirement,
        CareerTrackRequirement.track_id == CareerTrack.id,
    ).join(
        FrameworkCompetency,
        FrameworkCompetency.id == CareerTrackRequirement.competency_id,
    ).join(
        CompetencyLevel,
        CompetencyLevel.id == CareerTrackRequirement.minimum_level_id,
    ).filter(
        EmployeeCareerTrack.company_id == company_id,
        EmployeeCareerTrack.employee_id.in_([employee.id for employee in employees]),
        EmployeeCareerTrack.status == "Active",
        CareerTrack.company_id == company_id,
        CareerTrack.framework_version_id == framework_version_id,
        CareerTrackRequirement.company_id == company_id,
        CareerTrackRequirement.is_enabled.is_(True),
        FrameworkCompetency.company_id == company_id,
        FrameworkCompetency.framework_version_id == framework_version_id,
        CompetencyLevel.scale_id == FrameworkCompetency.scale_id,
    ).all() if employees else []

    for assignment, requirement, competency, level, track in track_query:
        if assignment.effective_from and assignment.effective_from > today:
            continue
        if assignment.effective_to and assignment.effective_to < today:
            continue
        track_requirement = {
            "competency_id": competency.id,
            "competency_name": competency.competency_name,
            "competency_kind": competency.competency_kind,
            "category": competency.category,
            "required_level_id": level.id,
            "required_level_code": level.level_code,
            "required_level_order": level.order_index,
            "required_points": level.points,
            "required_definition_complete": definition_complete(competency.id, level),
            "importance": None,
            "requirement_source": f"Career Track: {track.track_name}",
        }
        existing = employee_requirements[assignment.employee_id].get(
            competency.id
        )
        if (
            existing is None
            or track_requirement["required_level_order"]
            > existing["required_level_order"]
        ):
            employee_requirements[assignment.employee_id][
                competency.id
            ] = track_requirement
        elif track_requirement["requirement_source"] not in existing.get(
            "additional_sources", []
        ):
            existing.setdefault("additional_sources", []).append(
                track_requirement["requirement_source"]
            )

    assessment_query = db.query(SkillAssessment, CompetencyLevel).join(
        Employee,
        Employee.id == SkillAssessment.employee_id,
    ).join(
        FrameworkCompetency,
        FrameworkCompetency.id == SkillAssessment.competency_id,
    ).join(
        CompetencyLevel,
        CompetencyLevel.id == SkillAssessment.confirmed_level_id,
    ).filter(
        SkillAssessment.company_id == company_id,
        Employee.company_id == company_id,
        Employee.is_active.is_(True),
        FrameworkCompetency.company_id == company_id,
        FrameworkCompetency.framework_version_id == framework_version_id,
        CompetencyLevel.scale_id == FrameworkCompetency.scale_id,
        SkillAssessment.evidence_status == "Approved",
        SkillAssessment.confirmed_level_id.is_not(None),
        SkillAssessment.assessment_date <= today,
        (
            SkillAssessment.expiry_date.is_(None)
            | (SkillAssessment.expiry_date >= today)
        ),
    )
    if employee_ids is not None:
        assessment_query = assessment_query.filter(
            Employee.id.in_(employee_ids)
        )
    approved_assessments = assessment_query.order_by(
        SkillAssessment.assessment_date.desc(),
        SkillAssessment.assessment_id.desc(),
    ).all()
    current_assessments = {}
    for assessment, level in approved_assessments:
        current_assessments.setdefault(
            (assessment.employee_id, assessment.competency_id),
            (assessment, level),
        )

    latest_query = db.query(SkillAssessment).join(
        Employee,
        Employee.id == SkillAssessment.employee_id,
    ).join(
        FrameworkCompetency,
        FrameworkCompetency.id == SkillAssessment.competency_id,
    ).filter(
        SkillAssessment.company_id == company_id,
        Employee.company_id == company_id,
        Employee.is_active.is_(True),
        FrameworkCompetency.company_id == company_id,
        FrameworkCompetency.framework_version_id == framework_version_id,
    )
    if employee_ids is not None:
        latest_query = latest_query.filter(Employee.id.in_(employee_ids))
    latest_assessment_status = {}
    for assessment in latest_query.order_by(
        SkillAssessment.assessment_date.desc(),
        SkillAssessment.assessment_id.desc(),
    ).all():
        latest_assessment_status.setdefault(
            (assessment.employee_id, assessment.competency_id),
            assessment.evidence_status,
        )

    employee_analysis = []
    department_stats = defaultdict(
        lambda: {
            "employee_count": 0,
            "confirmed_skill_gaps": 0,
            "assessments_needed": 0,
            "incomplete_requirements": 0,
            "gap_skills": defaultdict(int),
        }
    )
    total_incomplete_requirements = 0
    employees_without_requirements = 0

    for employee in employees:
        department = employee.department or "Unspecified"
        department_stats[department]["employee_count"] += 1
        results = []
        gaps = []
        requirements = employee_requirements.get(employee.id, {})
        if not requirements:
            employees_without_requirements += 1

        for competency_id, requirement in sorted(
            requirements.items(),
            key=lambda item: item[1]["competency_name"].casefold(),
        ):
            current = current_assessments.get((employee.id, competency_id))
            base_result = {
                **requirement,
                "current_level_id": None,
                "current_level_code": None,
                "current_points": None,
                "gap_levels": None,
                "gap_points": None,
                "priority_score": None,
                "latest_assessment_status": latest_assessment_status.get(
                    (employee.id, competency_id)
                ),
            }
            if not requirement["required_definition_complete"]:
                status = "Requirement Definition Incomplete"
                total_incomplete_requirements += 1
                department_stats[department]["incomplete_requirements"] += 1
            elif current is None:
                status = "Assessment Needed"
                department_stats[department]["assessments_needed"] += 1
            else:
                assessment, current_level = current
                if not definition_complete(competency_id, current_level):
                    status = "Assessment Definition Incomplete"
                    total_incomplete_requirements += 1
                    department_stats[department]["incomplete_requirements"] += 1
                else:
                    gap_levels = max(
                        requirement["required_level_order"]
                        - current_level.order_index,
                        0,
                    )
                    required_points = requirement["required_points"]
                    gap_points = (
                        max(required_points - current_level.points, 0)
                        if required_points is not None
                        and current_level.points is not None
                        else None
                    )
                    base_result.update({
                        "current_level_id": current_level.id,
                        "current_level_code": current_level.level_code,
                        "current_points": current_level.points,
                        "gap_levels": gap_levels,
                        "gap_points": gap_points,
                        "assessment_date": assessment.assessment_date,
                    })
                    if gap_levels:
                        status = "Skill Gap"
                        weight = FRAMEWORK_IMPORTANCE_WEIGHTS.get(
                            (requirement["importance"] or "").casefold(),
                            1,
                        )
                        priority_score = gap_levels * weight
                        gaps.append({
                            "competency_id": competency_id,
                            "competency_name": requirement["competency_name"],
                            "gap_levels": gap_levels,
                            "gap_points": gap_points,
                            "priority_score": priority_score,
                            "category": requirement["category"],
                        })
                        department_stats[department]["confirmed_skill_gaps"] += 1
                        department_stats[department]["gap_skills"][
                            requirement["competency_name"]
                        ] += 1
                    else:
                        status = "Meets Requirement"
                    base_result["priority_score"] = (
                        priority_score if gap_levels else 0
                    )
            base_result["status"] = status
            results.append(base_result)

        gaps.sort(key=lambda item: item["priority_score"], reverse=True)
        employee_analysis.append({
            "employee_id": employee.id,
            "employee_code": employee.employee_id,
            "employee_name": employee.full_name,
            "job_title": employee.job_title,
            "department": department,
            "requirement_coverage": (
                "configured" if requirements else "missing"
            ),
            "skills": results,
            "confirmed_skill_gaps": gaps,
            "confirmed_gap_count": len(gaps),
            "assessment_needed_count": sum(
                result["status"] == "Assessment Needed" for result in results
            ),
            "incomplete_requirement_count": sum(
                result["status"] in {
                    "Requirement Definition Incomplete",
                    "Assessment Definition Incomplete",
                }
                for result in results
            ),
        })

    department_analysis = []
    for department, stats in sorted(department_stats.items()):
        common_gaps = sorted(
            [
                {"skill_name": name, "employee_count": count}
                for name, count in stats["gap_skills"].items()
            ],
            key=lambda item: item["employee_count"],
            reverse=True,
        )
        department_analysis.append({
            "department": department,
            "employee_count": stats["employee_count"],
            "confirmed_skill_gaps": stats["confirmed_skill_gaps"],
            "assessments_needed": stats["assessments_needed"],
            "incomplete_requirements": stats["incomplete_requirements"],
            "common_skill_gaps": common_gaps,
        })

    assessment_count = sum(
        item["assessment_needed_count"] for item in employee_analysis
    )
    gap_count = sum(item["confirmed_gap_count"] for item in employee_analysis)
    position_names = {
        _normalize_job_title(employee.job_title): (employee.job_title or "").strip()
        for employee in employees
        if _normalize_job_title(employee.job_title)
    }
    for requirement in all_job_requirements:
        position = _normalize_job_title(requirement.job_title)
        if position:
            position_names.setdefault(position, requirement.job_title.strip())
    position_analysis = []
    for position in sorted(position_names):
        counts = position_requirement_status[position]
        approved_count = counts["approved"]
        position_analysis.append({
            "job_title": position_names[position],
            "employee_count": sum(
                _normalize_job_title(employee.job_title) == position
                for employee in employees
            ),
            "approved_requirements": [
                {
                    "skill_name": requirement["competency_name"],
                    "category": requirement["category"],
                    "required_proficiency": requirement["required_level_code"],
                    "importance": requirement["importance"],
                }
                for requirement in requirements_by_position[position]
            ],
            "pending_requirements": counts["pending"],
            "rejected_requirements": counts["rejected"],
            "pending_requirement_count": counts["pending"],
            "rejected_requirement_count": counts["rejected"],
            "approved_requirement_count": approved_count,
            "pending_requirement_count": counts["pending"],
            "rejected_requirement_count": counts["rejected"],
            "requirement_coverage": "configured" if approved_count else "missing",
        })
    positions_without_approved_requirements = sum(
        item["approved_requirement_count"] == 0
        for item in position_analysis
    )
    if not employees:
        analysis_status = "no_data"
    elif (
        assessment_count
        or total_incomplete_requirements
        or employees_without_requirements
        or positions_without_approved_requirements
    ):
        analysis_status = "incomplete"
    else:
        analysis_status = "complete"
    return {
        "company_id": company_id,
        "framework_version_id": framework_version_id,
        "analysis_date": today,
        "summary": {
            "active_employees": len(employees),
            "employees_with_requirements": sum(
                bool(employee_requirements.get(employee.id))
                for employee in employees
            ),
            "employees_without_requirements": employees_without_requirements,
            "employees_without_approved_requirements": employees_without_requirements,
            "positions_analysed": len(position_analysis),
            "positions_without_approved_requirements": (
                positions_without_approved_requirements
            ),
            "confirmed_skill_gaps": gap_count,
            "assessments_needed": assessment_count,
            "incomplete_requirements": total_incomplete_requirements,
            "analysis_status": analysis_status,
        },
        "position_analysis": position_analysis,
        "employee_analysis": employee_analysis,
        "department_analysis": department_analysis,
        "calculation_notes": [
            "Only approved framework requirements and approved assessments with confirmed levels are compared.",
            "Level order determines gaps; configured points are reported separately and are not assumed to be ordinal.",
            "Incomplete level definitions are not scored.",
            "Core promotion and experience-overlap rules remain disabled and are not applied.",
        ],
    }

