"""Store an informational manager name from employee import sources."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a3e7d4b8c910"
down_revision: Union[str, Sequence[str], None] = "8c41d7b6e203"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    columns = sa.inspect(op.get_bind()).get_columns("employees")
    existing = next((column for column in columns if column["name"] == "reported_manager_name"), None)
    if existing is not None:
        if (
            not isinstance(existing["type"], sa.String)
            or existing["type"].length != 150
            or not existing["nullable"]
        ):
            raise RuntimeError("The existing reported_manager_name column has an incompatible definition.")
        return
    op.add_column(
        "employees",
        sa.Column("reported_manager_name", sa.String(150), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("employees", "reported_manager_name")
