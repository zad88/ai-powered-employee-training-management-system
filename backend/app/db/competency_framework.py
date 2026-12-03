from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class CompetencyFrameworkVersion(Base):
    __tablename__ = "competency_framework_versions"

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "framework_name",
            "version_label",
            name="uq_competency_framework_company_version",
        ),
        UniqueConstraint("id", "company_id", name="uq_framework_id_company"),
        CheckConstraint(
            "status IN ('Draft', 'Published', 'Retired')",
            name="ck_competency_framework_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"),
        nullable=False,
        index=True,
    )
    framework_name: Mapped[str] = mapped_column(String(150), nullable=False)
    version_label: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="Draft"
    )
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_file_name: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    source_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    core_points_threshold: Mapped[Decimal | None] = mapped_column(
        Numeric(8, 2), nullable=True
    )
    core_rule_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    experience_overlap_rule_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    promotion_rule_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="Unconfirmed"
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    published_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CompetencyScale(Base):
    __tablename__ = "competency_scales"

    __table_args__ = (
        UniqueConstraint(
            "framework_version_id",
            "scale_kind",
            name="uq_framework_scale_kind",
        ),
        CheckConstraint(
            "scale_kind IN ('Technical', 'Soft')",
            name="ck_competency_scale_kind",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    framework_version_id: Mapped[int] = mapped_column(
        ForeignKey("competency_framework_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    scale_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    scale_name: Mapped[str] = mapped_column(String(150), nullable=False)


class CompetencyLevel(Base):
    __tablename__ = "competency_levels"

    __table_args__ = (
        UniqueConstraint("scale_id", "level_code", name="uq_scale_level_code"),
        UniqueConstraint("scale_id", "order_index", name="uq_scale_level_order"),
        CheckConstraint("order_index >= 0", name="ck_level_order_nonnegative"),
        CheckConstraint(
            "experience_months IS NULL OR experience_months >= 0",
            name="ck_level_experience_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    scale_id: Mapped[int] = mapped_column(
        ForeignKey("competency_scales.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    level_code: Mapped[str] = mapped_column(String(30), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    points: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    experience_months: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    definition_complete: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    source_sheet: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CompetencyLevelDefinition(Base):
    __tablename__ = "competency_level_definitions"

    __table_args__ = (
        UniqueConstraint(
            "competency_id",
            "level_id",
            name="uq_competency_level_definition",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    competency_id: Mapped[int] = mapped_column(
        ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    level_id: Mapped[int] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    definition: Mapped[str | None] = mapped_column(Text, nullable=True)
    definition_complete: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    source_sheet: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_column: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class FrameworkCompetency(Base):
    __tablename__ = "framework_competencies"

    __table_args__ = (
        UniqueConstraint(
            "framework_version_id",
            "competency_name",
            "competency_kind",
            name="uq_framework_competency_name_kind",
        ),
        UniqueConstraint("id", "company_id", name="uq_competency_id_company"),
        ForeignKeyConstraint(
            ["framework_version_id", "company_id"],
            [
                "competency_framework_versions.id",
                "competency_framework_versions.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_competency_framework_company",
        ),
        CheckConstraint(
            "competency_kind IN ('Technical', 'Soft')",
            name="ck_framework_competency_kind",
        ),
        CheckConstraint(
            "(competency_kind = 'Technical' AND category IN ('Core', 'Specialized')) "
            "OR (competency_kind = 'Soft' AND category IS NULL)",
            name="ck_framework_competency_category",
        ),
        CheckConstraint(
            "definition_status IN ('Complete', 'Incomplete', 'Needs Review')",
            name="ck_framework_competency_definition_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"), nullable=False, index=True
    )
    framework_version_id: Mapped[int] = mapped_column(
        ForeignKey("competency_framework_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    scale_id: Mapped[int] = mapped_column(
        ForeignKey("competency_scales.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    global_skill_id: Mapped[int | None] = mapped_column(
        ForeignKey("skills.skill_id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    competency_name: Mapped[str] = mapped_column(String(200), nullable=False)
    competency_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    category: Mapped[str | None] = mapped_column(String(30), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_source: Mapped[str | None] = mapped_column(String(200), nullable=True)
    owner_employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", ondelete="SET NULL"), nullable=True
    )
    definition_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="Needs Review"
    )
    source_sheet: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_column: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class CompetencyTopic(Base):
    __tablename__ = "competency_topics"

    __table_args__ = (
        UniqueConstraint(
            "competency_id",
            "source_entry_key",
            name="uq_competency_topic_source_entry",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    competency_id: Mapped[int] = mapped_column(
        ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    topic_name: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_sheet: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_entry_key: Mapped[str] = mapped_column(String(128), nullable=False)


class CareerTrack(Base):
    __tablename__ = "career_tracks"

    __table_args__ = (
        UniqueConstraint(
            "framework_version_id",
            "track_name",
            name="uq_framework_career_track_name",
        ),
        UniqueConstraint("id", "company_id", name="uq_career_track_id_company"),
        ForeignKeyConstraint(
            ["framework_version_id", "company_id"],
            [
                "competency_framework_versions.id",
                "competency_framework_versions.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_career_track_framework_company",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"), nullable=False, index=True
    )
    framework_version_id: Mapped[int] = mapped_column(
        ForeignKey("competency_framework_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    track_name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    core_points_threshold: Mapped[Decimal | None] = mapped_column(
        Numeric(8, 2), nullable=True
    )
    core_rule_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    experience_overlap_rule_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    rule_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="Unconfirmed"
    )
    source_sheet: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CompetencyProfile(Base):
    __tablename__ = "competency_profiles"

    __table_args__ = (
        UniqueConstraint(
            "framework_version_id",
            "profile_name",
            name="uq_framework_competency_profile_name",
        ),
        UniqueConstraint("id", "company_id", name="uq_profile_id_company"),
        ForeignKeyConstraint(
            ["framework_version_id", "company_id"],
            [
                "competency_framework_versions.id",
                "competency_framework_versions.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_competency_profile_framework_company",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"), nullable=False, index=True
    )
    framework_version_id: Mapped[int] = mapped_column(
        ForeignKey("competency_framework_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    profile_name: Mapped[str] = mapped_column(String(150), nullable=False)


class CompetencyProfileCompetency(Base):
    __tablename__ = "competency_profile_competencies"

    __table_args__ = (
        UniqueConstraint(
            "profile_id",
            "competency_id",
            name="uq_competency_profile_member",
        ),
        ForeignKeyConstraint(
            ["profile_id", "company_id"],
            ["competency_profiles.id", "competency_profiles.company_id"],
            ondelete="RESTRICT",
            name="fk_profile_competency_profile_company",
        ),
        ForeignKeyConstraint(
            ["competency_id", "company_id"],
            [
                "framework_competencies.id",
                "framework_competencies.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_profile_competency_competency_company",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"), nullable=False, index=True
    )
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("competency_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    competency_id: Mapped[int] = mapped_column(
        ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )


class CompetencyProfileRequirement(Base):
    __tablename__ = "competency_profile_requirements"

    __table_args__ = (
        UniqueConstraint(
            "profile_id",
            "competency_id",
            name="uq_profile_competency_requirement",
        ),
        ForeignKeyConstraint(
            ["profile_id", "company_id"],
            ["competency_profiles.id", "competency_profiles.company_id"],
            ondelete="RESTRICT",
            name="fk_profile_requirement_profile_company",
        ),
        ForeignKeyConstraint(
            ["competency_id", "company_id"],
            [
                "framework_competencies.id",
                "framework_competencies.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_profile_requirement_competency_company",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"), nullable=False, index=True
    )
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("competency_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    competency_id: Mapped[int] = mapped_column(
        ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    minimum_level_id: Mapped[int] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_sheet: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )


class CareerTrackRequirement(Base):
    __tablename__ = "career_track_requirements"

    __table_args__ = (
        UniqueConstraint(
            "track_id",
            "competency_id",
            name="uq_career_track_competency",
        ),
        ForeignKeyConstraint(
            ["track_id", "company_id"],
            ["career_tracks.id", "career_tracks.company_id"],
            ondelete="RESTRICT",
            name="fk_track_requirement_track_company",
        ),
        ForeignKeyConstraint(
            ["competency_id", "company_id"],
            [
                "framework_competencies.id",
                "framework_competencies.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_track_requirement_competency_company",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"), nullable=False, index=True
    )
    track_id: Mapped[int] = mapped_column(
        ForeignKey("career_tracks.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    competency_id: Mapped[int] = mapped_column(
        ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    minimum_level_id: Mapped[int] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_sheet: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )


class EmployeeCareerTrack(Base):
    __tablename__ = "employee_career_tracks"

    __table_args__ = (
        ForeignKeyConstraint(
            ["employee_id", "company_id"],
            ["employees.id", "employees.company_id"],
            ondelete="RESTRICT",
            name="fk_employee_career_track_employee_company",
        ),
        ForeignKeyConstraint(
            ["track_id", "company_id"],
            ["career_tracks.id", "career_tracks.company_id"],
            ondelete="RESTRICT",
            name="fk_employee_career_track_track_company",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from",
            name="ck_employee_career_track_dates",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"), nullable=False, index=True
    )
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    track_id: Mapped[int] = mapped_column(
        ForeignKey("career_tracks.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="Active"
    )


class AssessorAuthorization(Base):
    __tablename__ = "assessor_authorizations"

    __table_args__ = (
        ForeignKeyConstraint(
            ["framework_version_id", "company_id"],
            [
                "competency_framework_versions.id",
                "competency_framework_versions.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_assessor_authorization_framework_company",
        ),
        ForeignKeyConstraint(
            ["competency_id", "company_id"],
            [
                "framework_competencies.id",
                "framework_competencies.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_assessor_authorization_competency_company",
        ),
        ForeignKeyConstraint(
            ["profile_id", "company_id"],
            ["competency_profiles.id", "competency_profiles.company_id"],
            ondelete="RESTRICT",
            name="fk_assessor_authorization_profile_company",
        ),
        CheckConstraint(
            "(competency_id IS NOT NULL) OR (profile_id IS NOT NULL)",
            name="ck_assessor_authorization_scope",
        ),
        CheckConstraint(
            "authorization_status IN ('Unmapped', 'Pending Review', 'Approved', 'Rejected')",
            name="ck_assessor_authorization_status",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from",
            name="ck_assessor_authorization_dates",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"), nullable=False, index=True
    )
    framework_version_id: Mapped[int] = mapped_column(
        ForeignKey("competency_framework_versions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assessor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True, index=True
    )
    assessor_name_source: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    competency_id: Mapped[int | None] = mapped_column(
        ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    profile_name: Mapped[str | None] = mapped_column(
        String(150), nullable=True
    )
    profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("competency_profiles.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    maximum_level_id: Mapped[int | None] = mapped_column(
        ForeignKey("competency_levels.id", ondelete="RESTRICT"),
        nullable=True,
    )
    authorization_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="Unmapped"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_sheet: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CompetencyAssessmentTopicEvidence(Base):
    __tablename__ = "competency_assessment_topic_evidence"

    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "topic_id",
            name="uq_assessment_topic_evidence",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("skill_assessments.assessment_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    topic_id: Mapped[int] = mapped_column(
        ForeignKey("competency_topics.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    mentoring_or_lectures: Mapped[str | None] = mapped_column(Text, nullable=True)
    manager_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)

    assessment: Mapped["SkillAssessment"] = relationship(
        "SkillAssessment",
        back_populates="topic_evidence",
    )


class ClientImportStagingRow(Base):
    __tablename__ = "client_import_staging_rows"

    __table_args__ = (
        UniqueConstraint(
            "import_batch_id",
            "worksheet",
            "row_number",
            name="uq_import_staging_batch_sheet_row",
        ),
        UniqueConstraint(
            "company_id",
            "entity_type",
            "source_fingerprint",
            name="uq_import_staging_source_fingerprint",
        ),
        CheckConstraint("row_number > 0", name="ck_import_staging_row_positive"),
        CheckConstraint(
            "review_status IN ('Pending', 'Corrected', 'Accepted', 'Rejected')",
            name="ck_import_staging_review_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.company_id"), nullable=False, index=True
    )
    import_batch_id: Mapped[int] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    worksheet: Mapped[str] = mapped_column(String(150), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    normalized_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    validation_issues: Mapped[list | None] = mapped_column(JSON, nullable=True)
    row_classification: Mapped[str] = mapped_column(
        String(30), nullable=False, default="Needs Review"
    )
    review_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="Pending"
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.user_id"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

