from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app.db.competency_framework import (
    AssessorAuthorization,
    CareerTrack,
    CompetencyFrameworkVersion,
    CompetencyLevel,
    CompetencyLevelDefinition,
    CompetencyProfile,
    CompetencyProfileRequirement,
    CompetencyScale,
    CompetencyTopic,
    FrameworkCompetency,
)
from backend.app.db.import_batch import ImportBatch
from backend.app.db.client_import_staging_row import ClientImportStagingRow
from backend.app.db.employee import Employee


SUPPORTED_ROWS = {
    "Competency Candidate",
    "Topic Candidate",
    "Job Requirement",
    "Career Track",
    "Assessor Candidate",
}

TECHNICAL_LEVELS = (
    ("L0", 0, Decimal("0")),
    ("L1", 1, Decimal("1")),
    ("L2", 2, Decimal("4")),
    ("L3", 3, Decimal("8")),
    ("L4", 4, Decimal("12")),
)
SOFT_LEVELS = tuple((f"Level {number}", number - 1, None) for number in range(1, 6))


def _ensure_framework(
    db: Session,
    batch: ImportBatch,
    company_id: int,
    user_id: int,
) -> tuple[CompetencyFrameworkVersion, dict[str, CompetencyScale]]:
    framework = db.query(CompetencyFrameworkVersion).filter(
        CompetencyFrameworkVersion.company_id == company_id,
        CompetencyFrameworkVersion.source_sha256 == batch.source_sha256,
        CompetencyFrameworkVersion.framework_name == "Client Competency Framework",
    ).first()
    if framework is None:
        framework = CompetencyFrameworkVersion(
            company_id=company_id,
            framework_name="Client Competency Framework",
            version_label=f"Workbook-{batch.source_sha256[:12]}",
            status="Draft",
            source_file_name=batch.file_name,
            source_sha256=batch.source_sha256,
            source_metadata={
                "workbook_kind": "skill_matrix",
                "promotion_rule_status": "Unconfirmed",
            },
            core_rule_enabled=False,
            experience_overlap_rule_enabled=False,
            promotion_rule_status="Unconfirmed",
            created_by_user_id=user_id,
        )
        db.add(framework)
        db.flush()

    scales: dict[str, CompetencyScale] = {}
    for kind, scale_name, levels in (
        ("Technical", "Technical L0-L4", TECHNICAL_LEVELS),
        ("Soft", "Soft Skills Level 1-5", SOFT_LEVELS),
    ):
        scale = db.query(CompetencyScale).filter(
            CompetencyScale.framework_version_id == framework.id,
            CompetencyScale.scale_kind == kind,
        ).first()
        if scale is None:
            scale = CompetencyScale(
                framework_version_id=framework.id,
                scale_kind=kind,
                scale_name=scale_name,
            )
            db.add(scale)
            db.flush()
            for code, order_index, points in levels:
                db.add(CompetencyLevel(
                    scale_id=scale.id,
                    level_code=code,
                    order_index=order_index,
                    points=points,
                    description=None,
                    definition_complete=False,
                    source_sheet=(
                        "Skill Matrix Definition"
                        if kind == "Technical"
                        else "Soft Skills competences"
                    ),
                    source_row=2 if kind == "Technical" else 1,
                ))
            db.flush()
        scales[kind] = scale
    return framework, scales


def _levels_by_code(db: Session, scale: CompetencyScale) -> dict[str, CompetencyLevel]:
    return {
        level.level_code: level
        for level in db.query(CompetencyLevel).filter(
            CompetencyLevel.scale_id == scale.id
        ).all()
    }


def _single_competency(
    db: Session,
    framework_id: int,
    competency_name: str,
    kind: str,
) -> FrameworkCompetency:
    matches = db.query(FrameworkCompetency).filter(
        FrameworkCompetency.framework_version_id == framework_id,
        FrameworkCompetency.competency_name == competency_name,
        FrameworkCompetency.competency_kind == kind,
    ).all()
    if len(matches) != 1:
        raise HTTPException(
            422,
            detail=(
                f"Competency '{competency_name}' must match exactly one "
                f"{kind.lower()} competency in this framework."
            ),
        )
    return matches[0]


