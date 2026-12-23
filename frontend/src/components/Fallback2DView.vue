<script setup lang="ts">
import { ref } from 'vue'
import { useWarehouseStore } from '../stores/warehouse'

const store = useWarehouseStore()
const tab = ref<'pallets' | 'docks' | 'trucks'>('pallets')

function cellCode(cellId: number | null) {
  if (cellId === null) return 'STAGE'
  return store.snapshot?.cells.find((c) => c.id === cellId)?.code ?? `#${cellId}`
}
</script>

<template>
  <div v-if="store.snapshot" class="w-full h-full overflow-y-auto bg-slate-100 pt-24 pb-10 px-4 sm:px-6">
    <div class="max-w-5xl mx-auto space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2 bg-white rounded-2xl border border-slate-200 p-3">
        <div class="flex items-center gap-1.5 text-xs font-semibold">
          <button
            @click="tab = 'pallets'"
            class="px-3 py-1.5 rounded-xl cursor-pointer"
            :class="tab === 'pallets' ? 'bg-blue-600 text-white' : 'text-slate-600 hover:bg-slate-100'"
          >
            Паллеты ({{ store.snapshot.pallets.length }})
          </button>
          <button
            @click="tab = 'docks'"
            class="px-3 py-1.5 rounded-xl cursor-pointer"
            :class="tab === 'docks' ? 'bg-blue-600 text-white' : 'text-slate-600 hover:bg-slate-100'"
          >
            Доки ({{ store.snapshot.docks.length }})
          </button>
          <button
            @click="tab = 'trucks'"
            class="px-3 py-1.5 rounded-xl cursor-pointer"
            :class="tab === 'trucks' ? 'bg-blue-600 text-white' : 'text-slate-600 hover:bg-slate-100'"
          >
            Фуры ({{ store.snapshot.trucks.length }})
          </button>
        </div>
        <span class="text-xs text-slate-500">2D-режим совместимости (WebGL-независимый)</span>
      </div>

      <!-- Pallets Table -->
      <div v-if="tab === 'pallets'" class="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
        <table class="w-full text-left text-xs">
          <thead class="border-b border-slate-200 bg-slate-50 text-slate-500">
            <tr>
              <th class="py-2.5 px-4">Код</th>
              <th class="py-2.5 px-4">SKU / Товар</th>
              <th class="py-2.5 px-4">Кол-во</th>
              <th class="py-2.5 px-4">Ячейка</th>
              <th class="py-2.5 px-4">Версия</th>
              <th class="py-2.5 px-4">Действие</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="p in store.snapshot.pallets" :key="p.id" class="hover:bg-slate-50">
              <td class="py-2.5 px-4 font-mono font-semibold">{{ p.code }}</td>
              <td class="py-2.5 px-4">
                <span class="font-mono text-slate-500">{{ p.sku }}</span> · {{ p.sku_name }}
              </td>
              <td class="py-2.5 px-4 tabular-nums">{{ p.qty }}</td>
              <td class="py-2.5 px-4 font-mono text-blue-700 font-semibold">{{ cellCode(p.cell_id) }}</td>
              <td class="py-2.5 px-4 font-mono text-slate-400">v{{ p.version }}</td>
              <td class="py-2.5 px-4">
                <button
                  @click="store.selection = { kind: 'pallet', id: p.id }"
                  class="px-2.5 py-1 rounded-lg bg-blue-50 text-blue-700 font-semibold hover:bg-blue-100 cursor-pointer"
                >
                  Переместить
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Docks Grid -->
      <div v-else-if="tab === 'docks'" class="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div
          v-for="d in store.snapshot.docks"
          :key="d.id"
          @click="store.selection = { kind: 'dock', id: d.id }"
          class="bg-white rounded-2xl border border-slate-200 p-4 space-y-2 cursor-pointer hover:border-blue-400"
        >
          <div class="flex items-center justify-between">
            <span class="font-bold text-sm">{{ d.code }}</span>
            <span class="text-xs px-2 py-0.5 rounded-full bg-slate-100 font-semibold">{{ d.status }}</span>
          </div>
          <div class="text-xs text-slate-500">Версия: v{{ d.version }}</div>
        </div>
      </div>

      <!-- Trucks Table -->
      <div v-else class="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
        <table class="w-full text-left text-xs">
          <thead class="border-b border-slate-200 bg-slate-50 text-slate-500">
            <tr>
              <th class="py-2.5 px-4">Рейс</th>
              <th class="py-2.5 px-4">Перевозчик</th>
              <th class="py-2.5 px-4">Номер</th>
              <th class="py-2.5 px-4">Этап</th>
              <th class="py-2.5 px-4">Действие</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="t in store.snapshot.trucks" :key="t.id">
              <td class="py-2.5 px-4 font-mono font-semibold">{{ t.code }}</td>
              <td class="py-2.5 px-4">{{ t.carrier }}</td>
              <td class="py-2.5 px-4 font-mono">{{ t.plate }}</td>
              <td class="py-2.5 px-4 font-semibold text-blue-700">{{ t.status }}</td>
              <td class="py-2.5 px-4">
                <button
                  @click="store.advanceTruck(t.id, t.version)"
                  class="px-2.5 py-1 rounded-lg bg-blue-600 text-white font-semibold hover:bg-blue-700 cursor-pointer"
                >
                  Следующий этап
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
