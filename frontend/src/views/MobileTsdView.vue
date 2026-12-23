<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  Camera,
  CheckCircle2,
  CloudOff,
  QrCode,
  RefreshCw,
  ScanBarcode,
  Trash2,
  Wifi,
} from 'lucide-vue-next'
import { wmsApi } from '../api/client'
import { useWarehouseStore } from '../stores/warehouse'
import type { AsnNotice, OutboundOrder } from '../types/wms'

interface QueuedTsdAction {
  id: string
  kind: 'advance_order' | 'putaway_asn'
  entityId: number
  label: string
  expectedVersion: number
  idempotencyKey: string
  createdAt: string
}

const QUEUE_KEY = 'waretwin_tsd_offline_queue'

const store = useWarehouseStore()
const mode = ref<'pick' | 'putaway'>('pick')
const scannedBarcode = ref('')
const offlineMode = ref(false)
const syncing = ref(false)
const scannerOpen = ref(false)
const hasBarcodeDetector = ref(false)
const queue = ref<QueuedTsdAction[]>([])

const pickTasks = computed(() =>
  (store.snapshot?.outbound_orders ?? []).filter((o) => o.status !== 'shipped'),
)
const putawayTasks = computed(() =>
  (store.snapshot?.asn_notices ?? []).filter((a) => a.status === 'arrived'),
)

function loadQueue() {
  try {
    const raw = localStorage.getItem(QUEUE_KEY)
    queue.value = raw ? (JSON.parse(raw) as QueuedTsdAction[]) : []
  } catch {
    queue.value = []
  }
}

function saveQueue() {
  localStorage.setItem(QUEUE_KEY, JSON.stringify(queue.value))
}

