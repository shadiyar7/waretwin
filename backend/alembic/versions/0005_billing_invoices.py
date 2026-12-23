"""Business Core 2.3: 3PL billing invoices."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_billing_invoices"
down_revision = "0004_zones_fefo_layout"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "billing_invoices" not in existing:
        op.create_table(
            "billing_invoices",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("invoice_number", sa.String(length=32), nullable=False),
            sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id"), nullable=False),
            sa.Column("period_days", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("pallet_days", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("operations_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("storage_amount", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("handling_amount", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("total_amount", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("currency", sa.String(length=8), nullable=False, server_default="KZT"),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="issued"),
            sa.Column("created_by", sa.String(length=64), nullable=False, server_default="admin"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_billing_invoices_invoice_number", "billing_invoices", ["invoice_number"], unique=True)
        op.create_index("ix_billing_invoices_tenant_id", "billing_invoices", ["tenant_id"])


def downgrade() -> None:
    op.drop_table("billing_invoices")
