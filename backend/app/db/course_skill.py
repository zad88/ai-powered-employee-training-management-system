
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


class CourseSkill(Base):
    __tablename__ = "course_skills"

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "course_id",
            "skill_id",
            name="uq_company_course_skill"
        ),
        ForeignKeyConstraint(
            ["competency_id", "company_id"],
            ["framework_competencies.id", "framework_competencies.company_id"],
            ondelete="RESTRICT",
            name="fk_course_skill_competency_company",
        ),
        CheckConstraint(
            "(skill_id IS NOT NULL AND competency_id IS NULL) OR "
            "(skill_id IS NULL AND competency_id IS NOT NULL)",
            name="ck_course_skill_legacy_or_framework",
        ),
        CheckConstraint(
            "skill_id IS NULL OR competency_level_id IS NULL",
            name="ck_course_skill_legacy_level",
        ),
        CheckConstraint(
            "mapping_origin IN ('Manual', 'AI Suggested', 'Imported')",
            name="ck_course_skill_mapping_origin",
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

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id"),
        nullable=False,
        index=True
    )

    skill_id: Mapped[int | None] = mapped_column(
        ForeignKey("skills.skill_id"),
        nullable=True,
        index=True
    )

    competency_id: Mapped[int | None] = mapped_column(
        ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    proficiency_level: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    competency_level_id: Mapped[int | None] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=True,
    )

    mapping_origin: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="Manual",
    )

    mapping_notes: Mapped[str | None] = mapped_column(
        String(2000),
        nullable=True,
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

    # Course associated with this skill
    course = relationship(
        "Course",
        back_populates="course_skills"
    )

    # Skill associated with this course
    skill = relationship(
        "Skill",
        back_populates="course_skills"
    )

