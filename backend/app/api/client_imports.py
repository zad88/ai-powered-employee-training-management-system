import hashlib
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.dependencies import AuthContext, get_auth_context, get_db
from backend.app.db.competency_framework import ClientImportStagingRow
from backend.app.db.course import Course
from backend.app.db.import_batch import ImportBatch
from backend.app.schemas.client_import import (
    ClientImportBatchResponse,
    ClientImportCorrection,
    ClientImportPromotionResponse,
    ClientImportReview,
    ClientImportStagingResponse,
    WorkbookKind,
)
from backend.app.services.client_workbook_import import (
    classify_and_map_client_row,
    parse_client_workbook,
    validate_course_promotion_payload,
)
from backend.app.services.client_competency_promoter import (
    promote_skill_matrix_rows,
    reconcile_employee_candidate_rows,
)
from backend.app.services.file_reader import (
    WorksheetSelectionRequired,
    read_tabular_file,
)


router = APIRouter(
    prefix="/client-imports",
    tags=["Client Workbook Imports"],
)

MAX_FILE_SIZE = 20 * 1024 * 1024
ENTITY_TYPES = {
    "skill_matrix": "competency_framework",
    "managers_only": "manager_workbook",
    "all_staff": "secondary_course_catalogue",
}


def _json_safe(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if hasattr(value, "item"):
        return _json_safe(value.item())
    return value


async def _read_limited(upload: UploadFile) -> bytes:
    content = bytearray()
    while True:
        chunk = await upload.read(min(1024 * 1024, MAX_FILE_SIZE + 1 - len(content)))
        if not chunk:
            break
        content.extend(chunk)
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(413, "The workbook exceeds the 20 MB limit.")
    if not content:
        raise HTTPException(400, "The uploaded workbook is empty.")
    return bytes(content)


def _find_existing_batch(
    db: Session,
    company_id: int,
    kind: str,
    source_sha256: str,
    worksheet: str,
) -> ImportBatch | None:
    batches = db.query(ImportBatch).filter(
        ImportBatch.company_id == company_id,
        ImportBatch.source_type == "client_workbook",
        ImportBatch.entity_type == ENTITY_TYPES[kind],
        ImportBatch.source_sha256 == source_sha256,
    ).all()
    return next(
        (
            batch
            for batch in batches
            if (batch.source_metadata or {}).get("worksheet") == worksheet
        ),
        None,
    )


@router.post(
    "/staging",
    response_model=ClientImportBatchResponse,
    status_code=201,
)
async def stage_client_workbook(
    workbook_kind: WorkbookKind = Form(...),
    file: UploadFile = File(...),
    worksheet: str | None = Form(default=None),
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    filename = Path((file.filename or "").replace("\\", "/").rsplit("/", 1)[-1])
    if not filename.name or filename.suffix.lower() not in {".xlsx", ".xls", ".csv"}:
        raise HTTPException(400, "Upload an XLSX, XLS, or CSV workbook.")
    content = await _read_limited(file)
    try:
        if filename.suffix.lower() == ".xlsx":
            parsed = parse_client_workbook(
                content,
                filename.name,
                workbook_kind,
                worksheet,
            )
        else:
            parsed = read_tabular_file(
                content,
                filename.name,
                sheet_name=worksheet,
                require_sheet_selection=True,
            )
    except WorksheetSelectionRequired as exc:
        raise HTTPException(
            422,
            detail={
                "message": str(exc),
                "available_sheets": exc.sheet_names,
            },
        ) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    selected_sheet = parsed.get("worksheet") or "CSV"
    source_row_numbers = parsed.get(
        "row_numbers",
        list(range(2, len(parsed["rows"]) + 2)),
    )

    source_sha256 = hashlib.sha256(content).hexdigest()
    existing_batch = _find_existing_batch(
        db,
        context.company_id,
        workbook_kind,
        source_sha256,
        selected_sheet,
    )
    if existing_batch is not None:
        return existing_batch

    entity_type = ENTITY_TYPES[workbook_kind]
    priority = "Primary" if workbook_kind == "managers_only" else (
        "Secondary" if workbook_kind == "all_staff" else "Primary"
    )
    metadata = {
        "workbook_kind": workbook_kind,
        "worksheet": selected_sheet,
        "priority": priority,
        "columns": parsed["columns"],
        "column_map": parsed.get("column_map", []),
        "header_row": parsed.get("header_row", 1),
        "preamble_rows": _json_safe(parsed.get("preamble_rows", [])),
        "total_rows": parsed["total_rows"],
        "promotion_status": "Staging Only",
    }
    batch = ImportBatch(
        company_id=context.company_id,
        created_by_user_id=context.user.user_id,
        source_type="client_workbook",
        entity_type=entity_type,
        file_name=filename.name,
        source_sha256=source_sha256,
        source_metadata=metadata,
        status="Needs Review",
        total_rows=parsed["total_rows"],
        successful_rows=0,
        failed_rows=0,
    )
    db.add(batch)
    db.flush()

    rows = []
    for raw_payload, row_number in zip(parsed["rows"], source_row_numbers):
        fingerprint_data = (
            f"{context.company_id}\x1f{entity_type}\x1f{source_sha256}"
            f"\x1f{selected_sheet}\x1f{row_number}"
        )
        fingerprint = hashlib.sha256(
            fingerprint_data.encode("utf-8")
        ).hexdigest()
        classification, normalized_payload, validation_issues = (
            classify_and_map_client_row(
                workbook_kind,
                selected_sheet,
                row_number,
                _json_safe(raw_payload),
                fingerprint,
            )
        )
        rows.append(ClientImportStagingRow(
            company_id=context.company_id,
            import_batch_id=batch.id,
            entity_type=entity_type,
            worksheet=selected_sheet,
            row_number=row_number,
            source_fingerprint=fingerprint,
            raw_payload=_json_safe(raw_payload),
            normalized_payload=normalized_payload,
            validation_issues=validation_issues,
            row_classification=classification,
            review_status="Pending",
        ))
    db.add_all(rows)
    try:
        db.commit()
        db.refresh(batch)
    except IntegrityError as exc:
        db.rollback()
        existing_batch = _find_existing_batch(
            db,
            context.company_id,
            workbook_kind,
            source_sha256,
            selected_sheet,
        )
        if existing_batch is not None:
            return existing_batch
        raise HTTPException(409, "Client workbook staging conflicted with another import.") from exc
    return batch


@router.get("/batches", response_model=list[ClientImportBatchResponse])
def list_client_import_batches(
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    return db.query(ImportBatch).filter(
        ImportBatch.company_id == context.company_id,
        ImportBatch.source_type == "client_workbook",
    ).order_by(ImportBatch.created_at.desc()).all()


@router.get(
    "/batches/{batch_id}/rows",
    response_model=list[ClientImportStagingResponse],
)
def list_client_import_rows(
    batch_id: int,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    batch = db.query(ImportBatch).filter(
        ImportBatch.id == batch_id,
        ImportBatch.company_id == context.company_id,
        ImportBatch.source_type == "client_workbook",
    ).first()
    if batch is None:
        raise HTTPException(404, "Client workbook import batch not found.")
    return db.query(ClientImportStagingRow).filter(
        ClientImportStagingRow.import_batch_id == batch_id,
        ClientImportStagingRow.company_id == context.company_id,
    ).order_by(
        ClientImportStagingRow.worksheet,
        ClientImportStagingRow.row_number,
    ).all()


@router.patch(
    "/rows/{row_id}/correction",
    response_model=ClientImportStagingResponse,
)
def correct_client_import_row(
    row_id: int,
    data: ClientImportCorrection,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    row = db.query(ClientImportStagingRow).filter(
        ClientImportStagingRow.id == row_id,
        ClientImportStagingRow.company_id == context.company_id,
    ).first()
    if row is None:
        raise HTTPException(404, "Client workbook staging row not found.")
    if row.review_status in {"Accepted", "Rejected"}:
        raise HTTPException(409, "Reviewed staging rows are immutable.")
    row.normalized_payload = data.normalized_payload
    row.validation_issues = data.validation_issues
    row.review_status = "Corrected"
    row.reviewed_by_user_id = context.user.user_id
    db.commit()
    db.refresh(row)
    return row


@router.put(
    "/rows/{row_id}/review",
    response_model=ClientImportStagingResponse,
)
def review_client_import_row(
    row_id: int,
    data: ClientImportReview,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    row = db.query(ClientImportStagingRow).filter(
        ClientImportStagingRow.id == row_id,
        ClientImportStagingRow.company_id == context.company_id,
    ).first()
    if row is None:
        raise HTTPException(404, "Client workbook staging row not found.")
    if row.review_status in {"Accepted", "Rejected"}:
        raise HTTPException(409, "Staging rows can only be reviewed once.")
    if data.review_status == "Accepted" and row.normalized_payload is None:
        raise HTTPException(
            422,
            "Correct and normalize a staging row before accepting it.",
        )
    row.review_status = data.review_status
    row.reviewed_by_user_id = context.user.user_id
    row.reviewed_at = datetime.now(timezone.utc)
    batch = db.query(ImportBatch).filter(
        ImportBatch.id == row.import_batch_id,
        ImportBatch.company_id == context.company_id,
    ).first()
    if batch is not None:
        pending_count = db.query(ClientImportStagingRow.id).filter(
            ClientImportStagingRow.import_batch_id == batch.id,
            ClientImportStagingRow.review_status.in_(("Pending", "Corrected")),
            ClientImportStagingRow.id != row.id,
        ).count()
        if pending_count == 0:
            batch.status = "Reviewed - Staging Only"
            batch.completed_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return row


@router.post(
    "/batches/{batch_id}/promote",
    response_model=ClientImportPromotionResponse,
)
def promote_client_import_batch(
    batch_id: int,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    batch = db.query(ImportBatch).filter(
        ImportBatch.id == batch_id,
        ImportBatch.company_id == context.company_id,
        ImportBatch.source_type == "client_workbook",
    ).first()
    if batch is None:
        raise HTTPException(404, "Client workbook import batch not found.")
    if batch.entity_type == ENTITY_TYPES["skill_matrix"]:
        if batch.status == "Promoted":
            return ClientImportPromotionResponse(
                batch_id=batch.id,
                created_rows=0,
                already_promoted_rows=batch.successful_rows,
                status=batch.status,
            )
        rows = db.query(ClientImportStagingRow).filter(
            ClientImportStagingRow.import_batch_id == batch.id,
            ClientImportStagingRow.company_id == context.company_id,
        ).order_by(ClientImportStagingRow.row_number).all()
        try:
            created, already_present = promote_skill_matrix_rows(
                db,
                batch,
                rows,
                context.company_id,
                context.user.user_id,
            )
            batch.successful_rows = created + already_present
            batch.failed_rows = sum(
                row.review_status == "Rejected"
                for row in rows
                if row.row_classification in {
                    "Competency Candidate",
                    "Topic Candidate",
                    "Job Requirement",
                    "Career Track",
                    "Assessor Candidate",
                }
            )
            batch.status = "Promoted"
            batch.completed_at = datetime.now(timezone.utc)
            batch_metadata = dict(batch.source_metadata or {})
            batch_metadata["promotion_status"] = "Promoted to framework records"
            batch.source_metadata = batch_metadata
            db.commit()
        except HTTPException:
            db.rollback()
            raise
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                409,
                "Competency promotion conflicted with existing framework data.",
            ) from exc
        return ClientImportPromotionResponse(
            batch_id=batch.id,
            created_rows=created,
            already_promoted_rows=already_present,
            status=batch.status,
        )
    if (
        batch.entity_type == ENTITY_TYPES["managers_only"]
        and (batch.source_metadata or {}).get("worksheet") == "Reporting"
    ):
        rows = db.query(ClientImportStagingRow).filter(
            ClientImportStagingRow.import_batch_id == batch.id,
            ClientImportStagingRow.company_id == context.company_id,
        ).order_by(ClientImportStagingRow.row_number).all()
        try:
            created, reconciled = reconcile_employee_candidate_rows(
                rows,
                context.company_id,
                db,
            )
            batch.successful_rows = created + reconciled
            batch.failed_rows = sum(
                row.review_status == "Rejected"
                for row in rows
                if row.row_classification == "Employee Candidate"
            )
            batch.status = "Promoted"
            batch.completed_at = datetime.now(timezone.utc)
            batch_metadata = dict(batch.source_metadata or {})
            batch_metadata["promotion_status"] = (
                "Employee candidates reconciled to existing company records"
            )
            batch.source_metadata = batch_metadata
            db.commit()
        except HTTPException:
            db.rollback()
            raise
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(
                409,
                "Employee reconciliation conflicted with existing company data.",
            ) from exc
        return ClientImportPromotionResponse(
            batch_id=batch.id,
            created_rows=created,
            already_promoted_rows=reconciled,
            status=batch.status,
        )
    if batch.status == "Promoted":
        return ClientImportPromotionResponse(
            batch_id=batch.id,
            created_rows=0,
            already_promoted_rows=batch.successful_rows,
            status=batch.status,
        )

    rows = db.query(ClientImportStagingRow).filter(
        ClientImportStagingRow.import_batch_id == batch.id,
        ClientImportStagingRow.company_id == context.company_id,
        ClientImportStagingRow.row_classification.in_(
            ("Course Catalogue", "Secondary Course Candidate")
        ),
    ).order_by(ClientImportStagingRow.row_number).all()
    if not rows:
        raise HTTPException(
            422,
            "This workbook worksheet has no supported course-catalogue rows to promote.",
        )
    if any(row.review_status in {"Pending", "Corrected"} for row in rows):
        raise HTTPException(
            409,
            "Review every mapped course row before promoting the batch.",
        )

    accepted_rows = [row for row in rows if row.review_status == "Accepted"]
    if not accepted_rows:
        raise HTTPException(422, "There are no accepted course rows to promote.")

    courses = []
    already_promoted = 0
    for row in accepted_rows:
        if row.validation_issues:
            raise HTTPException(
                422,
                detail={
                    "row_number": row.row_number,
                    "message": "Resolve all validation issues before promotion.",
                    "issues": row.validation_issues,
                },
            )
        if row.normalized_payload is None:
            raise HTTPException(
                422,
                detail={
                    "row_number": row.row_number,
                    "message": "Normalize the row before promotion.",
                },
            )
        try:
            course_values = validate_course_promotion_payload(
                row.normalized_payload
            )
        except ValueError as exc:
            raise HTTPException(
                422,
                detail={"row_number": row.row_number, "message": str(exc)},
            ) from exc

        if row.row_classification == "Secondary Course Candidate":
            action = row.normalized_payload.get("reconciliation_action")
            if action == "already_represented":
                represented_id = row.normalized_payload.get(
                    "reconciliation_course_id"
                )
                if isinstance(represented_id, bool) or not isinstance(represented_id, int):
                    raise HTTPException(
                        422,
                        detail={
                            "row_number": row.row_number,
                            "message": (
                                "Select the existing company course that "
                                "represents this secondary row."
                            ),
                        },
                    )
                represented_course = db.query(Course).filter(
                    Course.id == represented_id,
                    Course.company_id == context.company_id,
                ).first()
                if represented_course is None:
                    raise HTTPException(
                        422,
                        detail={
                            "row_number": row.row_number,
                            "message": (
                                "The selected reconciliation course is not in this company."
                            ),
                        },
                    )
                already_promoted += 1
                continue
            if action != "add_distinct":
                raise HTTPException(
                    422,
                    detail={
                        "row_number": row.row_number,
                        "message": (
                            "Choose add_distinct or already_represented after "
                            "reviewing the primary-catalogue comparison."
                        ),
                    },
                )

        existing = db.query(Course.id).filter(
            Course.company_id == context.company_id,
            Course.source_key == row.source_fingerprint,
        ).first()
        if existing is not None:
            already_promoted += 1
            continue

        courses.append(Course(
            **course_values,
            company_id=context.company_id,
            course_id=f"client-{row.source_fingerprint[:24]}",
            source_key=row.source_fingerprint,
            source_workbook=batch.file_name,
            source_worksheet=row.worksheet,
            source_row=row.row_number,
            is_active=True,
        ))

    db.add_all(courses)
    batch.successful_rows = len(courses) + already_promoted
    batch.failed_rows = sum(row.review_status == "Rejected" for row in rows)
    batch.status = "Promoted"
    batch.completed_at = datetime.now(timezone.utc)
    batch_metadata = dict(batch.source_metadata or {})
    batch_metadata["promotion_status"] = "Promoted"
    batch.source_metadata = batch_metadata
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409,
            "Course promotion conflicted with an existing company course.",
        ) from exc
    return ClientImportPromotionResponse(
        batch_id=batch.id,
        created_rows=len(courses),
        already_promoted_rows=already_promoted,
        status=batch.status,
    )


@router.get("/batches/{batch_id}/reconciliation")
def get_client_import_reconciliation(
    batch_id: int,
    context: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    batch = db.query(ImportBatch).filter(
        ImportBatch.id == batch_id,
        ImportBatch.company_id == context.company_id,
        ImportBatch.source_type == "client_workbook",
        ImportBatch.entity_type == ENTITY_TYPES["all_staff"],
    ).first()
    if batch is None:
        raise HTTPException(404, "Secondary catalogue import batch not found.")
    rows = db.query(ClientImportStagingRow).filter(
        ClientImportStagingRow.import_batch_id == batch.id,
        ClientImportStagingRow.company_id == context.company_id,
        ClientImportStagingRow.row_classification == "Secondary Course Candidate",
    ).order_by(ClientImportStagingRow.row_number).all()
    result = []
    for row in rows:
        payload = row.normalized_payload or {}
        title = payload.get("course_title")
        matches = []
        if isinstance(title, str) and title.strip():
            candidate_courses = db.query(Course).filter(
                Course.company_id == context.company_id,
                func.lower(Course.course_title) == title.strip().casefold(),
            ).order_by(Course.id).all()
            matches = [
                {
                    "course_id": course.id,
                    "course_title": course.course_title,
                    "duration_hours": course.course_duration_hours,
                    "cost": course.course_cost,
                    "currency": course.currency,
                    "source_workbook": course.source_workbook,
                    "source_worksheet": course.source_worksheet,
                    "source_row": course.source_row,
                }
                for course in candidate_courses
            ]
        result.append({
            "row_id": row.id,
            "source_row": row.row_number,
            "review_status": row.review_status,
            "source_course": {
                key: payload.get(key)
                for key in (
                    "course_title",
                    "course_duration_hours",
                    "course_cost",
                    "course_provider",
                    "course_category",
                    "delivery_mode",
                )
            },
            "candidate_courses": matches,
            "validation_issues": row.validation_issues or [],
        })
    return result
