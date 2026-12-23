"""Enterprise WMS screens: pallet lot/abc/freeze fields + ASN, Orders, StockMovements, AGV robots."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_enterprise_wms_screens"
down_revision = "0001_stage1_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "pallets" in existing:
        pallet_cols = {c["name"] for c in inspector.get_columns("pallets")}
        if "lot_number" not in pallet_cols:
            op.add_column(
                "pallets",
                sa.Column("lot_number", sa.String(length=32), nullable=False, server_default="LOT-2026-A"),
            )
        if "expiry_date" not in pallet_cols:
            op.add_column("pallets", sa.Column("expiry_date", sa.String(length=16), nullable=True))
        if "abc_class" not in pallet_cols:
            op.add_column(
                "pallets",
                sa.Column("abc_class", sa.String(length=4), nullable=False, server_default="B"),
            )
        if "frozen" not in pallet_cols:
            op.add_column(
                "pallets",
                sa.Column("frozen", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            )

    if "asn_notices" not in existing:
        op.create_table(
            "asn_notices",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False, unique=True),
            sa.Column("supplier", sa.String(length=96), nullable=False),
            sa.Column("sku", sa.String(length=32), nullable=False),
            sa.Column("sku_name", sa.String(length=96), nullable=False),
            sa.Column("expected_qty", sa.Integer(), nullable=False, server_default="20"),
            sa.Column("received_qty", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="expected"),
            sa.Column("dock_id", sa.Integer(), nullable=True),
            sa.Column("pallet_id", sa.Integer(), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_asn_notices_warehouse_id", "asn_notices", ["warehouse_id"])

    if "outbound_orders" not in existing:
        op.create_table(
            "outbound_orders",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False, unique=True),
            sa.Column("customer", sa.String(length=96), nullable=False),
            sa.Column("priority", sa.String(length=16), nullable=False, server_default="normal"),
            sa.Column("sku", sa.String(length=32), nullable=False),
            sa.Column("sku_name", sa.String(length=96), nullable=False),
            sa.Column("qty", sa.Integer(), nullable=False, server_default="6"),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="new"),
            sa.Column("pallet_id", sa.Integer(), nullable=True),
            sa.Column("source_cell_code", sa.String(length=24), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_outbound_orders_warehouse_id", "outbound_orders", ["warehouse_id"])

    if "stock_movements" not in existing:
        op.create_table(
            "stock_movements",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("movement_type", sa.String(length=24), nullable=False),
            sa.Column("pallet_code", sa.String(length=32), nullable=False),
            sa.Column("sku", sa.String(length=32), nullable=False),
            sa.Column("qty_delta", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("from_location", sa.String(length=32), nullable=False),
            sa.Column("to_location", sa.String(length=32), nullable=False),
            sa.Column("ref_code", sa.String(length=32), nullable=False, server_default="-"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_stock_movements_warehouse_id", "stock_movements", ["warehouse_id"])
        op.create_index("ix_stock_movements_movement_type", "stock_movements", ["movement_type"])

    if "agv_robots" not in existing:
        op.create_table(
            "agv_robots",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("code", sa.String(length=16), nullable=False, unique=True),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="idle"),
            sa.Column("battery_pct", sa.Integer(), nullable=False, server_default="92"),
            sa.Column("current_task", sa.String(length=64), nullable=False, server_default="Патрулирование"),
            sa.Column("x", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("z", sa.Float(), nullable=False, server_default="10.0"),
            sa.Column("target_x", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("target_z", sa.Float(), nullable=False, server_default="10.0"),
            sa.Column("tasks_completed", sa.Integer(), nullable=False, server_default="0"),
        )
        op.create_index("ix_agv_robots_warehouse_id", "agv_robots", ["warehouse_id"])


def downgrade() -> None:
    op.drop_table("agv_robots")
    op.drop_table("stock_movements")
    op.drop_table("outbound_orders")
    op.drop_table("asn_notices")
