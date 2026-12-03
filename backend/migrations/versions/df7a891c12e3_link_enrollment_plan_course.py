"""Link new enrollments to their approved plan courses."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "df7a891c12e3"
down_revision: Union[str, Sequence[str], None] = "c9f8d2a17b40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("enrollments") as batch:
        batch.add_column(sa.Column("plan_course_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_enrollments_plan_course",
            "plan_courses",
            ["plan_course_id"],
            ["plan_course_id"],
        )
        batch.create_index("ix_enrollments_plan_course_id", ["plan_course_id"])


def downgrade() -> None:
    with op.batch_alter_table("enrollments") as batch:
        batch.drop_index("ix_enrollments_plan_course_id")
        batch.drop_constraint("fk_enrollments_plan_course", type_="foreignkey")
        batch.drop_column("plan_course_id")
