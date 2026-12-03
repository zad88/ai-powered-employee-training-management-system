from datetime import date

from sqlalchemy import (
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class SkillAssessment(Base):
    __tablename__ = "skill_assessments"

    __table_args__ = (
        ForeignKeyConstraint(
            ["competency_id", "company_id"],
            ["framework_competencies.id", "framework_competencies.company_id"],
            ondelete="RESTRICT",
            name="fk_assessment_competency_company",
        ),
        CheckConstraint(
            "(skill_id IS NOT NULL AND proficiency_level IS NOT NULL "
            "AND competency_id IS NULL) OR "
            "(skill_id IS NULL AND proficiency_level IS NULL "
            "AND competency_id IS NOT NULL AND "
            "(self_assessed_level_id IS NOT NULL OR "
            "manager_assessed_level_id IS NOT NULL OR "
            "assessor_evaluation_level_id IS NOT NULL OR "
            "confirmed_level_id IS NOT NULL))",
            name="ck_assessment_legacy_or_framework",
        ),
    )

    assessment_id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True
    )

    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"),
        nullable=False,
        index=True
    )

    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id"),
        nullable=False,
        index=True
    )

    assessed_by: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id"),
        nullable=True,
    )
    assessed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id"),
        nullable=True,
    )
    reviewed_by: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id"),
        nullable=True,
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id"),
        nullable=True,
    )

    skill_id: Mapped[int | None] = mapped_column(
        ForeignKey("skills.skill_id"),
        nullable=True
    )

    proficiency_level: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    competency_id: Mapped[int | None] = mapped_column(
        ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    self_assessed_level_id: Mapped[int | None] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=True,
    )

    manager_assessed_level_id: Mapped[int | None] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=True,
    )

    assessor_evaluation_level_id: Mapped[int | None] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=True,
    )

    confirmed_level_id: Mapped[int | None] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=True,
    )

    nominated_assessor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=True,
    )

    manager_feedback: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    mentoring_or_lectures: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    assessment_source: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    assessment_score: Mapped[float | None] = mapped_column(
        Float,
        nullable=True
    )

    evidence_quality: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Medium"
    )

    evidence_title: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True
    )

    evidence_description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    assessment_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    expiry_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True
    )

    assessor_comments: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    review_comments: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    evidence_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Pending Review"
    )

    employee = relationship(
        "Employee",
        back_populates="skill_assessments",
        foreign_keys=[employee_id],
    )

    topic_evidence: Mapped[list["CompetencyAssessmentTopicEvidence"]] = relationship(
        "CompetencyAssessmentTopicEvidence",
        back_populates="assessment",
        cascade="all, delete-orphan",
        order_by="CompetencyAssessmentTopicEvidence.id",
    )

    skill = relationship(
        "Skill",
        back_populates="assessments"
    )

