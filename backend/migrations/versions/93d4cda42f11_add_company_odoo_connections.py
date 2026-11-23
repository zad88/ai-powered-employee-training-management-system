"""Add company-scoped encrypted Odoo connection settings.

Revision ID: 93d4cda42f11
Revises: 82b71d3a9e40
"""
from alembic import op
import sqlalchemy as sa


revision = "93d4cda42f11"
down_revision = "82b71d3a9e40"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "odoo_connections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.company_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("base_url", sa.String(length=500), nullable=False),
        sa.Column("database", sa.String(length=255), nullable=False),
        sa.Column("username", sa.String(length=255), nullable=False),
        sa.Column("api_key_encrypted", sa.Text(), nullable=False),
        sa.Column("config_version", sa.String(length=36), nullable=False),
        sa.Column("source_namespace", sa.String(length=36), nullable=False),
        sa.Column("detected_version", sa.String(length=50), nullable=True),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_test_status", sa.String(length=20), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_status", sa.String(length=50), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.user_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "company_id",
            name="uq_odoo_connections_company",
        ),
    )


def downgrade():
    op.drop_table("odoo_connections")
