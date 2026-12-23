import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { ApiError, wmsApi } from '../api/client'
import type {
  AnalyticsOverview,
  CameraPreset,
  HealthResponse,
  OutboundOrder,
  Selection,
  VisualMode,
  WarehouseSnapshot,
  WaveWaypoint,
  WmsLivePatchMessage,
} from '../types/wms'

export interface ToastNotice {
  id: number
  tone: 'info' | 'success' | 'error'
  text: string
}

function upsertById<T extends { id: number }>(list: T[], item: T, prependNew = false): T[] {
  const idx = list.findIndex((x) => x.id === item.id)
  if (idx === -1) return prependNew ? [item, ...list] : [...list, item]
  const next = list.slice()
  next[idx] = item
  return next
}

export const useWarehouseStore = defineStore('warehouse', () => {
  // ONLY plain JSON reactive data — Three.js engine objects NEVER live here.
  const snapshot = ref<WarehouseSnapshot | null>(null)
  const analytics = ref<AnalyticsOverview | null>(null)
  const health = ref<HealthResponse | null>(null)
  const selection = ref<Selection>(null)
  const roofCutaway = ref(false)
  const visualMode = ref<VisualMode>('zones')
  const cameraPreset = ref<CameraPreset>('iso')
  const activePickRouteCell = ref<string | null>(null)
  const activePickOrderCode = ref<string | null>(null)
  const waveRouteWaypoints = ref<WaveWaypoint[]>([])
  const waveRouteCells = ref<string[]>([])
  const highlightedCells = ref<string[]>([])
  const replayOpen = ref(false)
  const viewMode = ref<'3d' | '2d'>('3d')
  const wsConnected = ref(false)
  const loading = ref(false)
  const busy = ref(false)
  const toast = ref<ToastNotice | null>(null)

  let ws: WebSocket | null = null
  let reconnectTimer: number | null = null
  let pingTimer: number | null = null
  let retryDelayMs = 1000
  let toastSeq = 1
  let refreshQueued = false

  function notify(tone: ToastNotice['tone'], text: string) {
    const id = toastSeq++
    toast.value = { id, tone, text }
    window.setTimeout(() => {
      if (toast.value?.id === id) toast.value = null
    }, 3800)
  }

  async function loadSnapshot() {
    loading.value = snapshot.value === null
    try {
      const [snap, h] = await Promise.all([wmsApi.snapshot(), wmsApi.health().catch(() => null)])
      snapshot.value = snap
      if (h) health.value = h
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Ошибка загрузки склада')
    } finally {
      loading.value = false
    }
  }

  async function loadAnalytics() {
    try {
      analytics.value = await wmsApi.analytics()
    } catch {
      // ignore non-critical analytics refresh error
    }
  }

  async function refreshSoon() {
    if (refreshQueued) return
    refreshQueued = true
    try {
      await loadSnapshot()
    } finally {
      refreshQueued = false
    }
  }

  function applyLivePatch(msg: WmsLivePatchMessage) {
    const cur = snapshot.value
    if (!cur || !msg.patch) {
      void refreshSoon()
      return
    }

    let pallets = cur.pallets
    if (msg.patch.pallet) {
      pallets = upsertById(pallets, msg.patch.pallet)
    }

    let cells = cur.cells
    if (msg.patch.cells && msg.patch.cells.length > 0) {
      cells = cells.slice()
      for (const updatedCell of msg.patch.cells) {
        const idx = cells.findIndex((c) => c.id === updatedCell.id)
        if (idx !== -1) cells[idx] = updatedCell
      }
    }

    let docks = cur.docks
    if (msg.patch.dock) {
      docks = upsertById(docks, msg.patch.dock)
    }

    let trucks = cur.trucks
    if (msg.patch.truck) {
      if (msg.patch.truck.status === 'departed') {
        trucks = trucks.filter((t) => t.id !== msg.patch!.truck!.id)
      } else {
        trucks = upsertById(trucks, msg.patch.truck)
      }
    }

    let asns = cur.asn_notices
    if (msg.patch.asn) {
      asns = upsertById(asns, msg.patch.asn, true)
    }

    let orders = cur.outbound_orders
    if (msg.patch.order) {
      orders = upsertById(orders, msg.patch.order, true)
    }

    let movements = cur.stock_movements
    if (msg.patch.movement) {
      const mv = msg.patch.movement
      if (!movements.some((m) => m.id === mv.id)) {
        movements = [mv, ...movements].slice(0, 30)
      }
    }

    let agvs = cur.agvs
    if (msg.patch.agvs && msg.patch.agvs.length > 0) {
      agvs = msg.patch.agvs
    }

    let sensors = cur.sensors ?? []
    if (msg.patch.sensors && msg.patch.sensors.length > 0) {
      sensors = msg.patch.sensors
    }

    let auditEvents = cur.audit_events
    if (msg.audit_event) {
      const ev = msg.audit_event
      if (!auditEvents.some((a) => a.id === ev.id)) {
        auditEvents = [ev, ...auditEvents].slice(0, 25)
      }
    }

    snapshot.value = {
      ...cur,
      pallets,
      cells,
      docks,
      trucks,
      agvs,
      sensors,
      asn_notices: asns,
      outbound_orders: orders,
      stock_movements: movements,
      kpis: msg.patch.kpis ?? cur.kpis,
      audit_events: auditEvents,
    }
  }

  function connectWs() {
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return
    const token = localStorage.getItem('waretwin_jwt')
    if (!token) return
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const url = `${proto}//${window.location.host}/ws/warehouse?token=${encodeURIComponent(token)}`
    ws = new WebSocket(url)

    ws.onopen = () => {
      wsConnected.value = true
      retryDelayMs = 1000
      if (pingTimer) window.clearInterval(pingTimer)
      pingTimer = window.setInterval(() => {
        if (ws?.readyState === WebSocket.OPEN) ws.send('ping')
      }, 20000)
    }

    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data as string) as WmsLivePatchMessage
        if (!msg.event_type || msg.event_type === 'ws.pong' || msg.event_type === 'ws.connected') return
        applyLivePatch(msg)
      } catch {
        // ignore malformed frame
      }
    }

    ws.onclose = () => {
      wsConnected.value = false
      if (pingTimer) {
        window.clearInterval(pingTimer)
        pingTimer = null
      }
      if (reconnectTimer) window.clearTimeout(reconnectTimer)
      reconnectTimer = window.setTimeout(() => {
        retryDelayMs = Math.min(12000, retryDelayMs * 1.5)
        connectWs()
      }, retryDelayMs)
    }

    ws.onerror = () => {
      ws?.close()
    }
  }

  function disconnectWs() {
    if (reconnectTimer) window.clearTimeout(reconnectTimer)
    if (pingTimer) window.clearInterval(pingTimer)
    reconnectTimer = null
    pingTimer = null
    ws?.close()
    ws = null
    wsConnected.value = false
  }

  async function runAction(fn: () => Promise<void>, okMsg?: string) {
    busy.value = true
    try {
      await fn()
      if (!wsConnected.value) {
        await loadSnapshot()
      }
      if (okMsg) notify('success', okMsg)
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        notify('error', `Конфликт состояния: ${err.message}`)
        await loadSnapshot()
      } else {
        notify('error', err instanceof Error ? err.message : 'Ошибка выполнения команды')
      }
    } finally {
      busy.value = false
    }
  }

  const movePallet = (palletId: number, targetCellId: number, expectedVersion: number) =>
    runAction(
      () => wmsApi.movePallet(palletId, targetCellId, expectedVersion).then(() => undefined),
      'Паллета перемещена (Outbox → Kafka)',
    )

  const freezePallet = (palletId: number, frozen: boolean, expectedVersion: number) =>
    runAction(
      () => wmsApi.freezePallet(palletId, frozen, expectedVersion).then(() => undefined),
      frozen ? 'Паллета переведена на карантин' : 'Карантин снят',
    )

  const adjustPallet = (palletId: number, newQty: number, expectedVersion: number) =>
    runAction(
      () => wmsApi.adjustPallet(palletId, newQty, expectedVersion).then(() => undefined),
      'Количество скорректировано (Stock Ledger)',
    )

  const assignDock = (dockId: number, truckId: number, expectedVersion: number) =>
    runAction(
      () => wmsApi.assignDock(dockId, truckId, expectedVersion).then(() => undefined),
      'Фура поставлена в док',
    )

  const releaseDock = (dockId: number, expectedVersion: number) =>
    runAction(
      () => wmsApi.releaseDock(dockId, expectedVersion).then(() => undefined),
      'Док освобождён',
    )

  const toggleDockMaintenance = (dockId: number, expectedVersion: number) =>
    runAction(
      () => wmsApi.toggleDockMaintenance(dockId, expectedVersion).then(() => undefined),
      'Статус ТО дока обновлён',
    )

  const dispatchTruck = (carrier: string, plate: string, palletsTotal = 12) =>
    runAction(
      () => wmsApi.dispatchTruck(carrier, plate, palletsTotal).then(() => undefined),
      'Новая фура направлена на склад',
    )

  const advanceTruck = (truckId: number, expectedVersion: number) =>
    runAction(
      () => wmsApi.advanceTruck(truckId, expectedVersion).then(() => undefined),
      'Этап фуры обновлён',
    )

  const createAsn = (supplier: string, sku: string, skuName: string, expectedQty: number) =>
    runAction(
      () => wmsApi.createAsn(supplier, sku, skuName, expectedQty).then(() => undefined),
      'ASN-поставка создана',
    )

  const arriveAsn = (asnId: number, expectedVersion: number) =>
    runAction(
      () => wmsApi.arriveAsn(asnId, expectedVersion).then(() => undefined),
      'Поставка принята на рампу',
    )

  const putawayAsn = (asnId: number, expectedVersion: number) =>
    runAction(
      () => wmsApi.putawayAsn(asnId, expectedVersion).then(() => undefined),
      'Паллета размещена в ячейке (Putaway + AGV)',
    )

  const createOrder = (customer: string, priority: 'normal' | 'urgent', sku: string, qty: number) =>
    runAction(
      () => wmsApi.createOrder(customer, priority, sku, qty).then(() => undefined),
      'Заказ на отгрузку создан',
    )

  const advanceOrder = (orderId: number, expectedVersion: number) =>
    runAction(
      () => wmsApi.advanceOrder(orderId, expectedVersion).then(() => undefined),
      'Статус заказа обновлён',
    )

  const runScenario = (scenario: 'peak_wave' | 'dock_fault' | 'agv_dispatch') =>
    runAction(async () => {
      const res = await wmsApi.runScenario(scenario)
      notify('info', res.message)
      await loadAnalytics()
    })

  const updateZone = (zoneId: number, patch: { name?: string; temp_regime?: string; max_weight_kg?: number }) =>
    runAction(async () => {
      await wmsApi.updateZone(zoneId, patch)
      await loadSnapshot()
    }, 'Параметры зоны обновлены')

  const addRackBay = (body: { zone: string; aisle: number; bay: number; x: number; z: number }) =>
    runAction(async () => {
      await wmsApi.addRackBay(body)
      await loadSnapshot()
    }, 'Стеллажная секция (+3 ячейки) добавлена')

  const deleteEmptyCell = (cellId: number) =>
    runAction(async () => {
      await wmsApi.deleteEmptyCell(cellId)
      await loadSnapshot()
    }, 'Пустая ячейка удалена')

  function highlightOrderIn3D(order: OutboundOrder) {
    roofCutaway.value = true
    viewMode.value = '3d'
    waveRouteWaypoints.value = []
    waveRouteCells.value = []
    activePickOrderCode.value = order.code
    activePickRouteCell.value = order.source_cell_code
    if (order.pallet_id) {
      selection.value = { kind: 'pallet', id: order.pallet_id }
    }
  }

  function showWaveIn3D(waypoints: WaveWaypoint[], stopCells: string[]) {
    roofCutaway.value = true
    viewMode.value = '3d'
    activePickRouteCell.value = null
    activePickOrderCode.value = null
    waveRouteWaypoints.value = waypoints
    waveRouteCells.value = stopCells
  }

  function highlightCellsIn3D(cellCodes: string[]) {
    roofCutaway.value = true
    viewMode.value = '3d'
    highlightedCells.value = cellCodes
  }

  function clearPickRoute() {
    activePickRouteCell.value = null
    activePickOrderCode.value = null
    waveRouteWaypoints.value = []
    waveRouteCells.value = []
    highlightedCells.value = []
  }

  function switchTo2DFallback(reason?: string) {
    viewMode.value = '2d'
    if (reason) notify('info', reason)
  }

  const freeCells = computed(() => snapshot.value?.cells.filter((c) => !c.occupied) ?? [])
  const enRouteTrucks = computed(() => snapshot.value?.trucks.filter((t) => t.status === 'en_route') ?? [])
  const openAsnCount = computed(
    () => snapshot.value?.asn_notices.filter((a) => a.status !== 'putaway_done').length ?? 0,
  )
  const openOrdersCount = computed(
    () => snapshot.value?.outbound_orders.filter((o) => o.status !== 'shipped').length ?? 0,
  )

  return {
    snapshot,
    analytics,
    health,
    selection,
    roofCutaway,
    visualMode,
    cameraPreset,
    activePickRouteCell,
    activePickOrderCode,
    waveRouteWaypoints,
    waveRouteCells,
    highlightedCells,
    replayOpen,
    viewMode,
    wsConnected,
    loading,
    busy,
    toast,
    freeCells,
    enRouteTrucks,
    openAsnCount,
    openOrdersCount,
    loadSnapshot,
    loadAnalytics,
    connectWs,
    disconnectWs,
    movePallet,
    freezePallet,
    adjustPallet,
    assignDock,
    releaseDock,
    toggleDockMaintenance,
    dispatchTruck,
    advanceTruck,
    createAsn,
    arriveAsn,
    putawayAsn,
    createOrder,
    advanceOrder,
    runScenario,
    updateZone,
    addRackBay,
    deleteEmptyCell,
    highlightOrderIn3D,
    showWaveIn3D,
    highlightCellsIn3D,
    clearPickRoute,
    switchTo2DFallback,
  }
})