function makeKey(prefix: string): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID()}`
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

function quickScan(code: string) {
  scannedBarcode.value = code
  scannerOpen.value = false
  store.toast = {
    id: Date.now(),
    tone: 'info',
    text: `Штрихкод распознан: ${code}`,
  }
}

async function handleOrderAction(o: OutboundOrder) {
  if (offlineMode.value) {
    queue.value.push({
      id: makeKey('q'),
      kind: 'advance_order',
      entityId: o.id,
      label: `${o.code} (${o.status})`,
      expectedVersion: o.version,
      idempotencyKey: makeKey('tsd-ord'),
      createdAt: new Date().toLocaleTimeString('ru-RU'),
    })
    saveQueue()
    store.toast = {
      id: Date.now(),
      tone: 'info',
      text: `Офлайн: ${o.code} добавлен в очередь`,
    }
    return
  }
  await store.advanceOrder(o.id, o.version)
}

async function handlePutawayAction(a: AsnNotice) {
  if (offlineMode.value) {
    queue.value.push({
      id: makeKey('q'),
      kind: 'putaway_asn',
      entityId: a.id,
      label: `${a.code} (putaway)`,
      expectedVersion: a.version,
      idempotencyKey: makeKey('tsd-asn'),
      createdAt: new Date().toLocaleTimeString('ru-RU'),
    })
    saveQueue()
    store.toast = {
      id: Date.now(),
      tone: 'info',
      text: `Офлайн: ${a.code} добавлен в очередь`,
    }
    return
  }
  await store.putawayAsn(a.id, a.version)
}

async function syncQueue() {
  if (!queue.value.length) return
  syncing.value = true
  let ok = 0
  const failed: QueuedTsdAction[] = []
  try {
    for (const item of queue.value) {
      try {
        if (item.kind === 'advance_order') {
          await wmsApi.advanceOrder(item.entityId, item.expectedVersion, item.idempotencyKey)
        } else {
          await wmsApi.putawayAsn(item.entityId, item.expectedVersion, item.idempotencyKey)
        }
        ok++
      } catch {
        failed.push(item)
      }
    }
    queue.value = failed
    saveQueue()
    offlineMode.value = false
    await store.loadSnapshot()
    store.toast = {
      id: Date.now(),
      tone: failed.length ? 'error' : 'success',
      text: failed.length
        ? `Синхронизировано: ${ok}, конфликтов/ошибок: ${failed.length}`
        : `Очередь синхронизирована (${ok} операций)`,
    }
  } finally {
    syncing.value = false
  }
}

function clearQueue() {
  queue.value = []
  saveQueue()
}

onMounted(() => {
  loadQueue()
  hasBarcodeDetector.value = typeof window !== 'undefined' && 'BarcodeDetector' in window
})
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-100 p-4 sm:p-6 flex justify-center">
    <div class="w-full max-w-md bg-white rounded-3xl border border-slate-200 shadow-xl overflow-hidden flex flex-col self-start">
      <!-- Handheld Header -->
      <div class="bg-slate-900 text-white p-4 space-y-3">
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <ScanBarcode class="w-5 h-5 text-emerald-400" />
            <span class="font-bold text-sm">ТСД Терминал · WH-01</span>
          </div>
          <button
            type="button"
            @click="offlineMode = !offlineMode"
            class="text-[11px] px-2.5 py-1 rounded-full font-semibold flex items-center gap-1 cursor-pointer transition"
            :class="offlineMode
              ? 'bg-amber-500/20 text-amber-300 border border-amber-400/40'
              : 'bg-emerald-500/20 text-emerald-300 border border-emerald-400/40'"
          >
            <CloudOff v-if="offlineMode" class="w-3 h-3" />
            <Wifi v-else class="w-3 h-3" />
            <span>{{ offlineMode ? 'OFFLINE' : 'ONLINE' }}</span>
          </button>
        </div>

        <div class="flex gap-2">
          <div class="relative flex-1">
            <QrCode class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              v-model="scannedBarcode"
              placeholder="Скан штрихкода ячейки / заказа..."
              class="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-xs text-white placeholder-slate-400 font-mono"
            />
          </div>
          <button
            type="button"
            @click="scannerOpen = !scannerOpen"
            class="px-3 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-emerald-300 flex items-center justify-center cursor-pointer"
            title="Камера / Скан"
          >
            <Camera class="w-4 h-4" />
          </button>
        </div>

        <!-- Simulated Camera / BarcodeDetector Panel -->
        <div v-if="scannerOpen" class="rounded-xl bg-slate-800/90 border border-slate-700 p-3 space-y-2 text-[11px]">
          <div class="flex items-center justify-between text-slate-300">
            <span>{{ hasBarcodeDetector ? 'BarcodeDetector API активен' : 'Эмуляция сканера камеры' }}</span>
            <span class="text-emerald-400 font-mono">READY</span>
          </div>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="o in pickTasks.slice(0, 3)"
              :key="o.id"
              type="button"
              @click="quickScan(o.source_cell_code || o.code)"
              class="px-2 py-1 rounded-lg bg-slate-700 hover:bg-emerald-600 text-white font-mono cursor-pointer"
            >
              {{ o.source_cell_code || o.code }}
            </button>
            <button
              v-for="a in putawayTasks.slice(0, 2)"
              :key="a.id"
              type="button"
              @click="quickScan(a.code)"
              class="px-2 py-1 rounded-lg bg-slate-700 hover:bg-blue-600 text-white font-mono cursor-pointer"
            >
              {{ a.code }}
            </button>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-1.5 text-xs font-semibold">
          <button
            @click="mode = 'pick'"
            class="py-2 rounded-xl cursor-pointer"
            :class="mode === 'pick' ? 'bg-blue-600 text-white' : 'bg-slate-800 text-slate-300'"
          >
            Отбор ({{ pickTasks.length }})
          </button>
          <button
            @click="mode = 'putaway'"
            class="py-2 rounded-xl cursor-pointer"
            :class="mode === 'putaway' ? 'bg-blue-600 text-white' : 'bg-slate-800 text-slate-300'"
          >
            Размещение ({{ putawayTasks.length }})
          </button>
        </div>
      </div>

      <!-- Offline Sync Queue Banner -->
      <div v-if="queue.length > 0" class="bg-amber-50 border-b border-amber-200 px-4 py-3 space-y-2">
        <div class="flex items-center justify-between text-xs font-semibold text-amber-900">
          <span>Офлайн-очередь: {{ queue.length }} операций</span>
          <button type="button" @click="clearQueue" class="text-amber-700 hover:text-rose-600 cursor-pointer" title="Очистить">
            <Trash2 class="w-3.5 h-3.5" />
          </button>
        </div>
        <div class="max-h-24 overflow-y-auto space-y-1 text-[11px] font-mono text-amber-800">
          <div v-for="q in queue" :key="q.id" class="flex justify-between">
            <span>{{ q.label }}</span>
            <span class="text-amber-600">{{ q.createdAt }}</span>
          </div>
        </div>
        <button
          type="button"
          :disabled="syncing"
          @click="syncQueue"
          class="w-full py-2 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
        >
          <RefreshCw class="w-3.5 h-3.5" :class="syncing ? 'animate-spin' : ''" />
          <span>Синхронизировать очередь (Idempotent)</span>
        </button>
      </div>

      <!-- Task List -->
      <div class="p-4 space-y-3">
        <template v-if="mode === 'pick'">
          <div v-if="!pickTasks.length" class="text-center py-8 text-xs text-slate-500">Все заказы собраны и отгружены</div>
          <div
            v-for="o in pickTasks"
            :key="o.id"
            class="rounded-2xl border p-3.5 space-y-2.5"
            :class="scannedBarcode === o.code || scannedBarcode === o.source_cell_code ? 'border-emerald-500 bg-emerald-50/40' : 'border-slate-200'"
          >
            <div class="flex items-center justify-between text-xs">
              <span class="font-mono font-bold text-slate-900">{{ o.code }}</span>
              <span class="px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 font-semibold">{{ o.status }}</span>
            </div>
            <div class="text-xs text-slate-700">
              Забрать <b>{{ o.qty }} шт</b> · {{ o.sku_name }}
            </div>
            <div class="flex items-center justify-between text-xs bg-slate-50 rounded-xl px-3 py-2">
              <span class="text-slate-500">Ячейка:</span>
              <button @click="quickScan(o.source_cell_code || o.code)" class="font-mono font-bold text-blue-700 underline cursor-pointer">
                {{ o.source_cell_code ?? 'STAGE' }} (нажать для скана)
              </button>
            </div>
            <button
              :disabled="store.busy"
              @click="handleOrderAction(o)"
              class="w-full py-2.5 rounded-xl text-white text-xs font-bold flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
              :class="offlineMode ? 'bg-amber-600 hover:bg-amber-700' : 'bg-emerald-600 hover:bg-emerald-700'"
            >
              <CheckCircle2 class="w-4 h-4" />
              <span>{{ offlineMode ? 'В офлайн-очередь' : 'Подтвердить шаг' }} ({{ o.status }})</span>
            </button>
          </div>
        </template>

        <template v-else>
          <div v-if="!putawayTasks.length" class="text-center py-8 text-xs text-slate-500">На рампе нет ожидающих паллет</div>
          <div
            v-for="a in putawayTasks"
            :key="a.id"
            class="rounded-2xl border border-slate-200 p-3.5 space-y-2.5"
          >
            <div class="flex items-center justify-between text-xs">
              <span class="font-mono font-bold text-slate-900">{{ a.code }}</span>
              <span class="text-slate-500">{{ a.supplier }}</span>
            </div>
            <div class="text-xs text-slate-700">{{ a.sku_name }} · <b>{{ a.expected_qty }} шт</b></div>
            <button
              :disabled="store.busy"
              @click="handlePutawayAction(a)"
              class="w-full py-2.5 rounded-xl text-white text-xs font-bold cursor-pointer disabled:opacity-50"
              :class="offlineMode ? 'bg-amber-600 hover:bg-amber-700' : 'bg-blue-600 hover:bg-blue-700'"
            >
              {{ offlineMode ? 'В офлайн-очередь (Putaway)' : 'Разместить в свободную ячейку' }}
            </button>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
