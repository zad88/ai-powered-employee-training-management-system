"""Initialize a new database with legacy baseline tables, then run Alembic."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Create only the legacy companies/employees baseline tables if "
            "missing, then apply the complete Alembic migration chain."
        )
    )
    parser.add_argument(
        "--database-url",
        required=True,
        help="Explicit SQLAlchemy URL for the target database; never defaults to .env.",
    )
    args = parser.parse_args()
    if not args.database_url.strip():
        parser.error("--database-url cannot be empty.")

    os.environ["DATABASE_URL"] = args.database_url

    from alembic import command
    from alembic.config import Config
    import sqlalchemy as sa

    engine = sa.create_engine(args.database_url)
    try:
        baseline = sa.MetaData()
        sa.Table(
            "companies",
            baseline,
            sa.Column("company_id", sa.Integer(), primary_key=True),
            sa.Column("company_name", sa.String(150), nullable=False),
        )
        sa.Table(
            "employees",
            baseline,
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("employee_id", sa.String(100), nullable=False),
            sa.Column(
                "company_id",
                sa.Integer(),
                sa.ForeignKey("companies.company_id"),
                nullable=False,
            ),
            sa.Column("full_name", sa.String(150), nullable=False),
            sa.Column("email", sa.String(255), nullable=False),
            sa.Column("job_title", sa.String(150), nullable=False),
            sa.Column("department", sa.String(100), nullable=False),
            sa.Column("manager_id", sa.String(100), nullable=True),
            sa.Column("employment_status", sa.String(30), nullable=False),
            sa.Column("working_hours_per_week", sa.Numeric(5, 2), nullable=False),
            sa.Column("learning_hours_per_week", sa.Numeric(5, 2), nullable=False),
            sa.Column("years_of_experience", sa.Numeric(5, 2), nullable=False),
            sa.Column("hire_date", sa.Date(), nullable=False),
            sa.Column("job_level", sa.String(50), nullable=False),
            sa.Column("employment_type", sa.String(50), nullable=False),
            sa.Column("preferred_learning_mode", sa.String(30), nullable=True),
        )
        baseline.create_all(bind=engine, checkfirst=True)
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        command.upgrade(config, "head")
    finally:
        engine.dispose()
    print("Fresh database initialization and Alembic upgrade completed.")


if __name__ == "__main__":
    main()
