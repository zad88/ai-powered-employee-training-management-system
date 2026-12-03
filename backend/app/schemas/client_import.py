from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


WorkbookKind = Literal["skill_matrix", "managers_only", "all_staff"]


class ClientImportCorrection(BaseModel):
    normalized_payload: dict
    validation_issues: list[dict] = Field(default_factory=list)


class ClientImportReview(BaseModel):
    review_status: Literal["Accepted", "Rejected"]


class ClientImportBatchResponse(BaseModel):
    id: int
    company_id: int
    entity_type: str
    file_name: str | None = None
    source_sha256: str | None = None
    status: str
    total_rows: int
    created_at: datetime


class ClientImportPromotionResponse(BaseModel):
    batch_id: int
    created_rows: int
    already_promoted_rows: int
    status: str


class ClientImportStagingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    import_batch_id: int
    entity_type: str
    worksheet: str
    row_number: int
    source_fingerprint: str
    raw_payload: dict
    normalized_payload: dict | None = None
    validation_issues: list | None = None
    row_classification: str
    review_status: str
    reviewed_by_user_id: int | None = None
