from __future__ import annotations

import math
import re
from io import BytesIO
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from backend.app.services.file_reader import (
    MAX_IMPORT_ROWS,
    WorksheetSelectionRequired,
    _check_xlsx_archive,
)


COURSE_CATALOGUE_SHEETS = {
    ("managers_only", "Catalog"),
    ("all_staff", "Catalog"),
}


CLIENT_HEADER_ROWS = {
    ("managers_only", "Reporting"): 2,
    ("skill_matrix", "Skill Matrix Definition"): 2,
    ("skill_matrix", "Titles vs Levels"): 2,
}


def parse_client_workbook(
    content: bytes,
    filename: str,
    workbook_kind: str,
    worksheet_name: str | None,
) -> dict[str, Any]:
    """Parse client XLSX sheets with source row numbers and formula provenance."""
    if Path(filename).suffix.lower() != ".xlsx":
        raise ValueError("Client workbook-specific mappings require an XLSX file.")
    _check_xlsx_archive(content)
    try:
        workbook = load_workbook(
            BytesIO(content),
            read_only=True,
            data_only=False,
        )
    except Exception as exc:
        raise ValueError("The Excel workbook is malformed or unreadable.") from exc

    try:
        sheet_names = list(workbook.sheetnames)
        if not sheet_names:
            raise ValueError("The Excel workbook does not contain worksheets.")
        if worksheet_name is None:
            if len(sheet_names) > 1:
                raise WorksheetSelectionRequired(sheet_names)
            worksheet_name = sheet_names[0]
        if worksheet_name not in sheet_names:
            raise ValueError("The selected worksheet does not exist in this workbook.")

        worksheet = workbook[worksheet_name]
        header_row = CLIENT_HEADER_ROWS.get(
            (workbook_kind, worksheet_name),
            1,
        )
        if header_row > worksheet.max_row:
            raise ValueError("The selected worksheet does not contain its header row.")
        if worksheet.max_row - header_row > MAX_IMPORT_ROWS:
            raise ValueError(
                f"The file exceeds the {MAX_IMPORT_ROWS:,}-row import limit."
            )
        if worksheet.max_column > 256:
            raise ValueError("The worksheet exceeds the 256-column import limit.")

        last_column = 0
        for cells in worksheet.iter_rows(
            min_row=header_row,
            max_row=worksheet.max_row,
            max_col=worksheet.max_column,
            values_only=False,
        ):
            for column_index, cell in enumerate(cells, start=1):
                value = cell.value
                if value is not None and (
                    not isinstance(value, str) or value.strip()
                ):
                    last_column = max(last_column, column_index)
        if last_column == 0:
            raise ValueError("The selected worksheet is empty.")

        header_cells = next(
            worksheet.iter_rows(
                min_row=header_row,
                max_row=header_row,
                max_col=last_column,
                values_only=False,
            )
        )
        columns = []
        seen_columns: set[str] = set()
        for column_index, cell in enumerate(header_cells, start=1):
            value = cell.value
            formula = getattr(value, "text", None)
            label = (
                str(value).strip()
                if value is not None
                and not (isinstance(formula, str) and formula.lstrip().startswith("="))
                and str(value).strip()
                else f"Column {get_column_letter(column_index)}"
            )
            if label in seen_columns:
                label = f"{label} (Column {get_column_letter(column_index)})"
            seen_columns.add(label)
            columns.append(label)

        column_map = [
            {
                "source_column": get_column_letter(column_index),
                "header": label,
            }
            for column_index, label in enumerate(columns, start=1)
        ]
        preamble_rows = []
        for row_number, cells in enumerate(
            worksheet.iter_rows(
                min_row=1,
                max_row=header_row - 1,
                max_col=last_column,
                values_only=False,
            ),
            start=1,
        ):
            payload = {}
            for column_index, cell in enumerate(cells, start=1):
                value = cell.value
                formula = getattr(value, "text", None)
                if isinstance(formula, str) and formula.lstrip().startswith("="):
                    value = {"formula": formula}
                if value is not None:
                    payload[get_column_letter(column_index)] = value
            if payload:
                preamble_rows.append({
                    "row_number": row_number,
                    "values": payload,
                })

        rows: list[dict[str, Any]] = []
        row_numbers: list[int] = []
        for row_number, cells in enumerate(
            worksheet.iter_rows(
                min_row=header_row + 1,
                max_row=worksheet.max_row,
                max_col=last_column,
                values_only=False,
            ),
            start=header_row + 1,
        ):
            payload: dict[str, Any] = {}
            for column, cell in zip(columns, cells):
                value = cell.value
                formula = getattr(value, "text", None)
                if isinstance(formula, str) and formula.lstrip().startswith("="):
                    value = {"formula": formula}
                payload[column] = value
            if any(
                value is not None
                and (not isinstance(value, str) or value.strip())
                for value in payload.values()
            ):
                rows.append(payload)
                row_numbers.append(row_number)
                if len(rows) > MAX_IMPORT_ROWS:
                    raise ValueError(
                        f"The file exceeds the {MAX_IMPORT_ROWS:,}-row import limit."
                    )
        return {
            "columns": columns,
            "rows": rows,
            "row_numbers": row_numbers,
            "total_rows": len(rows),
            "available_sheets": sheet_names,
            "worksheet": worksheet_name,
            "header_row": header_row,
            "column_map": column_map,
            "preamble_rows": preamble_rows,
        }
    finally:
        workbook.close()


