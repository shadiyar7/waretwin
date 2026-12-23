<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { LocateFixed, Minus, Plus, RotateCcw, RotateCw, Route, X } from 'lucide-vue-next'
import { WarehouseEngine } from '../engine/WarehouseEngine'
import { useWarehouseStore } from '../stores/warehouse'

const store = useWarehouseStore()
const containerRef = ref<HTMLDivElement | null>(null)
const hoverLabel = ref<string | null>(null)

// Plain non-reactive closure variable — Three.js objects must NEVER be wrapped in Vue Proxy!
let engine: WarehouseEngine | null = null

onMounted(() => {
  if (!containerRef.value) return
  try {
    engine = new WarehouseEngine(containerRef.value, {
      onSelect: (sel) => {
        store.selection = sel
      },
      onHover: (label) => {
        hoverLabel.value = label
      },
      onWebGLFallback: (reason) => {
        store.switchTo2DFallback(reason)
      },
    })
    if (store.snapshot) engine.syncSnapshot(store.snapshot)
    engine.setRoofCutaway(store.roofCutaway)
    engine.setVisualMode(store.visualMode)
    engine.setSelection(store.selection)
    engine.setPickRoute(store.activePickRouteCell)
    engine.setMultiStopRoute(store.waveRouteWaypoints, store.waveRouteCells)
    engine.setHighlightedCells(store.highlightedCells)
  } catch {
    store.switchTo2DFallback('WebGL не поддерживается — включён 2D-режим')
  }
})

watch(
  () => store.snapshot,
  (snap) => {
    if (snap && engine) engine.syncSnapshot(snap)
  },
  { deep: false },
)

watch(
  () => store.roofCutaway,
  (val) => {
    engine?.setRoofCutaway(val)
  },
)

watch(
  () => store.visualMode,
  (mode) => {
    engine?.setVisualMode(mode)
  },
)

watch(
  () => store.cameraPreset,
  (preset) => {
    engine?.setCameraPreset(preset)
  },
)

watch(
  () => store.activePickRouteCell,
  (cellCode) => {
    engine?.setPickRoute(cellCode)
  },
)

watch(
  () => [store.waveRouteWaypoints, store.waveRouteCells] as const,
  ([pts, cells]) => {
    engine?.setMultiStopRoute(pts, cells)
  },
)

watch(
  () => store.highlightedCells,
  (cells) => {
    engine?.setHighlightedCells(cells)
  },
)

watch(
  () => store.selection,
  (sel) => {
    engine?.setSelection(sel)
    if (!sel || !store.snapshot || !engine) return
    if (sel.kind === 'dock') {
      const d = store.snapshot.docks.find((x) => x.id === sel.id)
      if (d) engine.focusPoint(d.x, 1, d.z)
    } else if (sel.kind === 'pallet') {
      const p = store.snapshot.pallets.find((x) => x.id === sel.id)
      const c = store.snapshot.cells.find((x) => x.id === p?.cell_id)
      if (c) engine.focusPoint(c.x, c.y, c.z)
    } else if (sel.kind === 'agv') {
      const a = store.snapshot.agvs.find((x) => x.id === sel.id)
      if (a) engine.focusPoint(a.x, 0.5, a.z)
    }
  },
)

onBeforeUnmount(() => {
  engine?.dispose()
  engine = null
})
</script>

<template>
  <div class="relative w-full h-full">
    <div ref="containerRef" class="w-full h-full" />

    <!-- Active 3D Pick Route Banner -->
    <div
      v-if="store.activePickRouteCell"
      class="absolute bottom-20 left-1/2 -translate-x-1/2 z-20 glass-panel rounded-full px-4 py-1.5 flex items-center gap-2.5 text-xs font-semibold text-emerald-900 border-emerald-300"
    >
      <Route class="w-4 h-4 text-emerald-600" />
      <span>Маршрут отбора {{ store.activePickOrderCode }} → ячейка <b class="font-mono">{{ store.activePickRouteCell }}</b></span>
      <button @click="store.clearPickRoute()" class="p-0.5 rounded-full hover:bg-emerald-200/60 cursor-pointer">
        <X class="w-3.5 h-3.5" />
      </button>
    </div>
    <div
      v-else-if="store.waveRouteWaypoints.length >= 2"
      class="absolute bottom-20 left-1/2 -translate-x-1/2 z-20 glass-panel rounded-full px-4 py-1.5 flex items-center gap-2.5 text-xs font-semibold text-cyan-950 border-cyan-300"
    >
      <Route class="w-4 h-4 text-cyan-600" />
      <span>Волна отбора (TSP): <b>{{ store.waveRouteCells.length }}</b> точек ({{ store.waveRouteCells.join(' → ') }})</span>
      <button @click="store.clearPickRoute()" class="p-0.5 rounded-full hover:bg-cyan-200/60 cursor-pointer">
        <X class="w-3.5 h-3.5" />
      </button>
    </div>
    <div
      v-else-if="store.highlightedCells.length > 0"
      class="absolute bottom-20 left-1/2 -translate-x-1/2 z-20 glass-panel rounded-full px-4 py-1.5 flex items-center gap-2.5 text-xs font-semibold text-amber-950 border-amber-300"
    >
      <Route class="w-4 h-4 text-amber-600" />
      <span>Подсветка AI: <b class="font-mono">{{ store.highlightedCells.join(', ') }}</b></span>
      <button @click="store.clearPickRoute()" class="p-0.5 rounded-full hover:bg-amber-200/60 cursor-pointer">
        <X class="w-3.5 h-3.5" />
      </button>
    </div>

    <!-- Hover tooltip -->
    <div
      v-if="hoverLabel"
      class="pointer-events-none absolute bottom-32 left-1/2 -translate-x-1/2 z-20 glass-panel rounded-full px-3.5 py-1 text-xs font-medium text-slate-800"
    >
      {{ hoverLabel }}
    </div>

    <!-- Camera controls -->
    <div class="absolute bottom-4 left-1/2 -translate-x-1/2 z-20 glass-panel rounded-2xl px-2 py-1.5 flex items-center gap-1">
      <button
        type="button"
        @click="engine?.zoomStep(0.82)"
        class="p-2 rounded-xl hover:bg-slate-900/5 text-slate-700 cursor-pointer"
        title="Приблизить"
      >
        <Plus class="w-4 h-4" />
      </button>
      <button
        type="button"
        @click="engine?.zoomStep(1.2)"
        class="p-2 rounded-xl hover:bg-slate-900/5 text-slate-700 cursor-pointer"
        title="Отдалить"
      >
        <Minus class="w-4 h-4" />
      </button>
      <span class="w-px h-5 bg-slate-300/70 mx-0.5" />
      <button
        type="button"
        @click="engine?.rotateStep(-1)"
        class="p-2 rounded-xl hover:bg-slate-900/5 text-slate-700 cursor-pointer"
        title="Повернуть влево"
      >
        <RotateCcw class="w-4 h-4" />
      </button>
      <button
        type="button"
        @click="engine?.rotateStep(1)"
        class="p-2 rounded-xl hover:bg-slate-900/5 text-slate-700 cursor-pointer"
        title="Повернуть вправо"
      >
        <RotateCw class="w-4 h-4" />
      </button>
      <span class="w-px h-5 bg-slate-300/70 mx-0.5" />
      <button
        type="button"
        @click="engine?.resetView()"
        class="p-2 rounded-xl hover:bg-slate-900/5 text-slate-700 cursor-pointer"
        title="Сбросить камеру"
      >
        <LocateFixed class="w-4 h-4" />
      </button>
    </div>
  </div>
</template>
