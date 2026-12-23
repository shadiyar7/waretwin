"""Phase 4: IoT temperature sensors, integration connectors, and ANPR gate logs."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_iot_integrations_replay"
down_revision = "0005_billing_invoices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "iot_sensors" not in existing:
        op.create_table(
            "iot_sensors",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("code", sa.String(length=32), nullable=False, unique=True),
            sa.Column("zone_code", sa.String(length=8), nullable=False),
            sa.Column("sensor_type", sa.String(length=24), nullable=False, server_default="temperature"),
            sa.Column("temperature_c", sa.Float(), nullable=False, server_default="20.0"),
            sa.Column("humidity_pct", sa.Float(), nullable=False, server_default="45.0"),
            sa.Column("min_temp_c", sa.Float(), nullable=False, server_default="15.0"),
            sa.Column("max_temp_c", sa.Float(), nullable=False, server_default="25.0"),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="ok"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_iot_sensors_warehouse_id", "iot_sensors", ["warehouse_id"])

    if "integration_connectors" not in existing:
        op.create_table(
            "integration_connectors",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(length=32), nullable=False, unique=True),
            sa.Column("name", sa.String(length=96), nullable=False),
            sa.Column("category", sa.String(length=24), nullable=False, server_default="erp"),
            sa.Column("endpoint_url", sa.String(length=256), nullable=False, server_default=""),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="connected"),
            sa.Column("events_synced", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_message", sa.String(length=256), nullable=False, server_default="Готов к синхронизации"),
        )

    if "gate_anpr_logs" not in existing:
        op.create_table(
            "gate_anpr_logs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False),
            sa.Column("plate", sa.String(length=32), nullable=False),
            sa.Column("carrier", sa.String(length=64), nullable=False, server_default="Unknown Carrier"),
            sa.Column("confidence_pct", sa.Float(), nullable=False, server_default="98.4"),
            sa.Column("direction", sa.String(length=16), nullable=False, server_default="in"),
            sa.Column("assigned_dock_code", sa.String(length=16), nullable=True),
            sa.Column("truck_code", sa.String(length=32), nullable=True),
            sa.Column("gate_opened", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_gate_anpr_logs_warehouse_id", "gate_anpr_logs", ["warehouse_id"])


def downgrade() -> None:
    op.drop_table("gate_anpr_logs")
    op.drop_table("integration_connectors")
    op.drop_table("iot_sensors")
