import type {
  AnalyticsOverview,
  AsnNotice,
  AuditEvent,
  BillingInvoice,
  ConnectorSyncResponse,
  CopilotResponse,
  Dock,
  GateAnprLog,
  HealthResponse,
  IntegrationConnector,
  IotSensor,
  OutboundOrder,
  Pallet,
  PalletLabel,
  SafetyStockItem,
  SlottingRecommendation,
  StorageCell,
  TenantBillingSummary,
  Truck,
  WarehouseSnapshot,
  WarehouseZone,
  WaveRouteResponse,
} from '../types/wms'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function makeIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? 'GET').toUpperCase()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((init?.headers as Record<string, string>) ?? {}),
  }
  const token = localStorage.getItem('waretwin_jwt')
  if (token && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`
  }
  if (method !== 'GET' && method !== 'HEAD' && !headers['Idempotency-Key']) {
    headers['Idempotency-Key'] = makeIdempotencyKey()
  }

  const res = await fetch(url, { ...init, headers })
  if (res.status === 401 && url !== '/api/v1/auth/login') {
    localStorage.removeItem('waretwin_jwt')
    localStorage.removeItem('waretwin_user')
    if (window.location.pathname !== '/login') {
      window.location.href = '/login'
    }
  }
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const data = (await res.json()) as { detail?: string }
      if (data?.detail) detail = data.detail
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}

export const wmsApi = {
  health: () => request<HealthResponse>('/api/v1/health'),
  snapshot: () => request<WarehouseSnapshot>('/api/v1/warehouse/snapshot'),
  analytics: () => request<AnalyticsOverview>('/api/v1/analytics'),
  movePallet: (palletId: number, targetCellId: number, expectedVersion: number) =>
    request<Pallet>(`/api/v1/pallets/${palletId}/move`, {
      method: 'POST',
      body: JSON.stringify({ target_cell_id: targetCellId, expected_version: expectedVersion }),
    }),
  freezePallet: (palletId: number, frozen: boolean, expectedVersion: number) =>
    request<Pallet>(`/api/v1/pallets/${palletId}/freeze`, {
      method: 'PATCH',
      body: JSON.stringify({ frozen, expected_version: expectedVersion }),
    }),
  adjustPallet: (palletId: number, newQty: number, expectedVersion: number) =>
    request<Pallet>(`/api/v1/pallets/${palletId}/adjust`, {
      method: 'PATCH',
      body: JSON.stringify({ new_qty: newQty, expected_version: expectedVersion }),
    }),
  assignDock: (dockId: number, truckId: number, expectedVersion: number) =>
    request<Dock>(`/api/v1/docks/${dockId}/assign`, {
      method: 'POST',
      body: JSON.stringify({ truck_id: truckId, expected_version: expectedVersion }),
    }),
  releaseDock: (dockId: number, expectedVersion: number) =>
    request<Dock>(`/api/v1/docks/${dockId}/release`, {
      method: 'POST',
      body: JSON.stringify({ expected_version: expectedVersion }),
    }),
  toggleDockMaintenance: (dockId: number, expectedVersion: number) =>
    request<Dock>(`/api/v1/docks/${dockId}/maintenance`, {
      method: 'PATCH',
      body: JSON.stringify({ expected_version: expectedVersion }),
    }),
  dispatchTruck: (carrier: string, plate: string, palletsTotal = 12) =>
    request<Truck>('/api/v1/trucks', {
      method: 'POST',
      body: JSON.stringify({ carrier, plate, pallets_total: palletsTotal }),
    }),
  advanceTruck: (truckId: number, expectedVersion: number) =>
    request<Truck>(`/api/v1/trucks/${truckId}/advance`, {
      method: 'POST',
      body: JSON.stringify({ expected_version: expectedVersion }),
    }),
  createAsn: (supplier: string, sku: string, skuName: string, expectedQty: number) =>
    request<AsnNotice>('/api/v1/asn', {
      method: 'POST',
      body: JSON.stringify({ supplier, sku, sku_name: skuName, expected_qty: expectedQty }),
    }),
  arriveAsn: (asnId: number, expectedVersion: number) =>
    request<AsnNotice>(`/api/v1/asn/${asnId}/arrive`, {
      method: 'POST',
      body: JSON.stringify({ expected_version: expectedVersion }),
    }),
  putawayAsn: (asnId: number, expectedVersion: number, idempotencyKey?: string) =>
    request<AsnNotice>(`/api/v1/asn/${asnId}/putaway`, {
      method: 'POST',
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
      body: JSON.stringify({ expected_version: expectedVersion }),
    }),
  createOrder: (customer: string, priority: 'normal' | 'urgent', sku: string, qty: number) =>
    request<OutboundOrder>('/api/v1/orders', {
      method: 'POST',
      body: JSON.stringify({ customer, priority, sku, qty }),
    }),
  advanceOrder: (orderId: number, expectedVersion: number, idempotencyKey?: string) =>
    request<OutboundOrder>(`/api/v1/orders/${orderId}/advance`, {
      method: 'POST',
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
      body: JSON.stringify({ expected_version: expectedVersion }),
    }),
  runScenario: (scenario: 'peak_wave' | 'dock_fault' | 'agv_dispatch') =>
    request<{ status: string; scenario: string; message: string }>('/api/v1/simulate/scenario', {
      method: 'POST',
      body: JSON.stringify({ scenario }),
    }),
  updateZone: (zoneId: number, patch: { name?: string; temp_regime?: string; max_weight_kg?: number }) =>
    request<WarehouseZone>(`/api/v1/layout/zones/${zoneId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  addRackBay: (body: { zone: string; aisle: number; bay: number; x: number; z: number }) =>
    request<StorageCell[]>('/api/v1/layout/racks', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deleteEmptyCell: (cellId: number) =>
    request<{ deleted: string }>(`/api/v1/layout/cells/${cellId}`, {
      method: 'DELETE',
    }),
  billingSummary: (periodDays = 30) =>
    request<TenantBillingSummary[]>(`/api/v1/billing/summary?period_days=${periodDays}`),
  listInvoices: () => request<BillingInvoice[]>('/api/v1/billing/invoices'),
  createInvoice: (tenantId: number, periodDays = 30) =>
    request<BillingInvoice>('/api/v1/billing/invoices', {
      method: 'POST',
      body: JSON.stringify({ tenant_id: tenantId, period_days: periodDays }),
    }),
  getPalletLabel: (palletId: number) => request<PalletLabel>(`/api/v1/pallets/${palletId}/label`),
  computeWaveRoute: () => request<WaveRouteResponse>('/api/v1/ai/wave-route', { method: 'POST' }),
  getSlotting: () => request<SlottingRecommendation[]>('/api/v1/ai/slotting'),
  getSafetyStock: () => request<SafetyStockItem[]>('/api/v1/ai/safety-stock'),
  askCopilot: (question: string) =>
    request<CopilotResponse>('/api/v1/ai/copilot', {
      method: 'POST',
      body: JSON.stringify({ question }),
    }),
  listSensors: () => request<IotSensor[]>('/api/v1/iot/sensors'),
  postTelemetry: (sensorCode: string, temperatureC: number, humidityPct?: number) =>
    request<IotSensor>('/api/v1/iot/telemetry', {
      method: 'POST',
      body: JSON.stringify({ sensor_code: sensorCode, temperature_c: temperatureC, humidity_pct: humidityPct }),
    }),
  listAnpr: () => request<GateAnprLog[]>('/api/v1/iot/anpr'),
  simulateAnpr: (plate: string, carrier: string, direction: 'in' | 'out', confidencePct = 98.7) =>
    request<GateAnprLog>('/api/v1/iot/anpr', {
      method: 'POST',
      body: JSON.stringify({ plate, carrier, direction, confidence_pct: confidencePct }),
    }),
  listIntegrations: () => request<IntegrationConnector[]>('/api/v1/integrations'),
  toggleIntegration: (id: number, enabled: boolean) =>
    request<IntegrationConnector>(`/api/v1/integrations/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled }),
    }),
  syncIntegration: (id: number) =>
    request<ConnectorSyncResponse>(`/api/v1/integrations/${id}/sync`, { method: 'POST' }),
  getReplayTimeline: () => request<AuditEvent[]>('/api/v1/replay/timeline'),
}
