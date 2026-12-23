"""Business Core 2.2: warehouse_zones, temp regimes, weight limits, and FEFO."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_zones_fefo_layout"
down_revision = "0003_auth_rbac_tenants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "warehouse_zones" not in existing:
        op.create_table(
            "warehouse_zones",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("code", sa.String(length=8), nullable=False, unique=True),
            sa.Column("name", sa.String(length=96), nullable=False),
            sa.Column("temp_regime", sa.String(length=16), nullable=False, server_default="dry"),
            sa.Column("max_weight_kg", sa.Float(), nullable=False, server_default="1000.0"),
            sa.Column("color_hex", sa.String(length=16), nullable=False, server_default="#3b82f6"),
        )
        op.create_index("ix_warehouse_zones_warehouse_id", "warehouse_zones", ["warehouse_id"])

    if "storage_cells" in existing:
        cols = {c["name"] for c in inspector.get_columns("storage_cells")}
        if "max_weight_kg" not in cols:
            op.add_column("storage_cells", sa.Column("max_weight_kg", sa.Float(), nullable=False, server_default="1000.0"))

    for tbl in ("pallets", "asn_notices"):
        if tbl in existing:
            cols = {c["name"] for c in inspector.get_columns(tbl)}
            if "storage_regime" not in cols:
                op.add_column(tbl, sa.Column("storage_regime", sa.String(length=16), nullable=False, server_default="dry"))
            if "weight_kg" not in cols:
                op.add_column(tbl, sa.Column("weight_kg", sa.Float(), nullable=False, server_default="350.0"))


def downgrade() -> None:
    op.drop_column("asn_notices", "weight_kg")
    op.drop_column("asn_notices", "storage_regime")
    op.drop_column("pallets", "weight_kg")
    op.drop_column("pallets", "storage_regime")
    op.drop_column("storage_cells", "max_weight_kg")
    op.drop_table("warehouse_zones")
