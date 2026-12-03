from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CourseSkillAISuggestionRequest(BaseModel):
    framework_version_id: int = Field(gt=0)
    competency_ids: list[int] | None = Field(default=None, max_length=50)


class CourseSkillCreate(BaseModel):
    course_id: int = Field(gt=0)
    skill_id: int | None = Field(default=None, gt=0)
    competency_id: int | None = Field(default=None, gt=0)
    proficiency_level: int | None = Field(default=None, ge=1, le=5)
    competency_level_id: int | None = Field(default=None, gt=0)
    mapping_origin: Literal["Manual", "Imported"] = "Manual"
    mapping_notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_mapping_type(self):
        if (self.skill_id is None) == (self.competency_id is None):
            raise ValueError(
                "Provide exactly one legacy skill or framework competency."
            )
        if self.competency_id is not None and self.proficiency_level is not None:
            raise ValueError(
                "Framework mappings use configured competency level identifiers."
            )
        if self.skill_id is not None and self.competency_level_id is not None:
            raise ValueError(
                "Legacy mappings cannot use framework competency levels."
            )
        return self


class CourseSkillApproval(BaseModel):
    approval_status: str = Field(pattern="^(Approved|Rejected)$")


class CourseSkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    course_id: int
    skill_id: int | None = None
    competency_id: int | None = None
    proficiency_level: int | None = None
    competency_level_id: int | None = None
    mapping_origin: str
    mapping_notes: str | None = None
    approval_status: str
    approved_by: int | None = None