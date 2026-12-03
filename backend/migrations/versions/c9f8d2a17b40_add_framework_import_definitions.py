"""Add competency-specific level definitions and profile requirements."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9f8d2a17b40"
down_revision: Union[str, Sequence[str], None] = "b6c48371fd2a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "competency_level_definitions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "competency_id",
            sa.Integer(),
            sa.ForeignKey("framework_competencies.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "level_id",
            sa.Integer(),
            sa.ForeignKey("competency_levels.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("definition", sa.Text(), nullable=True),
        sa.Column(
            "definition_complete",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("source_sheet", sa.String(150), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column("source_column", sa.String(50), nullable=True),
        sa.Column("source_value", sa.JSON(), nullable=True),
        sa.UniqueConstraint(
            "competency_id",
            "level_id",
            name="uq_competency_level_definition",
        ),
    )
    op.create_index(
        "ix_competency_level_definitions_competency_id",
        "competency_level_definitions",
        ["competency_id"],
    )
    op.create_index(
        "ix_competency_level_definitions_level_id",
        "competency_level_definitions",
        ["level_id"],
    )

    op.create_table(
        "competency_profile_requirements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id"),
            nullable=False,
        ),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("competency_id", sa.Integer(), nullable=False),
        sa.Column(
            "minimum_level_id",
            sa.Integer(),
            sa.ForeignKey("competency_levels.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("source_sheet", sa.String(150), nullable=True),
        sa.Column("source_row", sa.Integer(), nullable=True),
        sa.Column("source_value", sa.JSON(), nullable=True),
        sa.Column(
            "is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.UniqueConstraint(
            "profile_id",
            "competency_id",
            name="uq_profile_competency_requirement",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id", "company_id"],
            ["competency_profiles.id", "competency_profiles.company_id"],
            ondelete="RESTRICT",
            name="fk_profile_requirement_profile_company",
        ),
        sa.ForeignKeyConstraint(
            ["competency_id", "company_id"],
            [
                "framework_competencies.id",
                "framework_competencies.company_id",
            ],
            ondelete="RESTRICT",
            name="fk_profile_requirement_competency_company",
        ),
    )
    op.create_index(
        "ix_competency_profile_requirements_company_id",
        "competency_profile_requirements",
        ["company_id"],
    )
    op.create_index(
        "ix_competency_profile_requirements_profile_id",
        "competency_profile_requirements",
        ["profile_id"],
    )
    op.create_index(
        "ix_competency_profile_requirements_competency_id",
        "competency_profile_requirements",
        ["competency_id"],
    )

    op.add_column(
        "career_tracks",
        sa.Column("source_row", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("career_tracks", "source_row")
    op.drop_index(
        "ix_competency_profile_requirements_competency_id",
        table_name="competency_profile_requirements",
    )
    op.drop_index(
        "ix_competency_profile_requirements_profile_id",
        table_name="competency_profile_requirements",
    )
    op.drop_index(
        "ix_competency_profile_requirements_company_id",
        table_name="competency_profile_requirements",
    )
    op.drop_table("competency_profile_requirements")
    op.drop_index(
        "ix_competency_level_definitions_level_id",
        table_name="competency_level_definitions",
    )
    op.drop_index(
        "ix_competency_level_definitions_competency_id",
        table_name="competency_level_definitions",
    )
    op.drop_table("competency_level_definitions")