def _present(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def _formula_fields(row: dict[str, Any]) -> list[str]:
    return [
        key
        for key, value in row.items()
        if (
            isinstance(value, str)
            and value.lstrip().startswith("=")
        ) or (
            isinstance(value, dict)
            and isinstance(value.get("formula"), str)
            and value["formula"].lstrip().startswith("=")
        )
    ]


def _level_code(
    value: Any,
    maximum: int,
    field: str,
    issues: list[dict],
    minimum: int = 1,
) -> str | None:
    if not _present(value):
        issues.append({
            "code": f"missing_{field}",
            "message": f"{field.replace('_', ' ').capitalize()} is required.",
        })
        return None
    match = re.fullmatch(r"(?:L|Level\s*)?([0-9]+)", str(value).strip(), re.I)
    if match is None or not minimum <= int(match.group(1)) <= maximum:
        issues.append({
            "code": f"invalid_{field}",
            "message": f"{field.replace('_', ' ').capitalize()} is outside the supported range.",
        })
        return None
    number = int(match.group(1))
    return f"L{number}" if maximum == 4 else f"Level {number}"


def _number(value: Any, field: str, issues: list[dict]) -> float | None:
    if not _present(value):
        return None
    try:
        if isinstance(value, bool):
            raise ValueError
        result = float(value)
    except (TypeError, ValueError):
        issues.append({
            "code": f"invalid_{field}",
            "message": f"{field.replace('_', ' ').capitalize()} must be numeric.",
        })
        return None
    return result


def _yes_no(value: Any, field: str, issues: list[dict]) -> bool | None:
    if not _present(value):
        return False if field == "provides_certificate" else None
    normalized = str(value).strip().casefold()
    if normalized in {"yes", "true", "1"}:
        return True
    if normalized in {"no", "false", "0"}:
        return False
    issues.append({
        "code": f"invalid_{field}",
        "message": f"{field.replace('_', ' ').capitalize()} must be Yes or No.",
    })
    return None


def classify_and_map_client_row(
    workbook_kind: str,
    worksheet: str,
    row_number: int,
    raw_payload: dict[str, Any],
    source_key: str,
) -> tuple[str, dict[str, Any] | None, list[dict[str, str]]]:
    """Map only unambiguous client workbook rows; retain all others for review."""
    if not any(_present(value) for value in raw_payload.values()):
        return "Blank Row - Excluded", None, []

    if (workbook_kind, worksheet) in COURSE_CATALOGUE_SHEETS:
        formula_fields = _formula_fields(raw_payload)
        if formula_fields:
            return (
                "Secondary Course Candidate",
                None,
                [{
                    "code": "formula_value_not_importable",
                    "message": (
                        "Formula cells cannot be imported as course values. "
                        "Replace them with reviewed literal values first."
                    ),
                }],
            )
        if workbook_kind == "all_staff":
            populated = [
                (key, value)
                for key, value in raw_payload.items()
                if _present(value)
            ]
            if (
                not _present(raw_payload.get("Name"))
                and populated
                and all(
                    key.casefold().startswith("trainer ")
                    and isinstance(value, bool)
                    for key, value in populated
                )
            ):
                return "Validation Artifact - Excluded", None, [{
                    "code": "non_course_validation_artifact",
                    "message": (
                        "This row contains only trainer-column validation flags "
                        "and has no course name or course details."
                    ),
                }]
        if workbook_kind == "all_staff":
            issues = [{
                "code": "secondary_catalogue_reconciliation_required",
                "message": (
                    "The All Staff catalogue is secondary and must be reconciled "
                    "against the Managers Only catalogue before promotion. "
                    "After comparison, explicitly choose add_distinct or "
                    "already_represented and identify the existing course when applicable."
                ),
            }]
        else:
            issues = []

        title = raw_payload.get("Name")
        category = raw_payload.get("Category")
        duration = _number(
            raw_payload.get("Duration (hrs)"),
            "course_duration_hours",
            issues,
        )
        cost_columns = [
            key for key in raw_payload
            if key.strip().casefold().startswith("cost")
        ]
        costs = [
            _number(raw_payload.get(key), "course_cost", issues)
            for key in cost_columns
            if _present(raw_payload.get(key))
        ]
        if len(costs) > 1 and any(cost != costs[0] for cost in costs[1:]):
            issues.append({
                "code": "conflicting_cost_columns",
                "message": (
                    "The workbook contains different values in its cost "
                    "columns. Select the applicable value before promotion."
                ),
            })

        if not _present(title):
            issues.append({
                "code": "missing_course_name",
                "message": "Course Name is required.",
            })
        if not _present(category):
            issues.append({
                "code": "missing_course_category",
                "message": "Course Category is required.",
            })
        if duration is None or duration <= 0:
            if not any(issue["code"] == "invalid_course_duration_hours" for issue in issues):
                issues.append({
                    "code": "invalid_course_duration_hours",
                    "message": "Course duration must be greater than zero.",
                })

        delivery_mode = raw_payload.get("Delivery Style")
        if not _present(delivery_mode):
            issues.append({
                "code": "missing_delivery_style",
                "message": "Delivery Style is required.",
            })
        certificate = _yes_no(
            raw_payload.get("Certificate"),
            "provides_certificate",
            issues,
        )

        trainers = [
            str(raw_payload[key]).strip()
            for key in sorted(raw_payload)
            if key.casefold().startswith("trainer ")
            and _present(raw_payload[key])
        ]
        course_cost = costs[0] if costs and len(set(costs)) == 1 else (
            costs[0] if len(costs) == 1 else None
        )
        normalized = {
            "course_title": str(title).strip() if _present(title) else "",
            "course_description": (
                str(raw_payload["Content"]).strip()
                if _present(raw_payload.get("Content"))
                else ""
            ),
            "course_category": str(category).strip() if _present(category) else "",
            "course_duration_hours": duration,
            "course_provider": (
                str(raw_payload["Provider"]).strip()
                if _present(raw_payload.get("Provider"))
                else None
            ),
            "delivery_mode": (
                str(delivery_mode).strip() if _present(delivery_mode) else ""
            ),
            "trainer_names": ", ".join(trainers) or None,
            "target_job_levels": (
                str(raw_payload["Level"]).strip()
                if _present(raw_payload.get("Level"))
                else None
            ),
            "provides_certificate": certificate,
            "has_assessment": False,
            "assessment_type": "None",
            "course_cost": course_cost,
            "currency": None,
            "source_key": source_key,
        }
        if workbook_kind == "all_staff":
            normalized["reconciliation_action"] = None
            normalized["reconciliation_course_id"] = None
            return "Secondary Course Candidate", normalized, issues
        return "Course Catalogue", normalized, issues

    if workbook_kind == "managers_only" and worksheet == "Reporting":
        if row_number == 2:
            return "Header Row", None, []
        if 3 <= row_number <= 53:
            employee_id = raw_payload.get("HR Code")
            full_name = raw_payload.get("Name")
            issues = []
            if not isinstance(employee_id, str) or not employee_id.strip():
                issues.append({
                    "code": "employee_hr_code_required",
                    "message": "The original HR Code must be preserved as a string.",
                })
            if not _present(full_name):
                issues.append({
                    "code": "employee_name_required",
                    "message": "An employee name is required for identity reconciliation.",
                })
            issues.append({
                "code": "employee_reconciliation_required",
                "message": (
                    "Review the HR Code and exact name against the company "
                    "employee master. No new employee or manager link is created "
                    "from this workbook."
                ),
            })
            return "Employee Candidate", {
                "employee_id_source": employee_id.strip() if isinstance(employee_id, str) else None,
                "employee_name_source": str(full_name).strip() if _present(full_name) else None,
                "manager_name_source": (
                    str(raw_payload["Manager"]).strip()
                    if _present(raw_payload.get("Manager"))
                    else None
                ),
                "source_key": source_key,
            }, issues
        if 54 <= row_number <= 57:
            return "Reconciliation Row - Excluded", None, [{
                "code": "non_employee_reconciliation_row",
                "message": "This row is not an importable employee record.",
            }]
        if 58 <= row_number <= 62:
            return "Summary Row - Excluded", None, [{
                "code": "summary_row_not_importable",
                "message": "Summary rows are not employee or enrolment records.",
            }]

    if workbook_kind == "managers_only" and worksheet == "Planning":
        return "Planning Aggregate - Excluded", None, [{
            "code": "aggregate_not_enrolment",
            "message": (
                "Historical planning totals are aggregates and cannot be "
                "promoted as individual enrolments or completions."
            ),
        }]

    if workbook_kind == "skill_matrix" and worksheet == "Skill Matrix Definition":
        name = raw_payload.get("Skill")
        if not _present(name):
            return "Section Row - Excluded", None, []
        category_source = raw_payload.get("Column E")
        category_lookup = {
            "core skill": "Core",
            "specialized skill": "Specialized",
        }
        category = (
            category_lookup.get(str(category_source).strip().casefold())
            if _present(category_source)
            else None
        )
        issues: list[dict] = []
        if category is None:
            issues.append({
                "code": "technical_category_required",
                "message": "Select Core or Specialized before promotion.",
            })
        levels: dict[str, str | None] = {}
        for column, value in raw_payload.items():
            match = re.match(r"^(L[0-4])\b", column, re.I)
            if match:
                code = match.group(1).upper()
                levels[code] = str(value).strip() if _present(value) else None
                if code != "L4" and not levels[code]:
                    issues.append({
                        "code": f"missing_{code.casefold()}_definition",
                        "message": f"{code} definition is required.",
                    })
        if not levels:
            issues.append({
                "code": "technical_levels_missing",
                "message": "No technical level definitions were supplied.",
            })
        complete = len(levels) == 5 and all(levels.values())
        return "Competency Candidate", {
            "competency_kind": "Technical",
            "competency_name": str(name).strip(),
            "category": category,
            "owner_source": (
                str(raw_payload["Who"]).strip()
                if _present(raw_payload.get("Who"))
                else None
            ),
            "level_definitions": levels,
            "definition_status": "Complete" if complete else "Incomplete",
            "source_key": source_key,
        }, issues

    if workbook_kind == "skill_matrix" and worksheet == "Help File":
        parent = raw_payload.get("Skill")
        topic = raw_payload.get("Technical Topic")
        definition = raw_payload.get("Definition")
        issues = []
        if not _present(parent):
            issues.append({
                "code": "topic_parent_required",
                "message": "Parent skill is required.",
            })
        if not _present(topic):
            issues.append({
                "code": "topic_name_required",
                "message": "Technical topic is required.",
            })
        if not _present(definition):
            issues.append({
                "code": "topic_definition_required",
                "message": "Topic definition is required.",
            })
        return "Topic Candidate", {
            "competency_name": str(parent).strip() if _present(parent) else "",
            "topic_name": str(topic).strip() if _present(topic) else "",
            "description": str(definition).strip() if _present(definition) else None,
            "source_key": source_key,
        }, issues

    if workbook_kind == "skill_matrix" and worksheet == "Soft Skills competences":
        name = raw_payload.get("Competency Framework")
        if not _present(name):
            return "Section Row - Excluded", None, []
        levels = {
            key: str(value).strip() if _present(value) else None
            for key, value in raw_payload.items()
            if re.fullmatch(r"Level [1-5]", key)
        }
        issues = []
        for level, definition in levels.items():
            if not definition:
                issues.append({
                    "code": f"missing_{level.casefold().replace(' ', '_')}_definition",
                    "message": f"{level} behavioral definition is required.",
                })
        return "Competency Candidate", {
            "competency_kind": "Soft",
            "competency_name": str(name).strip(),
            "category": None,
            "owner_source": None,
            "level_definitions": levels,
            "definition_status": (
                "Complete" if len(levels) == 5 and all(levels.values())
                else "Incomplete"
            ),
            "source_key": source_key,
        }, issues

    if workbook_kind == "skill_matrix" and worksheet == "Soft Skills reqtitle":
        competency = raw_payload.get("Competency/ Title")
        if not _present(competency):
            return "Section Row - Excluded", None, []
        fields = list(raw_payload)
        requirements = []
        issues = []
        start = fields.index("Competency/ Title") + 1
        for index in range(start, len(fields), 2):
            profile_name = fields[index]
            if profile_name.startswith("Column "):
                continue
            description_column = fields[index + 1] if index + 1 < len(fields) else ""
            row_issues: list[dict] = []
            level_code = _level_code(
                raw_payload.get(profile_name),
                5,
                f"level_for_{profile_name}",
                row_issues,
            )
            description = raw_payload.get(description_column)
            if not _present(description):
                row_issues.append({
                    "code": f"missing_description_for_{profile_name}",
                    "message": f"A requirement description is required for {profile_name}.",
                })
            issues.extend(row_issues)
            requirements.append({
                "profile_name": " ".join(profile_name.split()),
                "minimum_level_code": level_code,
                "description": str(description).strip() if _present(description) else None,
            })
        return "Job Requirement", {
            "competency_name": str(competency).strip(),
            "requirements": requirements,
            "source_key": source_key,
        }, issues

    if workbook_kind == "skill_matrix" and worksheet == "Titles vs Levels":
        track_name = raw_payload.get("Experts' tracks")
        requirement_text = raw_payload.get(
            "Requriements(overall 13 scored core skill points among them:"
        )
        if not _present(track_name):
            return "Track Notes - Excluded", None, []
        if str(track_name).strip().casefold() in {
            "core skill", "specialized skill", "hints:"
        }:
            return "Track Notes - Excluded", None, []
        return "Career Track", {
            "track_name": str(track_name).strip(),
            "description": (
                str(requirement_text).strip()
                if _present(requirement_text)
                else None
            ),
            "rule_status": "Unconfirmed",
            "core_rule_enabled": False,
            "experience_overlap_rule_enabled": False,
            "source_key": source_key,
        }, []

    if workbook_kind == "skill_matrix" and worksheet == "Assessors list":
        competency_name = raw_payload.get("Skill/Job Profile")
        if not _present(competency_name):
            return "Section Row - Excluded", None, []
        fields = list(raw_payload)
        authorizations = []
        issues = []
        for index in range(1, len(fields), 2):
            assessor_name = fields[index]
            if assessor_name.startswith("Column "):
                continue
            if raw_payload.get(assessor_name) is not True:
                continue
            max_level_field = fields[index + 1] if index + 1 < len(fields) else ""
            level_issues: list[dict] = []
            maximum_level_code = _level_code(
                raw_payload.get(max_level_field),
                4,
                "assessor_maximum_level",
                level_issues,
                minimum=0,
            )
            issues.extend(level_issues)
            authorizations.append({
                "assessor_name_source": assessor_name.strip(),
                "maximum_level_code": maximum_level_code,
            })
        return "Assessor Candidate", {
            "competency_name": str(competency_name).strip(),
            "authorizations": authorizations,
            "source_key": source_key,
        }, issues

    if workbook_kind == "skill_matrix" and worksheet == "Assessment Report template":
        return "Assessment Template - Excluded", None, [{
            "code": "template_not_assessment",
            "message": "The blank assessment template is not an assessment record.",
        }]

    return "Needs Mapping", None, [{
        "code": "human_mapping_required",
        "message": (
            "This worksheet has no automatic production mapping; review and "
            "map it before promotion."
        ),
    }]


def validate_course_promotion_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a strict allow-listed course payload or raise a clear error."""
    title = payload.get("course_title")
    category = payload.get("course_category")
    delivery_mode = payload.get("delivery_mode")
    duration = payload.get("course_duration_hours")
    if not isinstance(title, str) or len(title.strip()) < 2:
        raise ValueError("A valid course_title is required.")
    if not isinstance(category, str) or not category.strip():
        raise ValueError("A valid course_category is required.")
    if not isinstance(delivery_mode, str) or not delivery_mode.strip():
        raise ValueError("A valid delivery_mode is required.")
    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or duration <= 0
    ):
        raise ValueError("course_duration_hours must be greater than zero.")
    cost = payload.get("course_cost")
    if cost is not None and (
        isinstance(cost, bool)
        or not isinstance(cost, (int, float))
        or not math.isfinite(cost)
        or cost < 0
    ):
        raise ValueError("course_cost must be a non-negative number or null.")
    certificate = payload.get("provides_certificate", False)
    if not isinstance(certificate, bool):
        raise ValueError("provides_certificate must be a boolean.")

    optional_fields = {
        "course_description": None,
        "course_provider": 150,
        "trainer_names": 1000,
        "target_job_levels": 300,
    }
    optional_values = {}
    for field, max_length in optional_fields.items():
        value = payload.get(field)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{field} must be a string or null.")
        if max_length is not None and value is not None and len(value) > max_length:
            raise ValueError(f"{field} exceeds the {max_length}-character limit.")
        optional_values[field] = value
    if len(title.strip()) > 200:
        raise ValueError("course_title exceeds the 200-character limit.")
    if len(category.strip()) > 100:
        raise ValueError("course_category exceeds the 100-character limit.")
    if len(delivery_mode.strip()) > 30:
        raise ValueError("delivery_mode exceeds the 30-character limit.")

    return {
        "course_title": title.strip(),
        "course_description": optional_values["course_description"] or "",
        "course_category": category.strip(),
        "course_duration_hours": float(duration),
        "course_provider": optional_values["course_provider"],
        "trainer_names": optional_values["trainer_names"],
        "delivery_mode": delivery_mode.strip(),
        "target_job_levels": optional_values["target_job_levels"],
        "has_assessment": False,
        "provides_certificate": certificate,
        "assessment_type": "None",
        "course_cost": float(cost) if cost is not None else None,
        "currency": None,
    }
