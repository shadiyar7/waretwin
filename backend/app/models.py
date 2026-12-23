from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    storage_rate_per_pallet_day: Mapped[float] = mapped_column(Float, nullable=False, default=450.0)
    handling_fee_per_op: Mapped[float] = mapped_column(Float, nullable=False, default=180.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="operator")
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    width_m: Mapped[float] = mapped_column(Float, nullable=False, default=48.0)
    depth_m: Mapped[float] = mapped_column(Float, nullable=False, default=32.0)
    height_m: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)


class WarehouseZone(Base):
    __tablename__ = "warehouse_zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(8), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(96), nullable=False)
    temp_regime: Mapped[str] = mapped_column(String(16), nullable=False, default="dry")
    max_weight_kg: Mapped[float] = mapped_column(Float, nullable=False, default=1000.0)
    color_hex: Mapped[str] = mapped_column(String(16), nullable=False, default="#3b82f6")


class Truck(Base):
    __tablename__ = "trucks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    carrier: Mapped[str] = mapped_column(String(64), nullable=False)
    plate: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="en_route")
    dock_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pallets_total: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    pallets_done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eta_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Dock(Base):
    __tablename__ = "docks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    bay_index: Mapped[int] = mapped_column(Integer, nullable=False)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    z: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="free")
    truck_id: Mapped[int | None] = mapped_column(ForeignKey("trucks.id", ondelete="SET NULL"), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class StorageCell(Base):
    __tablename__ = "storage_cells"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    zone: Mapped[str] = mapped_column(String(8), nullable=False)
    aisle: Mapped[int] = mapped_column(Integer, nullable=False)
    bay: Mapped[int] = mapped_column(Integer, nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    x: Mapped[float] = mapped_column(Float, nullable=False)
    y: Mapped[float] = mapped_column(Float, nullable=False)
    z: Mapped[float] = mapped_column(Float, nullable=False)
    max_weight_kg: Mapped[float] = mapped_column(Float, nullable=False, default=1000.0)
    occupied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Pallet(Base):
    __tablename__ = "pallets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    sku: Mapped[str] = mapped_column(String(32), nullable=False)
    sku_name: Mapped[str] = mapped_column(String(96), nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="stored")
    cell_id: Mapped[int | None] = mapped_column(ForeignKey("storage_cells.id", ondelete="SET NULL"), unique=True, nullable=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True, index=True)
    lot_number: Mapped[str] = mapped_column(String(32), nullable=False, default="LOT-2026-A")
    expiry_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    abc_class: Mapped[str] = mapped_column(String(4), nullable=False, default="B")
    storage_regime: Mapped[str] = mapped_column(String(16), nullable=False, default="dry")
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False, default=350.0)
    frozen: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AsnNotice(Base):
    __tablename__ = "asn_notices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    supplier: Mapped[str] = mapped_column(String(96), nullable=False)
    sku: Mapped[str] = mapped_column(String(32), nullable=False)
    sku_name: Mapped[str] = mapped_column(String(96), nullable=False)
    expected_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    received_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    storage_regime: Mapped[str] = mapped_column(String(16), nullable=False, default="dry")
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False, default=350.0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="expected")
    dock_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pallet_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OutboundOrder(Base):
    __tablename__ = "outbound_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    customer: Mapped[str] = mapped_column(String(96), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    sku: Mapped[str] = mapped_column(String(32), nullable=False)
    sku_name: Mapped[str] = mapped_column(String(96), nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="new")
    pallet_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_cell_code: Mapped[str | None] = mapped_column(String(24), nullable=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class StockMovement(Base):
    __tablename__ = "stock_movements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    pallet_code: Mapped[str] = mapped_column(String(32), nullable=False)
    sku: Mapped[str] = mapped_column(String(32), nullable=False)
    qty_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    from_location: Mapped[str] = mapped_column(String(32), nullable=False)
    to_location: Mapped[str] = mapped_column(String(32), nullable=False)
    ref_code: Mapped[str] = mapped_column(String(32), nullable=False, default="-")
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AgvRobot(Base):
    __tablename__ = "agv_robots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="idle")
    battery_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=92)
    current_task: Mapped[str] = mapped_column(String(64), nullable=False, default="Патрулирование")
    x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    z: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    target_x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    target_z: Mapped[float] = mapped_column(Float, nullable=False, default=10.0)
    tasks_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (Index("ix_outbox_status_id", "status", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    patch: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BillingInvoice(Base):
    __tablename__ = "billing_invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    period_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    pallet_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    operations_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    storage_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    handling_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="KZT")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="issued")
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_keys"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    method: Mapped[str] = mapped_column(String(12), nullable=False)
    path: Mapped[str] = mapped_column(String(256), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class IotSensor(Base):
    __tablename__ = "iot_sensors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    zone_code: Mapped[str] = mapped_column(String(8), nullable=False)
    sensor_type: Mapped[str] = mapped_column(String(24), nullable=False, default="temperature")
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    humidity_pct: Mapped[float] = mapped_column(Float, nullable=False, default=45.0)
    min_temp_c: Mapped[float] = mapped_column(Float, nullable=False, default=15.0)
    max_temp_c: Mapped[float] = mapped_column(Float, nullable=False, default=25.0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ok")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class IntegrationConnector(Base):
    __tablename__ = "integration_connectors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(96), nullable=False)
    category: Mapped[str] = mapped_column(String(24), nullable=False, default="erp")
    endpoint_url: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="connected")
    events_synced: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_message: Mapped[str] = mapped_column(String(256), nullable=False, default="Готов к синхронизации")


class GateAnprLog(Base):
    __tablename__ = "gate_anpr_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False, index=True)
    plate: Mapped[str] = mapped_column(String(32), nullable=False)
    carrier: Mapped[str] = mapped_column(String(64), nullable=False, default="Unknown Carrier")
    confidence_pct: Mapped[float] = mapped_column(Float, nullable=False, default=98.4)
    direction: Mapped[str] = mapped_column(String(16), nullable=False, default="in")
    assigned_dock_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    truck_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    gate_opened: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