def _required_string(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(422, f"{key} must be a non-empty string.")
    return value.strip()


def _normalize_name(value: str) -> str:
    return " ".join(value.casefold().split())


def _create_or_reuse_competency(
    db: Session,
    row: ClientImportStagingRow,
    framework: CompetencyFrameworkVersion,
    scales: dict[str, CompetencyScale],
) -> bool:
    payload = row.normalized_payload or {}
    kind = payload.get("competency_kind")
    if kind not in {"Technical", "Soft"}:
        raise HTTPException(422, "competency_kind must be Technical or Soft.")
    name = _required_string(payload, "competency_name")
    category = payload.get("category")
    if kind == "Technical" and category not in {"Core", "Specialized"}:
        raise HTTPException(422, "Technical competency category must be Core or Specialized.")
    if kind == "Soft" and category is not None:
        raise HTTPException(422, "Soft competencies cannot have technical categories.")
    existing = db.query(FrameworkCompetency).filter(
        FrameworkCompetency.framework_version_id == framework.id,
        FrameworkCompetency.competency_name == name,
        FrameworkCompetency.competency_kind == kind,
    ).first()
    if existing is not None:
        return False

    competency = FrameworkCompetency(
        company_id=framework.company_id,
        framework_version_id=framework.id,
        scale_id=scales[kind].id,
        competency_name=name,
        competency_kind=kind,
        category=category,
        owner_source=payload.get("owner_source"),
        definition_status=(
            payload.get("definition_status")
            if payload.get("definition_status") in {"Complete", "Incomplete"}
            else "Needs Review"
        ),
        source_sheet=row.worksheet,
        source_row=row.row_number,
        source_column=(
            "Skill" if kind == "Technical" else "Competency Framework"
        ),
        source_value=row.raw_payload,
    )
    db.add(competency)
    db.flush()

    level_by_code = _levels_by_code(db, scales[kind])
    definitions = payload.get("level_definitions")
    if not isinstance(definitions, dict):
        raise HTTPException(422, "level_definitions must be an object.")
    expected_codes = set(level_by_code)
    if not set(definitions).issubset(expected_codes):
        raise HTTPException(422, "A competency contains an unsupported level code.")
    for code, level in level_by_code.items():
        definition = definitions.get(code)
        if definition is not None and not isinstance(definition, str):
            raise HTTPException(422, f"{code} definition must be text or null.")
        if kind == "Soft" and not definition:
            raise HTTPException(422, f"{code} behavioral definition is required.")
        db.add(CompetencyLevelDefinition(
            competency_id=competency.id,
            level_id=level.id,
            definition=definition,
            definition_complete=bool(definition and definition.strip()),
            source_sheet=row.worksheet,
            source_row=row.row_number,
            source_column=code,
            source_value=row.raw_payload,
        ))
    return True


def promote_skill_matrix_rows(
    db: Session,
    batch: ImportBatch,
    rows: list[ClientImportStagingRow],
    company_id: int,
    user_id: int,
) -> tuple[int, int]:
    applicable = [row for row in rows if row.row_classification in SUPPORTED_ROWS]
    if not applicable:
        raise HTTPException(422, "This worksheet has no supported competency data to promote.")
    if any(row.review_status in {"Pending", "Corrected"} for row in applicable):
        raise HTTPException(409, "Review or reject every mapped row before promotion.")
    accepted = [row for row in applicable if row.review_status == "Accepted"]
    if not accepted:
        raise HTTPException(422, "There are no accepted competency rows to promote.")
    if any(row.validation_issues for row in accepted):
        raise HTTPException(422, "Resolve all validation issues before promotion.")
    if any(row.normalized_payload is None for row in accepted):
        raise HTTPException(422, "Normalize every accepted row before promotion.")

    framework, scales = _ensure_framework(db, batch, company_id, user_id)
    level_maps = {kind: _levels_by_code(db, scale) for kind, scale in scales.items()}
    created = 0
    already_present = 0

    for row in accepted:
        payload = row.normalized_payload or {}
        classification = row.row_classification

        if classification == "Competency Candidate":
            inserted = _create_or_reuse_competency(
                db, row, framework, scales
            )
            if inserted:
                created += 1
            else:
                already_present += 1
            continue

        if classification == "Topic Candidate":
            parent = _single_competency(
                db,
                framework.id,
                _required_string(payload, "competency_name"),
                "Technical",
            )
            existing = db.query(CompetencyTopic).filter(
                CompetencyTopic.competency_id == parent.id,
                CompetencyTopic.source_entry_key == row.source_fingerprint,
            ).first()
            if existing is not None:
                already_present += 1
                continue
            db.add(CompetencyTopic(
                competency_id=parent.id,
                topic_name=_required_string(payload, "topic_name"),
                description=payload.get("description"),
                source_sheet=row.worksheet,
                source_row=row.row_number,
                source_entry_key=row.source_fingerprint,
            ))
            created += 1
            continue

        if classification == "Job Requirement":
            competency = _single_competency(
                db,
                framework.id,
                _required_string(payload, "competency_name"),
                "Soft",
            )
            requirements = payload.get("requirements")
            if not isinstance(requirements, list) or not requirements:
                raise HTTPException(422, "Job requirement rows need explicit profile levels.")
            for requirement in requirements:
                if not isinstance(requirement, dict):
                    raise HTTPException(422, "Every job requirement must be an object.")
                profile_name = _required_string(requirement, "profile_name")
                level_code = _required_string(requirement, "minimum_level_code")
                level = level_maps["Soft"].get(level_code)
                if level is None:
                    raise HTTPException(422, f"Unsupported soft level: {level_code}.")
                profile = db.query(CompetencyProfile).filter(
                    CompetencyProfile.framework_version_id == framework.id,
                    CompetencyProfile.profile_name == profile_name,
                ).first()
                if profile is None:
                    profile = CompetencyProfile(
                        company_id=company_id,
                        framework_version_id=framework.id,
                        profile_name=profile_name,
                    )
                    db.add(profile)
                    db.flush()
                existing = db.query(CompetencyProfileRequirement).filter(
                    CompetencyProfileRequirement.profile_id == profile.id,
                    CompetencyProfileRequirement.competency_id == competency.id,
                ).first()
                if existing is not None:
                    already_present += 1
                    continue
                db.add(CompetencyProfileRequirement(
                    company_id=company_id,
                    profile_id=profile.id,
                    competency_id=competency.id,
                    minimum_level_id=level.id,
                    source_sheet=row.worksheet,
                    source_row=row.row_number,
                    source_value={
                        "raw_source_row": row.raw_payload,
                        "requirement_description": requirement.get("description"),
                    },
                    is_enabled=True,
                ))
                created += 1
            continue

        if classification == "Career Track":
            track_name = _required_string(payload, "track_name")
            existing = db.query(CareerTrack).filter(
                CareerTrack.framework_version_id == framework.id,
                CareerTrack.track_name == track_name,
            ).first()
            if existing is not None:
                already_present += 1
                continue
            db.add(CareerTrack(
                company_id=company_id,
                framework_version_id=framework.id,
                track_name=track_name,
                description=payload.get("description"),
                core_points_threshold=None,
                core_rule_enabled=False,
                experience_overlap_rule_enabled=False,
                rule_status="Unconfirmed",
                source_sheet=row.worksheet,
                source_row=row.row_number,
            ))
            created += 1
            continue

        if classification == "Assessor Candidate":
            competency = _single_competency(
                db,
                framework.id,
                _required_string(payload, "competency_name"),
                "Technical",
            )
            authorizations = payload.get("authorizations")
            if not isinstance(authorizations, list):
                raise HTTPException(422, "Assessor authorizations must be a list.")
            if not authorizations:
                raise HTTPException(422, "No reviewed assessor authorizations are present.")
            for authorization in authorizations:
                if not isinstance(authorization, dict):
                    raise HTTPException(422, "Each assessor authorization must be an object.")
                assessor_name = _required_string(
                    authorization, "assessor_name_source"
                )
                level_code = _required_string(
                    authorization, "maximum_level_code"
                )
                maximum_level = level_maps["Technical"].get(level_code)
                if maximum_level is None:
                    raise HTTPException(422, f"Unsupported technical level: {level_code}.")
                existing = db.query(AssessorAuthorization).filter(
                    AssessorAuthorization.framework_version_id == framework.id,
                    AssessorAuthorization.assessor_name_source == assessor_name,
                    AssessorAuthorization.competency_id == competency.id,
                    AssessorAuthorization.maximum_level_id == maximum_level.id,
                ).first()
                if existing is not None:
                    already_present += 1
                    continue
                db.add(AssessorAuthorization(
                    company_id=company_id,
                    framework_version_id=framework.id,
                    assessor_user_id=None,
                    assessor_name_source=assessor_name,
                    competency_id=competency.id,
                    maximum_level_id=maximum_level.id,
                    authorization_status="Pending Review",
                    is_active=False,
                    source_sheet=row.worksheet,
                    source_row=row.row_number,
                ))
                created += 1

    db.flush()
    return created, already_present


def reconcile_employee_candidate_rows(
    rows: list[ClientImportStagingRow],
    company_id: int,
    db: Session,
) -> tuple[int, int]:
    candidates = [
        row for row in rows
        if row.row_classification == "Employee Candidate"
    ]
    if not candidates:
        raise HTTPException(422, "This worksheet has no employee candidates to reconcile.")
    if any(row.review_status in {"Pending", "Corrected"} for row in candidates):
        raise HTTPException(409, "Review or reject every employee candidate before reconciliation.")
    accepted = [row for row in candidates if row.review_status == "Accepted"]
    if not accepted:
        raise HTTPException(422, "There are no accepted employee candidates to reconcile.")

    reconciled = 0
    for row in accepted:
        if row.validation_issues:
            raise HTTPException(
                422,
                detail={
                    "row_number": row.row_number,
                    "message": "Resolve identity review issues before reconciliation.",
                    "issues": row.validation_issues,
                },
            )
        payload = row.normalized_payload or {}
        employee_id = payload.get("employee_id_source")
        full_name = payload.get("employee_name_source")
        if not isinstance(employee_id, str) or not employee_id.strip():
            raise HTTPException(422, f"Row {row.row_number}: HR Code must be a string.")
        if not isinstance(full_name, str) or not full_name.strip():
            raise HTTPException(422, f"Row {row.row_number}: employee name is required.")
        employee = db.query(Employee).filter(
            Employee.company_id == company_id,
            Employee.employee_id == employee_id.strip(),
        ).first()
        if employee is None:
            raise HTTPException(
                422,
                detail={
                    "row_number": row.row_number,
                    "message": (
                        "No existing employee has this exact company HR Code. "
                        "Create or reconcile the employee through the approved "
                        "employee workflow; this workbook does not contain enough "
                        "identity fields to create one safely."
                    ),
                },
            )
        if _normalize_name(employee.full_name) != _normalize_name(full_name):
            raise HTTPException(
                409,
                detail={
                    "row_number": row.row_number,
                    "message": (
                        "The HR Code matches an existing employee but the name "
                        "does not. Resolve the identity discrepancy before import."
                    ),
                },
            )
        reconciled += 1
    return 0, reconciled
