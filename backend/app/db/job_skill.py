
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class JobSkill(Base):
    __tablename__ = "job_skills"

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "job_title",
            "skill_id",
            name="uq_company_job_skill"
        ),
        ForeignKeyConstraint(
            ["competency_id", "company_id"],
            ["framework_competencies.id", "framework_competencies.company_id"],
            ondelete="RESTRICT",
            name="fk_job_skill_competency_company",
        ),
        CheckConstraint(
            "(skill_id IS NOT NULL AND required_proficiency IS NOT NULL "
            "AND competency_id IS NULL AND required_level_id IS NULL) OR "
            "(skill_id IS NULL AND required_proficiency IS NULL "
            "AND competency_id IS NOT NULL AND required_level_id IS NOT NULL)",
            name="ck_job_skill_legacy_or_framework",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True
    )

    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"),
        nullable=False,
        index=True
    )

    job_title: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.skill_id"),
        nullable=True
    )

    required_proficiency: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    competency_id: Mapped[int | None] = mapped_column(
        ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    required_level_id: Mapped[int | None] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=True,
    )

    source_profile_requirement_id: Mapped[int | None] = mapped_column(
        ForeignKey("competency_profile_requirements.id", ondelete="RESTRICT"),
        nullable=True,
    )

    importance: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Medium"
    )

    approval_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Pending"
    )

    approved_by: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id"),
        nullable=True
    )
    approved_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id"),
        nullable=True,
    )

    # The skill required by this job
    skill = relationship(
        "Skill",
        back_populates="job_requirements"
    )

