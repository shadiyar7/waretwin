from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class TenantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    storage_rate_per_pallet_day: float
    handling_fee_per_op: float


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    role: str
    tenant_id: int | None = None
    is_active: bool


class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=3, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    full_name: str = Field(min_length=2, max_length=128)
    password: str = Field(min_length=4, max_length=128)
    role: Literal["admin", "manager", "dispatcher", "operator", "client"] = "operator"
    tenant_id: int | None = None


class WarehouseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    width_m: float
    depth_m: float
    height_m: float


class WarehouseZoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    code: str
    name: str
    temp_regime: str
    max_weight_kg: float
    color_hex: str


class ZoneUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=96)
    temp_regime: Literal["dry", "chilled", "frozen"] | None = None
    max_weight_kg: float | None = Field(default=None, ge=100, le=5000)


class RackCreateRequest(BaseModel):
    zone: str = Field(min_length=1, max_length=8)
    aisle: int = Field(default=1, ge=1, le=9)
    bay: int = Field(ge=1, le=9)
    x: float
    z: float


class DockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    code: str
    bay_index: int
    x: float
    z: float
    status: str
    truck_id: int | None
    version: int


class StorageCellOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    code: str
    zone: str
    aisle: int
    bay: int
    level: int
    x: float
    y: float
    z: float
    max_weight_kg: float = 1000.0
    occupied: bool


class PalletOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    code: str
    sku: str
    sku_name: str
    qty: int
    status: str
    cell_id: int | None
    tenant_id: int | None = None
    lot_number: str = "LOT-2026-A"
    expiry_date: str | None = None
    abc_class: str = "B"
    storage_regime: str = "dry"
    weight_kg: float = 350.0
    frozen: bool = False
    version: int
    updated_at: datetime


class TruckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    code: str
    carrier: str
    plate: str
    status: str
    dock_id: int | None
    pallets_total: int
    pallets_done: int
    eta_minutes: int
    version: int
    updated_at: datetime


class AsnNoticeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    code: str
    supplier: str
    sku: str
    sku_name: str
    expected_qty: int
    received_qty: int
    storage_regime: str = "dry"
    weight_kg: float = 350.0
    status: str
    dock_id: int | None
    pallet_id: int | None
    tenant_id: int | None = None
    version: int
    created_at: datetime
    updated_at: datetime


class OutboundOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    code: str
    customer: str
    priority: str
    sku: str
    sku_name: str
    qty: int
    status: str
    pallet_id: int | None
    source_cell_code: str | None
    tenant_id: int | None = None
    version: int
    created_at: datetime
    updated_at: datetime


class StockMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    movement_type: str
    pallet_code: str
    sku: str
    qty_delta: int
    from_location: str
    to_location: str
    ref_code: str
    tenant_id: int | None = None
    created_at: datetime


class AgvRobotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    code: str
    status: str
    battery_pct: int
    current_task: str
    x: float
    z: float
    target_x: float
    target_z: float
    tasks_completed: int


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: str | None = None
    event_type: str
    entity_type: str
    entity_id: int
    actor_username: str | None = None
    payload: dict[str, Any]
    created_at: datetime


class KpiSummary(BaseModel):
    total_cells: int
    occupied_cells: int
    occupancy_pct: float
    free_docks: int
    total_docks: int
    active_trucks: int
    total_units: int


class IotSensorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    code: str
    zone_code: str
    sensor_type: str
    temperature_c: float
    humidity_pct: float
    min_temp_c: float
    max_temp_c: float
    status: str
    updated_at: datetime


class IotTelemetryRequest(BaseModel):
    sensor_code: str
    temperature_c: float = Field(ge=-60.0, le=80.0)
    humidity_pct: float | None = Field(default=None, ge=0.0, le=100.0)


class GateAnprLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    plate: str
    carrier: str
    confidence_pct: float
    direction: str
    assigned_dock_code: str | None = None
    truck_code: str | None = None
    gate_opened: bool
    created_at: datetime


class AnprSimulateRequest(BaseModel):
    plate: str = Field(min_length=3, max_length=32)
    carrier: str = Field(default="Express Line KZ", min_length=2, max_length=64)
    direction: Literal["in", "out"] = "in"
    confidence_pct: float = Field(default=98.7, ge=50.0, le=100.0)


class IntegrationConnectorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    category: str
    endpoint_url: str
    enabled: bool
    status: str
    events_synced: int
    last_sync_at: datetime | None = None
    last_message: str


class ConnectorToggleRequest(BaseModel):
    enabled: bool


class ConnectorSyncResponse(BaseModel):
    connector: IntegrationConnectorOut
    created_entity: str
    message: str


class LivePatchPayload(BaseModel):
    pallet: PalletOut | None = None
    cells: list[StorageCellOut] | None = None
    dock: DockOut | None = None
    truck: TruckOut | None = None
    asn: AsnNoticeOut | None = None
    order: OutboundOrderOut | None = None
    movement: StockMovementOut | None = None
    agvs: list[AgvRobotOut] | None = None
    sensors: list[IotSensorOut] | None = None
    kpis: KpiSummary


