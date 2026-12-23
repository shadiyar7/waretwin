<script setup lang="ts">
import { ref } from 'vue'
import { Eye, EyeOff, Flame, Grid2x2, History, Layers, Plus, Snowflake, Thermometer } from 'lucide-vue-next'
import { useWarehouseStore } from '../stores/warehouse'

const store = useWarehouseStore()
const showDispatchModal = ref(false)
const carrier = ref('Eurasia Logistics')
const plate = ref('KZ 905 FF 02')
const palletsTotal = ref(12)

async function submitDispatch() {
  if (!carrier.value.trim() || !plate.value.trim()) return
  await store.dispatchTruck(carrier.value.trim(), plate.value.trim(), palletsTotal.value)
  showDispatchModal.value = false
}
</script>

<template>
  <header class="absolute top-3 left-3 right-3 z-30 flex flex-wrap items-center justify-between gap-2 pointer-events-none">
    <!-- Left: Visual Mode Switcher & Camera Presets -->
    <div v-if="store.viewMode === '3d'" class="glass-panel rounded-2xl p-1 flex flex-wrap items-center gap-1 pointer-events-auto">
      <button
        type="button"
        @click="store.visualMode = 'zones'"
        class="px-2.5 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer"
        :class="store.visualMode === 'zones' ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-slate-900/5'"
      >
        <Layers class="w-3.5 h-3.5" />
        <span>Зоны</span>
      </button>
      <button
        type="button"
        @click="store.visualMode = 'heatmap'; store.roofCutaway = true"
        class="px-2.5 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer"
        :class="store.visualMode === 'heatmap' ? 'bg-rose-600 text-white' : 'text-slate-700 hover:bg-slate-900/5'"
      >
        <Flame class="w-3.5 h-3.5" />
        <span>ABC-теплокарта</span>
      </button>
      <button
        type="button"
        @click="store.visualMode = 'frozen'; store.roofCutaway = true"
        class="px-2.5 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer"
        :class="store.visualMode === 'frozen' ? 'bg-purple-600 text-white' : 'text-slate-700 hover:bg-slate-900/5'"
      >
        <Snowflake class="w-3.5 h-3.5" />
        <span>Карантин</span>
      </button>
      <button
        type="button"
        @click="store.visualMode = 'temperature'; store.roofCutaway = true"
        class="px-2.5 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer"
        :class="store.visualMode === 'temperature' ? 'bg-cyan-600 text-white' : 'text-slate-700 hover:bg-slate-900/5'"
      >
        <Thermometer class="w-3.5 h-3.5" />
        <span>Температура IoT</span>
      </button>

      <span class="hidden sm:inline-block w-px h-5 bg-slate-300/80 mx-1" />

      <div class="hidden sm:flex items-center gap-1 text-[11px] font-medium">
        <button @click="store.cameraPreset = 'iso'" class="px-2 py-1 rounded-lg hover:bg-slate-900/5 cursor-pointer" :class="store.cameraPreset === 'iso' ? 'bg-blue-50 text-blue-700 font-semibold' : 'text-slate-600'">Изо</button>
        <button @click="store.cameraPreset = 'top'" class="px-2 py-1 rounded-lg hover:bg-slate-900/5 cursor-pointer" :class="store.cameraPreset === 'top' ? 'bg-blue-50 text-blue-700 font-semibold' : 'text-slate-600'">План</button>
        <button @click="store.cameraPreset = 'docks'" class="px-2 py-1 rounded-lg hover:bg-slate-900/5 cursor-pointer" :class="store.cameraPreset === 'docks' ? 'bg-blue-50 text-blue-700 font-semibold' : 'text-slate-600'">Доки</button>
        <button @click="store.cameraPreset = 'aisle'; store.roofCutaway = true" class="px-2 py-1 rounded-lg hover:bg-slate-900/5 cursor-pointer" :class="store.cameraPreset === 'aisle' ? 'bg-blue-50 text-blue-700 font-semibold' : 'text-slate-600'">Аллея</button>
      </div>
    </div>
    <div v-else />

    <!-- Right: Roof Cutaway + 2D Toggle + Dispatch -->
    <div class="glass-panel rounded-2xl p-1.5 flex flex-wrap items-center gap-1.5 pointer-events-auto">
      <button
        v-if="store.viewMode === '3d'"
        type="button"
        @click="store.replayOpen = !store.replayOpen"
        class="px-3 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer"
        :class="store.replayOpen ? 'bg-indigo-600 text-white shadow-sm' : 'hover:bg-slate-900/5 text-slate-700'"
      >
        <History class="w-3.5 h-3.5" />
        <span>Реплей смены</span>
      </button>

      <button
        v-if="store.viewMode === '3d'"
        type="button"
        @click="store.roofCutaway = !store.roofCutaway"
        class="px-3 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer"
        :class="store.roofCutaway ? 'bg-blue-600 text-white shadow-sm' : 'hover:bg-slate-900/5 text-slate-700'"
      >
        <EyeOff v-if="store.roofCutaway" class="w-3.5 h-3.5" />
        <Eye v-else class="w-3.5 h-3.5" />
        <span>Срез крыши</span>
      </button>

      <button
        type="button"
        @click="store.viewMode = store.viewMode === '3d' ? '2d' : '3d'"
        class="px-3 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 hover:bg-slate-900/5 text-slate-700 transition cursor-pointer"
      >
        <Grid2x2 class="w-3.5 h-3.5" />
        <span>{{ store.viewMode === '3d' ? '2D-режим' : '3D-сцена' }}</span>
      </button>

      <button
        type="button"
        @click="showDispatchModal = true"
        class="px-3 py-1.5 rounded-xl text-xs font-semibold bg-slate-900 text-white hover:bg-slate-800 flex items-center gap-1.5 transition cursor-pointer"
      >
        <Plus class="w-3.5 h-3.5" />
        <span>Принять фуру</span>
      </button>
    </div>
  </header>

  <!-- Dispatch Truck Modal -->
  <div
    v-if="showDispatchModal"
    class="fixed inset-0 z-50 bg-slate-900/35 backdrop-blur-xs flex items-center justify-center p-4"
    @click.self="showDispatchModal = false"
  >
    <form @submit.prevent="submitDispatch" class="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-sm p-5 space-y-4">
      <h2 class="text-base font-bold text-slate-900">Направить новую фуру на склад</h2>
      <div class="space-y-3 text-xs">
        <label class="block space-y-1">
          <span class="font-medium text-slate-600">Перевозчик</span>
          <input v-model="carrier" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
        </label>
        <label class="block space-y-1">
          <span class="font-medium text-slate-600">Госномер</span>
          <input v-model="plate" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
        </label>
        <label class="block space-y-1">
          <span class="font-medium text-slate-600">Паллет в кузове</span>
          <input v-model.number="palletsTotal" type="number" min="1" max="40" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
        </label>
      </div>
      <div class="flex justify-end gap-2 pt-1">
        <button type="button" @click="showDispatchModal = false" class="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100 cursor-pointer">
          Отмена
        </button>
        <button type="submit" :disabled="store.busy" class="px-4 py-2 rounded-xl text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50 cursor-pointer">
          Создать рейс
        </button>
      </div>
    </form>
  </div>
</template>
