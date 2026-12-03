from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FrameworkVersionCreate(BaseModel):
    framework_name: str = Field(min_length=2, max_length=150)
    version_label: str = Field(min_length=1, max_length=50)
    source_file_name: str | None = Field(default=None, max_length=255)
    source_sha256: str | None = Field(default=None, min_length=64, max_length=64)
    source_metadata: dict | None = None
    effective_from: date | None = None
    effective_to: date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if (
            self.effective_from is not None
            and self.effective_to is not None
            and self.effective_to < self.effective_from
        ):
            raise ValueError("Effective end date cannot be before start date")
        return self


class FrameworkVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    framework_name: str
    version_label: str
    status: str
    effective_from: date | None = None
    effective_to: date | None = None
    source_file_name: str | None = None
    source_sha256: str | None = None
    core_points_threshold: Decimal | None = None
    core_rule_enabled: bool
    experience_overlap_rule_enabled: bool
    promotion_rule_status: str


class CompetencyScaleCreate(BaseModel):
    scale_kind: Literal["Technical", "Soft"]
    scale_name: str = Field(min_length=2, max_length=150)


class CompetencyScaleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    framework_version_id: int
    scale_kind: str
    scale_name: str


class CompetencyLevelCreate(BaseModel):
    level_code: str = Field(min_length=1, max_length=30)
    order_index: int = Field(ge=0)
    points: Decimal | None = None
    description: str | None = None
    experience_months: int | None = Field(default=None, ge=0)
    definition_complete: bool = True
    source_sheet: str | None = Field(default=None, max_length=150)
    source_row: int | None = Field(default=None, gt=0)


class CompetencyLevelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    scale_id: int
    level_code: str
    order_index: int
    points: Decimal | None = None
    description: str | None = None
    experience_months: int | None = None
    definition_complete: bool
    source_sheet: str | None = None
    source_row: int | None = None


class FrameworkCompetencyCreate(BaseModel):
    scale_id: int = Field(gt=0)
    global_skill_id: int | None = Field(default=None, gt=0)
    competency_name: str = Field(min_length=2, max_length=200)
    competency_kind: Literal["Technical", "Soft"]
    category: Literal["Core", "Specialized"] | None = None
    description: str | None = None
    owner_source: str | None = Field(default=None, max_length=200)
    owner_employee_id: int | None = Field(default=None, gt=0)
    definition_status: Literal["Complete", "Incomplete", "Needs Review"] = (
        "Needs Review"
    )
    source_sheet: str | None = Field(default=None, max_length=150)
    source_row: int | None = Field(default=None, gt=0)
    source_column: str | None = Field(default=None, max_length=50)
    source_value: dict | None = None

    @model_validator(mode="after")
    def validate_category(self):
        if self.competency_kind == "Technical" and self.category is None:
            raise ValueError("Technical competencies require Core or Specialized category")
        if self.competency_kind == "Soft" and self.category is not None:
            raise ValueError("Soft competencies cannot use technical categories")
        return self


class CompetencyOwnerReconciliation(BaseModel):
    employee_id: int = Field(gt=0)


class FrameworkCompetencyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    framework_version_id: int
    scale_id: int
    global_skill_id: int | None = None
    competency_name: str
    competency_kind: str
    category: str | None = None
    description: str | None = None
    owner_source: str | None = None
    owner_employee_id: int | None = None
    definition_status: str
    source_sheet: str | None = None
    source_row: int | None = None


class CompetencyTopicCreate(BaseModel):
    topic_name: str = Field(min_length=1, max_length=250)
    description: str | None = None
    source_sheet: str | None = Field(default=None, max_length=150)
    source_row: int | None = Field(default=None, gt=0)
    source_entry_key: str | None = Field(default=None, max_length=128)


class CompetencyTopicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    competency_id: int
    topic_name: str
    description: str | None = None
    source_sheet: str | None = None
    source_row: int | None = None
    source_entry_key: str


class CareerTrackCreate(BaseModel):
    track_name: str = Field(min_length=2, max_length=150)
    description: str | None = None
    source_sheet: str | None = Field(default=None, max_length=150)


class CareerTrackRequirementCreate(BaseModel):
    competency_id: int = Field(gt=0)
    minimum_level_id: int = Field(gt=0)
    source_sheet: str | None = Field(default=None, max_length=150)
    source_row: int | None = Field(default=None, gt=0)
    is_enabled: bool = True


class CareerTrackRequirementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    track_id: int
    competency_id: int
    minimum_level_id: int
    is_enabled: bool
    source_sheet: str | None = None
    source_row: int | None = None


class CompetencyProfileCreate(BaseModel):
    profile_name: str = Field(min_length=2, max_length=150)
    competency_ids: list[int] = Field(min_length=1)


class AssessorAuthorizationCreate(BaseModel):
    assessor_user_id: int | None = Field(default=None, gt=0)
    assessor_name_source: str = Field(min_length=2, max_length=200)
    competency_id: int | None = Field(default=None, gt=0)
    profile_id: int | None = Field(default=None, gt=0)
    maximum_level_id: int | None = Field(default=None, gt=0)
    source_sheet: str | None = Field(default=None, max_length=150)
    source_row: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_scope(self):
        if (self.competency_id is None) == (self.profile_id is None):
            raise ValueError("Choose exactly one competency or profile scope")
        return self


class AssessorAuthorizationReview(BaseModel):
    authorization_status: Literal["Approved", "Rejected"]


class AssessorAuthorizationReconciliation(BaseModel):
    assessor_user_id: int = Field(gt=0)


class CareerTrackAssignmentCreate(BaseModel):
    employee_id: int = Field(gt=0)
    track_id: int = Field(gt=0)
    effective_from: date | None = None
    effective_to: date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if (
            self.effective_from is not None
            and self.effective_to is not None
            and self.effective_to < self.effective_from
        ):
            raise ValueError("Assignment end date cannot be before start date")
        return self
