export interface Tenant {
  id: number
  code: string
  name: string
  storage_rate_per_pallet_day: number
  handling_fee_per_op: number
}

export interface User {
  id: number
  username: string
  full_name: string
  role: 'admin' | 'manager' | 'dispatcher' | 'operator' | 'client' | string
  tenant_id: number | null
  is_active: boolean
}

export interface TokenResponse {
  access_token: string
  token_type: string
  user: User
}

export interface WarehouseZone {
  id: number
  warehouse_id: number
  code: string
  name: string
  temp_regime: 'dry' | 'chilled' | 'frozen' | string
  max_weight_kg: number
  color_hex: string
}

export interface WarehouseInfo {
  id: number
  code: string
  name: string
  width_m: number
  depth_m: number
  height_m: number
}

export interface Dock {
  id: number
  warehouse_id: number
  code: string
  bay_index: number
  x: number
  z: number
  status: 'free' | 'occupied' | 'maintenance'
  truck_id: number | null
  version: number
}

export interface StorageCell {
  id: number
  warehouse_id: number
  code: string
  zone: 'A' | 'B' | 'C' | string
  aisle: number
  bay: number
  level: number
  x: number
  y: number
  z: number
  max_weight_kg?: number
  occupied: boolean
}

export interface Pallet {
  id: number
  warehouse_id: number
  code: string
  sku: string
  sku_name: string
  qty: number
  status: string
  cell_id: number | null
  tenant_id?: number | null
  lot_number: string
  expiry_date: string | null
  abc_class: 'A' | 'B' | 'C' | string
  storage_regime?: 'dry' | 'chilled' | 'frozen' | string
  weight_kg?: number
  frozen: boolean
  version: number
  updated_at: string
}

export interface Truck {
  id: number
  warehouse_id: number
  code: string
  carrier: string
  plate: string
  status: 'en_route' | 'docked' | 'unloading' | 'departed'
  dock_id: number | null
  pallets_total: number
  pallets_done: number
  eta_minutes: number
  version: number
  updated_at: string
}

export interface AsnNotice {
  id: number
  warehouse_id: number
  code: string
  supplier: string
  sku: string
  sku_name: string
  expected_qty: number
  received_qty: number
  storage_regime?: string
  weight_kg?: number
  status: 'expected' | 'arrived' | 'putaway_done'
  dock_id: number | null
  pallet_id: number | null
  version: number
  created_at: string
  updated_at: string
}

export interface OutboundOrder {
  id: number
  warehouse_id: number
  code: string
  customer: string
  priority: 'normal' | 'urgent'
  sku: string
  sku_name: string
  qty: number
  status: 'new' | 'picking' | 'packed' | 'shipped'
  pallet_id: number | null
  source_cell_code: string | null
  version: number
  created_at: string
  updated_at: string
}

export interface StockMovement {
  id: number
  warehouse_id: number
  movement_type: 'inbound' | 'move' | 'pick' | 'freeze' | 'adjust' | string
  pallet_code: string
  sku: string
  qty_delta: number
  from_location: string
  to_location: string
  ref_code: string
  created_at: string
}

export interface AgvRobot {
  id: number
  warehouse_id: number
  code: string
  status: 'idle' | 'carrying' | 'charging' | string
  battery_pct: number
  current_task: string
  x: number
  z: number
  target_x: number
  target_z: number
  tasks_completed: number
}

export interface AuditEvent {
  id: number
  event_id?: string | null
  event_type: string
  entity_type: string
  entity_id: number
  actor_username?: string | null
  payload: Record<string, unknown>
  created_at: string
}

export interface KpiSummary {
  total_cells: number
  occupied_cells: number
  occupancy_pct: number
  free_docks: number
  total_docks: intOrNum
  active_trucks: number
  total_units: number
}

type intOrNum = number

export interface IotSensor {
  id: number
  warehouse_id: number
  code: string
  zone_code: string
  sensor_type: string
  temperature_c: number
  humidity_pct: number
  min_temp_c: number
  max_temp_c: number
  status: 'ok' | 'warning' | 'alert' | string
  updated_at: string
}

export interface GateAnprLog {
  id: number
  warehouse_id: number
  plate: string
  carrier: string
  confidence_pct: number
  direction: 'in' | 'out' | string
  assigned_dock_code: string | null
  truck_code: string | null
  gate_opened: boolean
  created_at: string
}

export interface IntegrationConnector {
  id: number
  code: string
  name: string
  category: 'erp' | 'marketplace' | 'alerts' | string
  endpoint_url: string
  enabled: boolean
  status: string
  events_synced: number
  last_sync_at: string | null
  last_message: string
}

