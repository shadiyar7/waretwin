"""Business Core 2.1: tenants, users (RBAC/JWT), tenant_id links, and actor_username audit trail."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_auth_rbac_tenants"
down_revision = "0002_enterprise_wms_screens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "tenants" not in existing:
        op.create_table(
            "tenants",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(length=32), nullable=False, unique=True),
            sa.Column("name", sa.String(length=128), nullable=False),
            sa.Column("storage_rate_per_pallet_day", sa.Float(), nullable=False, server_default="450.0"),
            sa.Column("handling_fee_per_op", sa.Float(), nullable=False, server_default="180.0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    if "users" not in existing:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("username", sa.String(length=64), nullable=False),
            sa.Column("full_name", sa.String(length=128), nullable=False),
            sa.Column("password_hash", sa.String(length=256), nullable=False),
            sa.Column("role", sa.String(length=24), nullable=False, server_default="operator"),
            sa.Column("tenant_id", sa.Integer(), sa.ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_users_username", "users", ["username"], unique=True)

    for tbl in ("pallets", "asn_notices", "outbound_orders", "stock_movements"):
        if tbl in existing:
            cols = {c["name"] for c in inspector.get_columns(tbl)}
            if "tenant_id" not in cols:
                op.add_column(tbl, sa.Column("tenant_id", sa.Integer(), nullable=True))
                op.create_foreign_key(f"fk_{tbl}_tenant_id", tbl, "tenants", ["tenant_id"], ["id"], ondelete="SET NULL")
                op.create_index(f"ix_{tbl}_tenant_id", tbl, ["tenant_id"])

    for tbl in ("audit_events", "outbox_events"):
        if tbl in existing:
            cols = {c["name"] for c in inspector.get_columns(tbl)}
            if "actor_username" not in cols:
                op.add_column(tbl, sa.Column("actor_username", sa.String(length=64), nullable=True))


def downgrade() -> None:
    for tbl in ("audit_events", "outbox_events"):
        op.drop_column(tbl, "actor_username")
    for tbl in ("stock_movements", "outbound_orders", "asn_notices", "pallets"):
        op.drop_index(f"ix_{tbl}_tenant_id", table_name=tbl)
        op.drop_constraint(f"fk_{tbl}_tenant_id", tbl, type_="foreignkey")
        op.drop_column(tbl, "tenant_id")
    op.drop_table("users")
    op.drop_table("tenants")
