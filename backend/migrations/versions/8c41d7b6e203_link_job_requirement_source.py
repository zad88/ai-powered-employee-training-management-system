"""Keep imported profile requirement provenance on job requirements."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8c41d7b6e203"
down_revision: Union[str, Sequence[str], None] = "df7a891c12e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("job_skills") as batch:
        batch.add_column(sa.Column("source_profile_requirement_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_job_skill_source_profile_requirement",
            "competency_profile_requirements",
            ["source_profile_requirement_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("job_skills") as batch:
        batch.drop_constraint("fk_job_skill_source_profile_requirement", type_="foreignkey")
        batch.drop_column("source_profile_requirement_id")
