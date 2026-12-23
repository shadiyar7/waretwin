<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { History, Pause, Play, SkipBack, SkipForward, X } from 'lucide-vue-next'
import { wmsApi } from '../api/client'
import { useWarehouseStore } from '../stores/warehouse'
import type { AuditEvent } from '../types/wms'

const store = useWarehouseStore()
const events = ref<AuditEvent[]>([])
const idx = ref(0)
const playing = ref(false)
const loading = ref(false)
let timer: number | null = null

const currentEvent = computed(() => events.value[idx.value] ?? null)

function highlightEvent(ev: AuditEvent | null) {
  if (!ev || !store.snapshot) return
  if (ev.entity_type === 'pallet') {
    store.selection = { kind: 'pallet', id: ev.entity_id }
    const cellCode = typeof ev.payload?.to_cell === 'string' ? ev.payload.to_cell : null
    if (cellCode) store.highlightedCells = [cellCode]
  } else if (ev.entity_type === 'dock') {
    store.selection = { kind: 'dock', id: ev.entity_id }
  } else if (ev.entity_type === 'truck') {
    store.selection = { kind: 'truck', id: ev.entity_id }
  } else if (typeof ev.payload?.cell_code === 'string') {
    store.highlightedCells = [ev.payload.cell_code]
  }
}

async function loadTimeline() {
  loading.value = true
  try {
    events.value = await wmsApi.getReplayTimeline()
    idx.value = Math.max(0, events.value.length - 1)
  } finally {
    loading.value = false
  }
}

function stopPlay() {
  playing.value = false
  if (timer !== null) {
    window.clearInterval(timer)
    timer = null
  }
}

function togglePlay() {
  if (playing.value) {
    stopPlay()
    return
  }
  if (events.value.length === 0) return
  if (idx.value >= events.value.length - 1) idx.value = 0
  playing.value = true
  store.roofCutaway = true
  timer = window.setInterval(() => {
    if (idx.value < events.value.length - 1) {
      idx.value++
    } else {
      stopPlay()
    }
  }, 1100)
}

function closeBar() {
  stopPlay()
  store.replayOpen = false
  store.highlightedCells = []
}

function formatTime(iso: string) {
  try {
    return new Date(iso).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch {
    return ''
  }
}

watch(idx, () => {
  highlightEvent(currentEvent.value)
})

onMounted(() => {
  void loadTimeline()
})

onBeforeUnmount(() => {
  stopPlay()
})
</script>

<template>
  <div class="absolute bottom-16 left-4 right-4 z-30 flex justify-center pointer-events-none">
    <div class="glass-panel rounded-2xl px-4 py-2.5 w-full max-w-3xl pointer-events-auto border border-indigo-200 shadow-lg space-y-2">
      <div class="flex items-center justify-between gap-3">
        <div class="flex items-center gap-2 text-xs font-bold text-indigo-950 min-w-0">
          <History class="w-4 h-4 text-indigo-600 shrink-0" />
          <span class="shrink-0">Реплей смены (Time-Travel)</span>
          <span v-if="currentEvent" class="font-mono text-[11px] text-slate-500 truncate">
            #{{ idx + 1 }}/{{ events.length }} · {{ formatTime(currentEvent.created_at) }} · {{ currentEvent.actor_username ?? 'system' }}
          </span>
        </div>
        <button type="button" @click="closeBar" class="p-1 rounded-lg hover:bg-slate-200/70 text-slate-600 cursor-pointer">
          <X class="w-4 h-4" />
        </button>
      </div>

      <div class="flex items-center gap-2.5">
        <button
          type="button"
          :disabled="idx <= 0"
          @click="idx = Math.max(0, idx - 1)"
          class="p-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 disabled:opacity-40 cursor-pointer"
          title="Назад"
        >
          <SkipBack class="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          :disabled="events.length === 0"
          @click="togglePlay"
          class="p-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white disabled:opacity-40 cursor-pointer"
          :title="playing ? 'Пауза' : 'Воспроизвести'"
        >
          <Pause v-if="playing" class="w-3.5 h-3.5" />
          <Play v-else class="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          :disabled="idx >= events.length - 1"
          @click="idx = Math.min(events.length - 1, idx + 1)"
          class="p-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 disabled:opacity-40 cursor-pointer"
          title="Вперёд"
        >
          <SkipForward class="w-3.5 h-3.5" />
        </button>

        <input
          v-model.number="idx"
          type="range"
          min="0"
          :max="Math.max(0, events.length - 1)"
          class="flex-1 accent-indigo-600 cursor-pointer"
        />
      </div>

      <div v-if="currentEvent" class="text-[11px] text-slate-700 flex items-center justify-between gap-2 truncate">
        <span class="truncate">
          <b class="font-mono text-indigo-700">{{ currentEvent.event_type }}</b> —
          {{ String(currentEvent.payload?.message ?? '') }}
        </span>
      </div>
      <div v-else-if="loading" class="text-[11px] text-slate-400">Загрузка журнала событий...</div>
    </div>
  </div>
</template>
