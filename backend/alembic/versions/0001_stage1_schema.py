"""Stage 1 schema: base WMS tables + outbox_events + idempotency_keys + audit event_id."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_stage1_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "warehouses" not in existing:
        op.create_table(
            "warehouses",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(length=32), nullable=False, unique=True),
            sa.Column("name", sa.String(length=128), nullable=False),
            sa.Column("width_m", sa.Float(), nullable=False, server_default="48.0"),
            sa.Column("depth_m", sa.Float(), nullable=False, server_default="32.0"),
            sa.Column("height_m", sa.Float(), nullable=False, server_default="10.0"),
        )

    if "trucks" not in existing:
        op.create_table(
            "trucks",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False, unique=True),
            sa.Column("carrier", sa.String(length=64), nullable=False),
            sa.Column("plate", sa.String(length=32), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="en_route"),
            sa.Column("dock_id", sa.Integer(), nullable=True),
            sa.Column("pallets_total", sa.Integer(), nullable=False, server_default="12"),
            sa.Column("pallets_done", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("eta_minutes", sa.Integer(), nullable=False, server_default="15"),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_trucks_warehouse_id", "trucks", ["warehouse_id"])

    if "docks" not in existing:
        op.create_table(
            "docks",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("code", sa.String(length=16), nullable=False, unique=True),
            sa.Column("bay_index", sa.Integer(), nullable=False),
            sa.Column("x", sa.Float(), nullable=False),
            sa.Column("z", sa.Float(), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="free"),
            sa.Column("truck_id", sa.Integer(), sa.ForeignKey("trucks.id", ondelete="SET NULL"), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        )
        op.create_index("ix_docks_warehouse_id", "docks", ["warehouse_id"])

    if "storage_cells" not in existing:
        op.create_table(
            "storage_cells",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("code", sa.String(length=24), nullable=False, unique=True),
            sa.Column("zone", sa.String(length=8), nullable=False),
            sa.Column("aisle", sa.Integer(), nullable=False),
            sa.Column("bay", sa.Integer(), nullable=False),
            sa.Column("level", sa.Integer(), nullable=False),
            sa.Column("x", sa.Float(), nullable=False),
            sa.Column("y", sa.Float(), nullable=False),
            sa.Column("z", sa.Float(), nullable=False),
            sa.Column("occupied", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        )
        op.create_index("ix_storage_cells_warehouse_id", "storage_cells", ["warehouse_id"])

    if "pallets" not in existing:
        op.create_table(
            "pallets",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False, unique=True),
            sa.Column("sku", sa.String(length=32), nullable=False),
            sa.Column("sku_name", sa.String(length=96), nullable=False),
            sa.Column("qty", sa.Integer(), nullable=False, server_default="24"),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="stored"),
            sa.Column("cell_id", sa.Integer(), sa.ForeignKey("storage_cells.id", ondelete="SET NULL"), unique=True, nullable=True),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_pallets_warehouse_id", "pallets", ["warehouse_id"])

    if "audit_events" not in existing:
        op.create_table(
            "audit_events",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("event_id", sa.String(length=64), nullable=True),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("entity_type", sa.String(length=32), nullable=False),
            sa.Column("entity_id", sa.Integer(), nullable=False),
            sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_audit_events_event_type", "audit_events", ["event_type"])
        op.create_index("ix_audit_events_event_id", "audit_events", ["event_id"], unique=True)
    else:
        cols = {c["name"] for c in inspector.get_columns("audit_events")}
        if "event_id" not in cols:
            op.add_column("audit_events", sa.Column("event_id", sa.String(length=64), nullable=True))
            op.create_index("ix_audit_events_event_id", "audit_events", ["event_id"], unique=True)

    if "outbox_events" not in existing:
        op.create_table(
            "outbox_events",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("event_id", sa.String(length=64), nullable=False),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("entity_type", sa.String(length=32), nullable=False),
            sa.Column("entity_id", sa.Integer(), nullable=False),
            sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
            sa.Column("patch", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_error", sa.String(length=512), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_outbox_events_event_id", "outbox_events", ["event_id"], unique=True)
        op.create_index("ix_outbox_events_status", "outbox_events", ["status"])
        op.create_index("ix_outbox_status_id", "outbox_events", ["status", "id"])

    if "idempotency_keys" not in existing:
        op.create_table(
            "idempotency_keys",
            sa.Column("key", sa.String(length=128), primary_key=True),
            sa.Column("method", sa.String(length=12), nullable=False),
            sa.Column("path", sa.String(length=256), nullable=False),
            sa.Column("status_code", sa.Integer(), nullable=False),
            sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )


def downgrade() -> None:
    op.drop_table("idempotency_keys")
    op.drop_table("outbox_events")
    op.drop_table("audit_events")
    op.drop_table("pallets")
    op.drop_table("storage_cells")
    op.drop_table("docks")
    op.drop_table("trucks")
    op.drop_table("warehouses")
