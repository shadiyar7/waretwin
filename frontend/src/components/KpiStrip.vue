<script setup lang="ts">
import { useWarehouseStore } from '../stores/warehouse'

const store = useWarehouseStore()
</script>

<template>
  <section
    v-if="store.snapshot"
    class="absolute top-16 left-3 z-20 grid grid-cols-2 sm:grid-cols-4 gap-2 pointer-events-auto max-w-[calc(100%-360px)]"
  >
    <div class="glass-panel rounded-2xl px-3.5 py-2.5 min-w-[110px]">
      <div class="text-[11px] font-medium text-slate-500">Заполнение</div>
      <div class="text-lg font-bold tabular-nums text-slate-900">{{ store.snapshot.kpis.occupancy_pct }}%</div>
      <div class="text-[11px] text-slate-500">{{ store.snapshot.kpis.occupied_cells }} / {{ store.snapshot.kpis.total_cells }} ячеек</div>
    </div>

    <div class="glass-panel rounded-2xl px-3.5 py-2.5 min-w-[110px]">
      <div class="text-[11px] font-medium text-slate-500">Свободные доки</div>
      <div class="text-lg font-bold tabular-nums text-emerald-600">
        {{ store.snapshot.kpis.free_docks }} / {{ store.snapshot.kpis.total_docks }}
      </div>
      <div class="text-[11px] text-slate-500">Ворота приёмки</div>
    </div>

    <div class="glass-panel rounded-2xl px-3.5 py-2.5 min-w-[110px]">
      <div class="text-[11px] font-medium text-slate-500">Активные фуры</div>
      <div class="text-lg font-bold tabular-nums text-blue-600">{{ store.snapshot.kpis.active_trucks }}</div>
      <div class="text-[11px] text-slate-500">Роботов AGV: {{ store.snapshot.agvs.length }}</div>
    </div>

    <div class="glass-panel rounded-2xl px-3.5 py-2.5 min-w-[110px]">
      <div class="text-[11px] font-medium text-slate-500">Единиц товара</div>
      <div class="text-lg font-bold tabular-nums text-slate-900">{{ store.snapshot.kpis.total_units }}</div>
      <div class="text-[11px] text-slate-500">{{ store.snapshot.pallets.length }} паллет</div>
    </div>
  </section>
</template>
