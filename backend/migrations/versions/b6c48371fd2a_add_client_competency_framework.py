"""Add versioned company competency frameworks and import provenance."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b6c48371fd2a"
down_revision: Union[str, Sequence[str], None] = "93d4cda42f11"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_employee_id_company", "employees", ["id", "company_id"]
    )

    op.create_table(
        "competency_framework_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column("framework_name", sa.String(150), nullable=False),
        sa.Column("version_label", sa.String(50), nullable=False),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default="Draft"
        ),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("source_file_name", sa.String(255), nullable=True),
        sa.Column("source_sha256", sa.String(64), nullable=True),
        sa.Column("source_metadata", sa.JSON(), nullable=True),
        sa.Column("core_points_threshold", sa.Numeric(8, 2), nullable=True),
        sa.Column(
            "core_rule_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "experience_overlap_rule_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "promotion_rule_status",
            sa.String(30),
            nullable=False,
            server_default="Unconfirmed",
        ),
        sa.Column(
            "created_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.user_id"),
            nullable=True,
        ),
        sa.Column(
            "published_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.user_id"),
            nullable=True,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "company_id",
            "framework_name",
            "version_label",
            name="uq_competency_framework_company_version",
        ),
        sa.UniqueConstraint("id", "company_id", name="uq_framework_id_company"),
        sa.CheckConstraint(
            "status IN ('Draft', 'Published', 'Retired')",
            name="ck_competency_framework_status",
        ),
    )
    op.create_index(
        "ix_competency_framework_versions_company_id",
        "competency_framework_versions",
        ["company_id"],
    )

    op.create_table(
        "competency_scales",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "framework_version_id",
            sa.Integer(),
            sa.ForeignKey(
                "competency_framework_versions.id", ondelete="RESTRICT"
            ),
            nullable=False,
        ),
        sa.Column("scale_kind", sa.String(20), nullable=False),
        sa.Column("scale_name", sa.String(150), nullable=False),
        sa.UniqueConstraint(
            "framework_version_id",
            "scale_kind",
            name="uq_framework_scale_kind",
        ),
        sa.CheckConstraint(
            "scale_kind IN ('Technical', 'Soft')",
            name="ck_competency_scale_kind",
        ),
    )
    op.create_index(
        "ix_competency_scales_framework_version_id",
        "competency_scales",
        ["framework_version_id"],
    )

    op.create_table(
        "competency_levels",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "scale_id",
            sa.Integer(),
            sa.ForeignKey("competency_scales.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("level_code", sa.String(30), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column("points", sa.Numeric(8, 2), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("experience_months", sa.Integer(), nullable=True),
        sa.Column(
            "definition_complete",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("source_sheet", sa.String(150), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.UniqueConstraint(
            "scale_id", "level_code", name="uq_scale_level_code"
        ),
        sa.UniqueConstraint(
            "scale_id", "order_index", name="uq_scale_level_order"
        ),
        sa.CheckConstraint(
            "order_index >= 0", name="ck_level_order_nonnegative"
        ),
        sa.CheckConstraint(
            "experience_months IS NULL OR experience_months >= 0",
            name="ck_level_experience_nonnegative",
        ),
    )
    op.create_index("ix_competency_levels_scale_id", "competency_levels", ["scale_id"])

    op.create_table(
        "framework_competencies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column("framework_version_id", sa.Integer(), nullable=False),
        sa.Column(
            "scale_id",
            sa.Integer(),
            sa.ForeignKey("competency_scales.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "global_skill_id",
            sa.Integer(),
            sa.ForeignKey("skills.skill_id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("competency_name", sa.String(200), nullable=False),
        sa.Column("competency_kind", sa.String(20), nullable=False),
        sa.Column("category", sa.String(30), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("owner_source", sa.String(200), nullable=True),
        sa.Column(
            "owner_employee_id",
            sa.Integer(),
            sa.ForeignKey("employees.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "definition_status",
            sa.String(20),
            nullable=False,
            server_default="Needs Review",
        ),
        sa.Column("source_sheet", sa.String(150), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column("source_column", sa.String(50), nullable=True),
        sa.Column("source_value", sa.JSON(), nullable=True),
        sa.UniqueConstraint(
            "framework_version_id",
            "competency_name",
            "competency_kind",
            name="uq_framework_competency_name_kind",
        ),
        sa.UniqueConstraint("id", "company_id", name="uq_competency_id_company"),
        sa.ForeignKeyConstraint(
            ["framework_version_id", "company_id"],
            [
                "competency_framework_versions.id",
                "competency_framework_versions.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_competency_framework_company",
        ),
        sa.CheckConstraint(
            "competency_kind IN ('Technical', 'Soft')",
            name="ck_framework_competency_kind",
        ),
        sa.CheckConstraint(
            "(competency_kind = 'Technical' AND category IN ('Core', 'Specialized')) "
            "OR (competency_kind = 'Soft' AND category IS NULL)",
            name="ck_framework_competency_category",
        ),
        sa.CheckConstraint(
            "definition_status IN ('Complete', 'Incomplete', 'Needs Review')",
            name="ck_framework_competency_definition_status",
        ),
    )
    for column in ("company_id", "framework_version_id", "scale_id", "global_skill_id"):
        op.create_index(
            f"ix_framework_competencies_{column}",
            "framework_competencies",
            [column],
        )

    op.create_table(
        "competency_topics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "competency_id",
            sa.Integer(),
            sa.ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("topic_name", sa.String(250), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_sheet", sa.String(150), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column("source_entry_key", sa.String(128), nullable=False),
        sa.UniqueConstraint(
            "competency_id",
            "source_entry_key",
            name="uq_competency_topic_source_entry",
        ),
    )
    op.create_index(
        "ix_competency_topics_competency_id",
        "competency_topics",
        ["competency_id"],
    )

    op.create_table(
        "career_tracks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column("framework_version_id", sa.Integer(), nullable=False),
        sa.Column("track_name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("core_points_threshold", sa.Numeric(8, 2), nullable=True),
        sa.Column(
            "core_rule_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "experience_overlap_rule_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("rule_status", sa.String(30), nullable=False, server_default="Unconfirmed"),
        sa.Column("source_sheet", sa.String(150), nullable=True),
        sa.UniqueConstraint(
            "framework_version_id",
            "track_name",
            name="uq_framework_career_track_name",
        ),
        sa.UniqueConstraint("id", "company_id", name="uq_career_track_id_company"),
        sa.ForeignKeyConstraint(
            ["framework_version_id", "company_id"],
            [
                "competency_framework_versions.id",
                "competency_framework_versions.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_career_track_framework_company",
        ),
    )
    op.create_index("ix_career_tracks_company_id", "career_tracks", ["company_id"])
    op.create_index(
        "ix_career_tracks_framework_version_id",
        "career_tracks",
        ["framework_version_id"],
    )

    op.create_table(
        "competency_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column("framework_version_id", sa.Integer(), nullable=False),
        sa.Column("profile_name", sa.String(150), nullable=False),
        sa.UniqueConstraint(
            "framework_version_id",
            "profile_name",
            name="uq_framework_competency_profile_name",
        ),
        sa.UniqueConstraint("id", "company_id", name="uq_profile_id_company"),
        sa.ForeignKeyConstraint(
            ["framework_version_id", "company_id"],
            [
                "competency_framework_versions.id",
                "competency_framework_versions.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_competency_profile_framework_company",
        ),
    )
    op.create_index(
        "ix_competency_profiles_company_id", "competency_profiles", ["company_id"]
    )
    op.create_index(
        "ix_competency_profiles_framework_version_id",
        "competency_profiles",
        ["framework_version_id"],
    )

    op.create_table(
        "competency_profile_competencies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("competency_id", sa.Integer(), nullable=False),
        sa.UniqueConstraint(
            "profile_id",
            "competency_id",
            name="uq_competency_profile_member",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id", "company_id"],
            ["competency_profiles.id", "competency_profiles.company_id"],
            ondelete="RESTRICT",
            name="fk_profile_competency_profile_company",
        ),
        sa.ForeignKeyConstraint(
            ["competency_id", "company_id"],
            [
                "framework_competencies.id",
                "framework_competencies.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_profile_competency_competency_company",
        ),
    )
    op.create_index(
        "ix_competency_profile_competencies_company_id",
        "competency_profile_competencies",
        ["company_id"],
    )
    op.create_index(
        "ix_competency_profile_competencies_profile_id",
        "competency_profile_competencies",
        ["profile_id"],
    )
    op.create_index(
        "ix_competency_profile_competencies_competency_id",
        "competency_profile_competencies",
        ["competency_id"],
    )

    op.create_table(
        "career_track_requirements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("competency_id", sa.Integer(), nullable=False),
        sa.Column(
            "minimum_level_id",
            sa.Integer(),
            sa.ForeignKey("competency_levels.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("source_sheet", sa.String(150), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint(
            "track_id",
            "competency_id",
            name="uq_career_track_competency",
        ),
        sa.ForeignKeyConstraint(
            ["track_id", "company_id"],
            ["career_tracks.id", "career_tracks.company_id"],
            ondelete="RESTRICT",
            name="fk_track_requirement_track_company",
        ),
        sa.ForeignKeyConstraint(
            ["competency_id", "company_id"],
            [
                "framework_competencies.id",
                "framework_competencies.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_track_requirement_competency_company",
        ),
    )
    op.create_index(
        "ix_career_track_requirements_company_id",
        "career_track_requirements",
        ["company_id"],
    )
    op.create_index(
        "ix_career_track_requirements_track_id",
        "career_track_requirements",
        ["track_id"],
    )
    op.create_index(
        "ix_career_track_requirements_competency_id",
        "career_track_requirements",
        ["competency_id"],
    )

    op.create_table(
        "employee_career_tracks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column("employee_id", sa.Integer(), nullable=False),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="Active"),
        sa.ForeignKeyConstraint(
            ["employee_id", "company_id"],
            ["employees.id", "employees.company_id"],
            ondelete="RESTRICT",
            name="fk_employee_career_track_employee_company",
        ),
        sa.ForeignKeyConstraint(
            ["track_id", "company_id"],
            ["career_tracks.id", "career_tracks.company_id"],
            ondelete="RESTRICT",
            name="fk_employee_career_track_track_company",
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from",
            name="ck_employee_career_track_dates",
        ),
    )
    op.create_index(
        "ix_employee_career_tracks_company_id",
        "employee_career_tracks",
        ["company_id"],
    )
    op.create_index(
        "ix_employee_career_tracks_employee_id",
        "employee_career_tracks",
        ["employee_id"],
    )
    op.create_index(
        "ix_employee_career_tracks_track_id",
        "employee_career_tracks",
        ["track_id"],
    )

    op.create_table(
        "assessor_authorizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column("framework_version_id", sa.Integer(), nullable=False),
        sa.Column(
            "assessor_user_id",
            sa.Integer(),
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("assessor_name_source", sa.String(200), nullable=False),
        sa.Column("competency_id", sa.Integer(), nullable=True),
        sa.Column("profile_name", sa.String(150), nullable=True),
        sa.Column("profile_id", sa.Integer(), nullable=True),
        sa.Column(
            "maximum_level_id",
            sa.Integer(),
            sa.ForeignKey("competency_levels.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "authorization_status",
            sa.String(20),
            nullable=False,
            server_default="Unmapped",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("source_sheet", sa.String(150), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column(
            "reviewed_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.user_id"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["framework_version_id", "company_id"],
            [
                "competency_framework_versions.id",
                "competency_framework_versions.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_assessor_authorization_framework_company",
        ),
        sa.ForeignKeyConstraint(
            ["competency_id", "company_id"],
            [
                "framework_competencies.id",
                "framework_competencies.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_assessor_authorization_competency_company",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id", "company_id"],
            ["competency_profiles.id", "competency_profiles.company_id"],
            ondelete="RESTRICT",
            name="fk_assessor_authorization_profile_company",
        ),
        sa.CheckConstraint(
            "competency_id IS NOT NULL OR profile_id IS NOT NULL",
            name="ck_assessor_authorization_scope",
        ),
        sa.CheckConstraint(
            "authorization_status IN ('Unmapped', 'Pending Review', 'Approved', 'Rejected')",
            name="ck_assessor_authorization_status",
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from",
            name="ck_assessor_authorization_dates",
        ),
    )
    for column in (
        "company_id",
        "framework_version_id",
        "assessor_user_id",
        "competency_id",
        "profile_id",
    ):
        op.create_index(
            f"ix_assessor_authorizations_{column}",
            "assessor_authorizations",
            [column],
        )

    op.create_table(
        "competency_assessment_topic_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "assessment_id",
            sa.Integer(),
            sa.ForeignKey("skill_assessments.assessment_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "topic_id",
            sa.Integer(),
            sa.ForeignKey("competency_topics.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("mentoring_or_lectures", sa.Text(), nullable=True),
        sa.Column("manager_feedback", sa.Text(), nullable=True),
        sa.UniqueConstraint(
            "assessment_id",
            "topic_id",
            name="uq_assessment_topic_evidence",
        ),
    )
    op.create_index(
        "ix_competency_assessment_topic_evidence_assessment_id",
        "competency_assessment_topic_evidence",
        ["assessment_id"],
    )
    op.create_index(
        "ix_competency_assessment_topic_evidence_topic_id",
        "competency_assessment_topic_evidence",
        ["topic_id"],
    )

    op.create_table(
        "client_import_staging_rows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column(
            "import_batch_id",
            sa.Integer(),
            sa.ForeignKey("import_batches.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("entity_type", sa.String(50), nullable=False),
        sa.Column("worksheet", sa.String(150), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("source_fingerprint", sa.String(64), nullable=False),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.Column("normalized_payload", sa.JSON(), nullable=True),
        sa.Column("validation_issues", sa.JSON(), nullable=True),
        sa.Column(
            "row_classification",
            sa.String(30),
            nullable=False,
            server_default="Needs Review",
        ),
        sa.Column(
            "review_status", sa.String(20), nullable=False, server_default="Pending"
        ),
        sa.Column(
            "reviewed_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.user_id"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "import_batch_id",
            "worksheet",
            "row_number",
            name="uq_import_staging_batch_sheet_row",
        ),
        sa.UniqueConstraint(
            "company_id",
            "entity_type",
            "source_fingerprint",
            name="uq_import_staging_source_fingerprint",
        ),
        sa.CheckConstraint(
            "row_number > 0", name="ck_import_staging_row_positive"
        ),
        sa.CheckConstraint(
            "review_status IN ('Pending', 'Corrected', 'Accepted', 'Rejected')",
            name="ck_import_staging_review_status",
        ),
    )
    for column in ("company_id", "import_batch_id"):
        op.create_index(
            f"ix_client_import_staging_rows_{column}",
            "client_import_staging_rows",
            [column],
        )

    op.create_table(
        "course_certificates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column(
            "enrollment_id",
            sa.Integer(),
            sa.ForeignKey("enrollments.enrollment_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("certificate_number", sa.String(150), nullable=True),
        sa.Column("certificate_uri", sa.Text(), nullable=True),
        sa.Column("issued_at", sa.DateTime(), nullable=False),
        sa.Column(
            "issued_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.user_id"),
            nullable=True,
        ),
        sa.UniqueConstraint("enrollment_id", name="uq_course_certificate_enrollment"),
    )
    op.create_index(
        "ix_course_certificates_company_id", "course_certificates", ["company_id"]
    )
    op.create_index(
        "ix_course_certificates_enrollment_id",
        "course_certificates",
        ["enrollment_id"],
    )

    op.add_column(
        "import_batches", sa.Column("source_sha256", sa.String(64), nullable=True)
    )
    op.add_column(
        "import_batches", sa.Column("source_metadata", sa.JSON(), nullable=True)
    )

    op.add_column("courses", sa.Column("source_key", sa.String(128), nullable=True))
    op.add_column(
        "courses", sa.Column("source_workbook", sa.String(255), nullable=True)
    )
    op.add_column(
        "courses", sa.Column("source_worksheet", sa.String(150), nullable=True)
    )
    op.add_column("courses", sa.Column("source_row", sa.Integer(), nullable=True))
    op.add_column("courses", sa.Column("trainer_names", sa.Text(), nullable=True))
    op.create_unique_constraint(
        "uq_company_course_source_key", "courses", ["company_id", "source_key"]
    )

    op.alter_column("job_skills", "skill_id", existing_type=sa.Integer(), nullable=True)
    op.alter_column(
        "job_skills",
        "required_proficiency",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.add_column(
        "job_skills", sa.Column("competency_id", sa.Integer(), nullable=True)
    )
    op.add_column(
        "job_skills", sa.Column("required_level_id", sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        "fk_job_skills_competency_id_framework_competencies",
        "job_skills",
        "framework_competencies",
        ["competency_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_job_skill_competency_company",
        "job_skills",
        "framework_competencies",
        ["competency_id", "company_id"],
        ["id", "company_id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_job_skills_required_level_id_competency_levels",
        "job_skills",
        "competency_levels",
        ["required_level_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_job_skills_competency_id", "job_skills", ["competency_id"])
    op.create_check_constraint(
        "ck_job_skill_legacy_or_framework",
        "job_skills",
        "(skill_id IS NOT NULL AND required_proficiency IS NOT NULL "
        "AND competency_id IS NULL AND required_level_id IS NULL) OR "
        "(skill_id IS NULL AND required_proficiency IS NULL "
        "AND competency_id IS NOT NULL AND required_level_id IS NOT NULL)",
    )

    op.alter_column(
        "skill_assessments", "skill_id", existing_type=sa.Integer(), nullable=True
    )
    op.alter_column(
        "skill_assessments",
        "proficiency_level",
        existing_type=sa.Integer(),
        nullable=True,
    )
    for column in (
        "competency_id",
        "self_assessed_level_id",
        "manager_assessed_level_id",
        "assessor_evaluation_level_id",
        "confirmed_level_id",
        "nominated_assessor_user_id",
    ):
        op.add_column(
            "skill_assessments", sa.Column(column, sa.Integer(), nullable=True)
        )
    op.add_column(
        "skill_assessments",
        sa.Column("manager_feedback", sa.Text(), nullable=True),
    )
    op.add_column(
        "skill_assessments",
        sa.Column("mentoring_or_lectures", sa.Text(), nullable=True),
    )
    op.add_column(
        "skill_assessments",
        sa.Column("review_comments", sa.Text(), nullable=True),
    )
    op.create_foreign_key(
        "fk_skill_assessments_competency_id_framework_competencies",
        "skill_assessments",
        "framework_competencies",
        ["competency_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_assessment_competency_company",
        "skill_assessments",
        "framework_competencies",
        ["competency_id", "company_id"],
        ["id", "company_id"],
        ondelete="RESTRICT",
    )
    for column in (
        "self_assessed_level_id",
        "manager_assessed_level_id",
        "assessor_evaluation_level_id",
        "confirmed_level_id",
    ):
        op.create_foreign_key(
            f"fk_sa_{column.removesuffix('_level_id')}",
            "skill_assessments",
            "competency_levels",
            [column],
            ["id"],
            ondelete="RESTRICT",
        )
    op.create_foreign_key(
        "fk_skill_assessments_nominated_assessor_user_id_users",
        "skill_assessments",
        "users",
        ["nominated_assessor_user_id"],
        ["user_id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_skill_assessments_competency_id",
        "skill_assessments",
        ["competency_id"],
    )
    op.create_check_constraint(
        "ck_assessment_legacy_or_framework",
        "skill_assessments",
        "(skill_id IS NOT NULL AND proficiency_level IS NOT NULL "
        "AND competency_id IS NULL) OR "
        "(skill_id IS NULL AND proficiency_level IS NULL "
        "AND competency_id IS NOT NULL AND "
        "(self_assessed_level_id IS NOT NULL OR "
        "manager_assessed_level_id IS NOT NULL OR "
        "assessor_evaluation_level_id IS NOT NULL OR "
        "confirmed_level_id IS NOT NULL))",
    )

    op.alter_column("course_skills", "skill_id", existing_type=sa.Integer(), nullable=True)
    op.add_column(
        "course_skills", sa.Column("competency_id", sa.Integer(), nullable=True)
    )
    op.add_column(
        "course_skills",
        sa.Column("competency_level_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "course_skills",
        sa.Column(
            "mapping_origin",
            sa.String(30),
            nullable=False,
            server_default="Manual",
        ),
    )
    op.add_column(
        "course_skills", sa.Column("mapping_notes", sa.String(2000), nullable=True)
    )
    op.create_foreign_key(
        "fk_course_skills_competency_level_id_competency_levels",
        "course_skills",
        "competency_levels",
        ["competency_level_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_course_skills_competency_id_framework_competencies",
        "course_skills",
        "framework_competencies",
        ["competency_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_course_skill_competency_company",
        "course_skills",
        "framework_competencies",
        ["competency_id", "company_id"],
        ["id", "company_id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_course_skills_competency_id", "course_skills", ["competency_id"]
    )
    op.create_check_constraint(
        "ck_course_skill_legacy_or_framework",
        "course_skills",
        "(skill_id IS NOT NULL AND competency_id IS NULL) OR "
        "(skill_id IS NULL AND competency_id IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_course_skill_legacy_level",
        "course_skills",
        "skill_id IS NULL OR competency_level_id IS NULL",
    )
    op.create_check_constraint(
        "ck_course_skill_mapping_origin",
        "course_skills",
        "mapping_origin IN ('Manual', 'AI Suggested', 'Imported')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_course_skill_mapping_origin", "course_skills", type_="check"
    )
    op.drop_constraint(
        "ck_course_skill_legacy_level", "course_skills", type_="check"
    )
    op.drop_constraint(
        "ck_course_skill_legacy_or_framework", "course_skills", type_="check"
    )
    op.drop_index("ix_course_skills_competency_id", table_name="course_skills")
    op.drop_constraint(
        "fk_course_skills_competency_level_id_competency_levels",
        "course_skills",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_course_skill_competency_company", "course_skills", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_course_skills_competency_id_framework_competencies",
        "course_skills",
        type_="foreignkey",
    )
    op.drop_column("course_skills", "mapping_notes")
    op.drop_column("course_skills", "mapping_origin")
    op.drop_column("course_skills", "competency_level_id")
    op.drop_column("course_skills", "competency_id")
    op.alter_column(
        "course_skills", "skill_id", existing_type=sa.Integer(), nullable=False
    )

    op.drop_constraint(
        "ck_assessment_legacy_or_framework", "skill_assessments", type_="check"
    )
    op.drop_index(
        "ix_skill_assessments_competency_id", table_name="skill_assessments"
    )
    op.drop_constraint(
        "fk_skill_assessments_nominated_assessor_user_id_users",
        "skill_assessments",
        type_="foreignkey",
    )
    for column in (
        "confirmed_level_id",
        "assessor_evaluation_level_id",
        "manager_assessed_level_id",
        "self_assessed_level_id",
    ):
        op.drop_constraint(
            f"fk_sa_{column.removesuffix('_level_id')}",
            "skill_assessments",
            type_="foreignkey",
        )
    op.drop_constraint(
        "fk_assessment_competency_company",
        "skill_assessments",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_skill_assessments_competency_id_framework_competencies",
        "skill_assessments",
        type_="foreignkey",
    )
    op.drop_column("skill_assessments", "mentoring_or_lectures")
    op.drop_column("skill_assessments", "review_comments")
    op.drop_column("skill_assessments", "manager_feedback")
    for column in (
        "nominated_assessor_user_id",
        "confirmed_level_id",
        "assessor_evaluation_level_id",
        "manager_assessed_level_id",
        "self_assessed_level_id",
        "competency_id",
    ):
        op.drop_column("skill_assessments", column)
    op.alter_column(
        "skill_assessments", "proficiency_level", existing_type=sa.Integer(), nullable=False
    )
    op.alter_column(
        "skill_assessments", "skill_id", existing_type=sa.Integer(), nullable=False
    )

    op.drop_constraint(
        "ck_job_skill_legacy_or_framework", "job_skills", type_="check"
    )
    op.drop_index("ix_job_skills_competency_id", table_name="job_skills")
    op.drop_constraint(
        "fk_job_skills_required_level_id_competency_levels",
        "job_skills",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_job_skill_competency_company", "job_skills", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_job_skills_competency_id_framework_competencies",
        "job_skills",
        type_="foreignkey",
    )
    op.drop_column("job_skills", "required_level_id")
    op.drop_column("job_skills", "competency_id")
    op.alter_column(
        "job_skills", "required_proficiency", existing_type=sa.Integer(), nullable=False
    )
    op.alter_column("job_skills", "skill_id", existing_type=sa.Integer(), nullable=False)

    op.drop_constraint(
        "uq_company_course_source_key", "courses", type_="unique"
    )
    for column in (
        "trainer_names",
        "source_row",
        "source_worksheet",
        "source_workbook",
        "source_key",
    ):
        op.drop_column("courses", column)
    op.drop_column("import_batches", "source_metadata")
    op.drop_column("import_batches", "source_sha256")

    op.drop_index("ix_course_certificates_enrollment_id", table_name="course_certificates")
    op.drop_index("ix_course_certificates_company_id", table_name="course_certificates")
    op.drop_table("course_certificates")
    op.drop_index(
        "ix_client_import_staging_rows_import_batch_id",
        table_name="client_import_staging_rows",
    )
    op.drop_index(
        "ix_client_import_staging_rows_company_id",
        table_name="client_import_staging_rows",
    )
    op.drop_table("client_import_staging_rows")
    op.drop_index(
        "ix_competency_assessment_topic_evidence_topic_id",
        table_name="competency_assessment_topic_evidence",
    )
    op.drop_index(
        "ix_competency_assessment_topic_evidence_assessment_id",
        table_name="competency_assessment_topic_evidence",
    )
    op.drop_table("competency_assessment_topic_evidence")
    for index_name in (
        "ix_assessor_authorizations_profile_id",
        "ix_assessor_authorizations_competency_id",
        "ix_assessor_authorizations_assessor_user_id",
        "ix_assessor_authorizations_framework_version_id",
        "ix_assessor_authorizations_company_id",
    ):
        op.drop_index(index_name, table_name="assessor_authorizations")
    op.drop_table("assessor_authorizations")
    for index_name in (
        "ix_employee_career_tracks_track_id",
        "ix_employee_career_tracks_employee_id",
        "ix_employee_career_tracks_company_id",
    ):
        op.drop_index(index_name, table_name="employee_career_tracks")
    op.drop_table("employee_career_tracks")
    for index_name in (
        "ix_career_track_requirements_competency_id",
        "ix_career_track_requirements_track_id",
        "ix_career_track_requirements_company_id",
    ):
        op.drop_index(index_name, table_name="career_track_requirements")
    op.drop_table("career_track_requirements")
    for index_name in (
        "ix_competency_profile_competencies_competency_id",
        "ix_competency_profile_competencies_profile_id",
        "ix_competency_profile_competencies_company_id",
    ):
        op.drop_index(index_name, table_name="competency_profile_competencies")
    op.drop_table("competency_profile_competencies")
    for index_name in (
        "ix_competency_profiles_framework_version_id",
        "ix_competency_profiles_company_id",
    ):
        op.drop_index(index_name, table_name="competency_profiles")
    op.drop_table("competency_profiles")
    for index_name in (
        "ix_career_tracks_framework_version_id",
        "ix_career_tracks_company_id",
    ):
        op.drop_index(index_name, table_name="career_tracks")
    op.drop_table("career_tracks")
    op.drop_index("ix_competency_topics_competency_id", table_name="competency_topics")
    op.drop_table("competency_topics")
    for column in ("global_skill_id", "scale_id", "framework_version_id", "company_id"):
        op.drop_index(f"ix_framework_competencies_{column}", table_name="framework_competencies")
    op.drop_table("framework_competencies")
    op.drop_index("ix_competency_levels_scale_id", table_name="competency_levels")
    op.drop_table("competency_levels")
    op.drop_index(
        "ix_competency_scales_framework_version_id", table_name="competency_scales"
    )
    op.drop_table("competency_scales")
    op.drop_index(
        "ix_competency_framework_versions_company_id",
        table_name="competency_framework_versions",
    )
    op.drop_table("competency_framework_versions")

    op.drop_constraint("uq_employee_id_company", "employees", type_="unique")