class WarehouseSnapshot(BaseModel):
    warehouse: WarehouseOut
    zones: list[WarehouseZoneOut] = Field(default_factory=list)
    docks: list[DockOut]
    cells: list[StorageCellOut]
    pallets: list[PalletOut]
    trucks: list[TruckOut]
    agvs: list[AgvRobotOut]
    sensors: list[IotSensorOut] = Field(default_factory=list)
    asn_notices: list[AsnNoticeOut]
    outbound_orders: list[OutboundOrderOut]
    stock_movements: list[StockMovementOut]
    audit_events: list[AuditEventOut]
    kpis: KpiSummary


class PalletMoveRequest(BaseModel):
    target_cell_id: int
    expected_version: int = Field(ge=1)


class PalletFreezeRequest(BaseModel):
    frozen: bool
    expected_version: int = Field(ge=1)


class PalletAdjustRequest(BaseModel):
    new_qty: int = Field(ge=1, le=200)
    expected_version: int = Field(ge=1)


class DockAssignRequest(BaseModel):
    truck_id: int
    expected_version: int = Field(ge=1)


class DockActionRequest(BaseModel):
    expected_version: int = Field(ge=1)


class TruckCreateRequest(BaseModel):
    carrier: str = Field(min_length=2, max_length=64)
    plate: str = Field(min_length=3, max_length=32)
    pallets_total: int = Field(default=12, ge=1, le=40)


class TruckAdvanceRequest(BaseModel):
    expected_version: int = Field(ge=1)


class AsnCreateRequest(BaseModel):
    supplier: str = Field(min_length=2, max_length=96)
    sku: str = Field(min_length=3, max_length=32)
    sku_name: str = Field(min_length=2, max_length=96)
    expected_qty: int = Field(default=20, ge=1, le=100)
    storage_regime: Literal["dry", "chilled", "frozen"] = "dry"
    weight_kg: float = Field(default=350.0, ge=10, le=2000)


class AsnActionRequest(BaseModel):
    expected_version: int = Field(ge=1)


class OrderCreateRequest(BaseModel):
    customer: str = Field(min_length=2, max_length=96)
    priority: Literal["normal", "urgent"] = "normal"
    sku: str = Field(min_length=3, max_length=32)
    qty: int = Field(default=5, ge=1, le=50)


class OrderActionRequest(BaseModel):
    expected_version: int = Field(ge=1)


class ZoneUtilization(BaseModel):
    zone: str
    total_cells: int
    occupied_cells: int
    pct: float
    units: int


class AbcBreakdown(BaseModel):
    abc_class: str
    pallets: int
    units: int
    pct_units: float


class AnalyticsOverview(BaseModel):
    zones: list[ZoneUtilization]
    abc: list[AbcBreakdown]
    asn_counts: dict[str, int]
    order_counts: dict[str, int]
    frozen_pallets: int
    agv_active: int
    agv_total: int
    agv_tasks_total: int
    movements_total: int


class FailureSimRequest(BaseModel):
    scenario: Literal["peak_wave", "dock_fault", "agv_dispatch"]


class TenantBillingSummary(BaseModel):
    tenant_id: int
    tenant_code: str
    tenant_name: str
    period_days: int
    active_pallets: int
    pallet_days: int
    operations_count: int
    storage_rate_per_pallet_day: float
    handling_fee_per_op: float
    storage_amount: float
    handling_amount: float
    total_amount: float
    currency: str = "KZT"


class BillingInvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_number: str
    tenant_id: int
    period_days: int
    pallet_days: int
    operations_count: int
    storage_amount: float
    handling_amount: float
    total_amount: float
    currency: str
    status: str
    created_by: str
    created_at: datetime


class InvoiceCreateRequest(BaseModel):
    tenant_id: int
    period_days: int = Field(default=30, ge=1, le=365)


class PalletLabelOut(BaseModel):
    pallet_id: int
    pallet_code: str
    sku: str
    sku_name: str
    lot_number: str
    expiry_date: str | None = None
    storage_regime: str
    weight_kg: float
    qty: int
    cell_code: str
    tenant_code: str
    barcode: str
    zpl: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    postgres: str
    redis: str
    kafka: str
    worker: str
    outbox_pending: int


class WaveWaypoint(BaseModel):
    x: float
    y: float
    z: float


class WaveRouteStop(BaseModel):
    order_id: int
    order_code: str
    customer: str
    priority: str
    sku: str
    qty: int
    cell_code: str
    x: float
    y: float
    z: float
    distance_from_prev_m: float


class WaveRouteResponse(BaseModel):
    stops: list[WaveRouteStop]
    waypoints: list[WaveWaypoint]
    stop_cells: list[str]
    naive_distance_m: float
    optimized_distance_m: float
    saved_distance_m: float
    saved_pct: float
    estimated_time_min: float


class SlottingRecommendation(BaseModel):
    pallet_id: int
    pallet_code: str
    sku: str
    sku_name: str
    abc_class: str
    storage_regime: str
    weight_kg: float
    from_cell: str
    to_cell_id: int
    to_cell: str
    pallet_version: int
    estimated_meters_saved_week: float
    reason: str


class SafetyStockItem(BaseModel):
    sku: str
    sku_name: str
    abc_class: str
    storage_regime: str
    current_qty: int
    threshold_qty: int
    avg_daily_demand: float
    days_of_cover: float
    status: Literal["critical", "warning", "ok"]
    recommended_order_qty: int
    pallet_count: int


class CopilotRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)


class CopilotResponse(BaseModel):
    answer: str
    metrics: dict[str, Any] = Field(default_factory=dict)
    highlight_cells: list[str] = Field(default_factory=list)
    suggested_action: str | None = None
