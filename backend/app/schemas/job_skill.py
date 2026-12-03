from pydantic import BaseModel, ConfigDict, Field, model_validator


class JobSkillCreate(BaseModel):
    job_title: str = Field(min_length=2, max_length=150)
    skill_id: int | None = Field(default=None, gt=0)
    required_proficiency: int | None = Field(default=None, ge=1, le=5)
    competency_id: int | None = Field(default=None, gt=0)
    required_level_id: int | None = Field(default=None, gt=0)
    importance: str = Field(default="Medium", max_length=30)

    @model_validator(mode="after")
    def validate_requirement_type(self):
        legacy = self.skill_id is not None and self.required_proficiency is not None
        framework = (
            self.competency_id is not None
            and self.required_level_id is not None
        )
        if legacy == framework:
            raise ValueError(
                "Provide either a legacy skill and proficiency or a framework competency and level."
            )
        if (self.skill_id is None) != (self.required_proficiency is None):
            raise ValueError("Legacy skill requirements need both legacy fields.")
        if (self.competency_id is None) != (self.required_level_id is None):
            raise ValueError("Framework requirements need both framework fields.")
        if self.skill_id is not None and self.competency_id is not None:
            raise ValueError("A requirement cannot mix legacy and framework fields.")
        return self


class JobSkillUpdate(BaseModel):
    required_proficiency: int | None = Field(default=None, ge=1, le=5)
    required_level_id: int | None = Field(default=None, gt=0)
    importance: str | None = Field(default=None, max_length=30)


class JobSkillApproval(BaseModel):
    approval_status: str = Field(pattern="^(Approved|Rejected)$")


class JobSkillFromProfile(BaseModel):
    profile_requirement_id: int = Field(gt=0)
    job_title: str = Field(min_length=2, max_length=150)
    importance: str = Field(min_length=1, max_length=30)


class JobSkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    job_title: str
    skill_id: int | None = None
    required_proficiency: int | None = None
    competency_id: int | None = None
    required_level_id: int | None = None
    source_profile_requirement_id: int | None = None
    importance: str
    approval_status: str
    approved_by: int | None = None