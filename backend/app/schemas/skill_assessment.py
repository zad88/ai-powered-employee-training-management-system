from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


AssessmentSource = Literal[
    "Manager Assessment",
    "Technical Test",
    "Practical Demonstration",
    "Self-Assessment",
    "Project or Work Sample",
    "Certificate",
    "Peer Assessment",
    "External Assessment",
]

EvidenceQuality = Literal["Low", "Medium", "High"]

EvidenceStatus = Literal[
    "Approved",
    "Rejected",
    "Pending Review",
]


class SkillAssessmentCreate(BaseModel):
    employee_id: int = Field(gt=0)
    skill_id: int = Field(gt=0)

    proficiency_level: int = Field(ge=1, le=5)

    assessment_source: AssessmentSource
    assessment_score: float | None = Field(
        default=None,
        ge=0,
        le=100
    )

    evidence_quality: EvidenceQuality = "Medium"

    evidence_title: str = Field(
        min_length=2,
        max_length=200
    )

    evidence_description: str | None = Field(
        default=None,
        max_length=5000
    )

    assessment_date: date
    expiry_date: date | None = None

    assessor_comments: str | None = Field(
        default=None,
        max_length=5000
    )

    @model_validator(mode="after")
    def validate_dates(self):
        if (
            self.expiry_date is not None
            and self.expiry_date < self.assessment_date
        ):
            raise ValueError(
                "Expiry date cannot be before assessment date"
            )

        return self


class SkillAssessmentUpdate(BaseModel):
    proficiency_level: int | None = Field(
        default=None,
        ge=1,
        le=5
    )

    assessment_source: AssessmentSource | None = None

    assessment_score: float | None = Field(
        default=None,
        ge=0,
        le=100
    )

    evidence_quality: EvidenceQuality | None = None

    evidence_title: str | None = Field(
        default=None,
        min_length=2,
        max_length=200
    )

    evidence_description: str | None = Field(
        default=None,
        max_length=5000
    )

    assessment_date: date | None = None
    expiry_date: date | None = None

    assessor_comments: str | None = Field(
        default=None,
        max_length=5000
    )


class SkillAssessmentReview(BaseModel):
    evidence_status: EvidenceStatus


class FrameworkTopicEvidenceInput(BaseModel):
    topic_id: int = Field(gt=0)
    evidence: str | None = Field(default=None, max_length=5000)
    mentoring_or_lectures: str | None = Field(default=None, max_length=5000)
    manager_feedback: str | None = Field(default=None, max_length=5000)


class FrameworkSelfAssessmentCreate(BaseModel):
    employee_id: int = Field(gt=0)
    competency_id: int = Field(gt=0)
    level_id: int = Field(gt=0)
    assessment_date: date
    evidence_title: str | None = Field(default=None, max_length=200)
    evidence_description: str | None = Field(default=None, max_length=5000)
    nominated_assessor_user_id: int | None = Field(default=None, gt=0)
    topic_evidence: list[FrameworkTopicEvidenceInput] = Field(default_factory=list)


class FrameworkManagerAssessmentUpdate(BaseModel):
    level_id: int = Field(gt=0)
    manager_feedback: str | None = Field(default=None, max_length=5000)
    mentoring_or_lectures: str | None = Field(default=None, max_length=5000)
    topic_evidence: list[FrameworkTopicEvidenceInput] = Field(default_factory=list)


class FrameworkAssessorEvaluation(BaseModel):
    level_id: int = Field(gt=0)
    assessor_comments: str | None = Field(default=None, max_length=5000)
    topic_evidence: list[FrameworkTopicEvidenceInput] = Field(default_factory=list)


class FrameworkAssessmentReview(BaseModel):
    evidence_status: Literal["Approved", "Rejected"]
    review_comments: str | None = Field(default=None, max_length=5000)


class FrameworkTopicEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    topic_id: int
    evidence: str | None = None
    mentoring_or_lectures: str | None = None
    manager_feedback: str | None = None


class SkillAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    assessment_id: int
    company_id: int
    employee_id: int
    skill_id: int | None
    assessed_by: int | None = None
    assessed_by_user_id: int | None = None
    reviewed_by: int | None = None
    reviewed_by_user_id: int | None = None

    proficiency_level: int | None
    competency_id: int | None = None
    self_assessed_level_id: int | None = None
    manager_assessed_level_id: int | None = None
    assessor_evaluation_level_id: int | None = None
    confirmed_level_id: int | None = None
    nominated_assessor_user_id: int | None = None
    manager_feedback: str | None = None
    mentoring_or_lectures: str | None = None

    assessment_source: str
    assessment_score: float | None = None

    evidence_quality: str

    evidence_title: str | None = None
    evidence_description: str | None = None

    assessment_date: date
    expiry_date: date | None = None

    assessor_comments: str | None = None
    review_comments: str | None = None
    evidence_status: str
    topic_evidence: list[FrameworkTopicEvidenceResponse] = Field(default_factory=list)