export interface ConnectorSyncResponse {
  connector: IntegrationConnector
  created_entity: string
  message: string
}

export interface LivePatchPayload {
  pallet?: Pallet
  cells?: StorageCell[]
  dock?: Dock
  truck?: Truck
  asn?: AsnNotice
  order?: OutboundOrder
  movement?: StockMovement
  agvs?: AgvRobot[]
  sensors?: IotSensor[]
  kpis?: KpiSummary
}

export interface WmsLivePatchMessage {
  event_id?: string
  event_type?: string
  audit_event?: AuditEvent
  patch?: LivePatchPayload
}

export interface WarehouseSnapshot {
  warehouse: WarehouseInfo
  zones?: WarehouseZone[]
  docks: Dock[]
  cells: StorageCell[]
  pallets: Pallet[]
  trucks: Truck[]
  agvs: AgvRobot[]
  sensors?: IotSensor[]
  asn_notices: AsnNotice[]
  outbound_orders: OutboundOrder[]
  stock_movements: StockMovement[]
  audit_events: AuditEvent[]
  kpis: KpiSummary
}

export interface ZoneUtilization {
  zone: string
  total_cells: number
  occupied_cells: number
  pct: number
  units: number
}

export interface AbcBreakdown {
  abc_class: string
  pallets: number
  units: number
  pct_units: number
}

export interface AnalyticsOverview {
  zones: ZoneUtilization[]
  abc: AbcBreakdown[]
  asn_counts: Record<string, number>
  order_counts: Record<string, number>
  frozen_pallets: number
  agv_active: number
  agv_total: number
  agv_tasks_total: number
  movements_total: number
}

export type VisualMode = 'zones' | 'heatmap' | 'frozen' | 'temperature'
export type CameraPreset = 'iso' | 'top' | 'docks' | 'aisle'

export type Selection =
  | { kind: 'dock'; id: number }
  | { kind: 'pallet'; id: number }
  | { kind: 'truck'; id: number }
  | { kind: 'cell'; id: number }
  | { kind: 'agv'; id: number }
  | null

export interface TenantBillingSummary {
  tenant_id: number
  tenant_code: string
  tenant_name: string
  period_days: number
  active_pallets: number
  pallet_days: number
  operations_count: number
  storage_rate_per_pallet_day: number
  handling_fee_per_op: number
  storage_amount: number
  handling_amount: number
  total_amount: number
  currency: string
}

export interface BillingInvoice {
  id: number
  invoice_number: string
  tenant_id: number
  period_days: number
  pallet_days: number
  operations_count: number
  storage_amount: number
  handling_amount: number
  total_amount: number
  currency: string
  status: string
  created_by: string
  created_at: string
}

export interface PalletLabel {
  pallet_id: number
  pallet_code: string
  sku: string
  sku_name: string
  lot_number: string
  expiry_date: string | null
  storage_regime: string
  weight_kg: number
  qty: number
  cell_code: string
  tenant_code: string
  barcode: string
  zpl: string
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  postgres: string
  redis: string
  kafka: string
  worker?: string
  outbox_pending?: number
}

export interface WaveWaypoint {
  x: number
  y: number
  z: number
}

export interface WaveRouteStop {
  order_id: number
  order_code: string
  customer: string
  priority: string
  sku: string
  qty: number
  cell_code: string
  x: number
  y: number
  z: number
  distance_from_prev_m: number
}

export interface WaveRouteResponse {
  stops: WaveRouteStop[]
  waypoints: WaveWaypoint[]
  stop_cells: string[]
  naive_distance_m: number
  optimized_distance_m: number
  saved_distance_m: number
  saved_pct: number
  estimated_time_min: number
}

export interface SlottingRecommendation {
  pallet_id: number
  pallet_code: string
  sku: string
  sku_name: string
  abc_class: string
  storage_regime: string
  weight_kg: number
  from_cell: string
  to_cell_id: number
  to_cell: string
  pallet_version: number
  estimated_meters_saved_week: number
  reason: string
}

export interface SafetyStockItem {
  sku: string
  sku_name: string
  abc_class: string
  storage_regime: string
  current_qty: number
  threshold_qty: number
  avg_daily_demand: number
  days_of_cover: number
  status: 'critical' | 'warning' | 'ok'
  recommended_order_qty: number
  pallet_count: number
}

export interface CopilotResponse {
  answer: string
  metrics: Record<string, unknown>
  highlight_cells: string[]
  suggested_action?: string | null
}
