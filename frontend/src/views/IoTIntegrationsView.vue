<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  AlertOctagon,
  Camera,
  CheckCircle2,
  Cpu,
  PlugZap,
  RefreshCw,
  Thermometer,
} from 'lucide-vue-next'
import { wmsApi } from '../api/client'
import { useWarehouseStore } from '../stores/warehouse'
import type { GateAnprLog, IntegrationConnector, IotSensor } from '../types/wms'

const store = useWarehouseStore()
const router = useRouter()

const sensors = ref<IotSensor[]>([])
const anprLogs = ref<GateAnprLog[]>([])
const connectors = ref<IntegrationConnector[]>([])
const busy = ref(false)

const anprPlate = ref('KZ 911 IO 02')
const anprCarrier = ref('SilkRoad ColdLine')
const anprDirection = ref<'in' | 'out'>('in')

async function loadAll() {
  try {
    const [s, a, c] = await Promise.all([
      wmsApi.listSensors(),
      wmsApi.listAnpr(),
      wmsApi.listIntegrations(),
    ])
    sensors.value = s
    anprLogs.value = a
    connectors.value = c
  } catch (err) {
    store.toast = {
      id: Date.now(),
      tone: 'error',
      text: err instanceof Error ? err.message : 'Ошибка загрузки IoT/интеграций',
    }
  }
}

async function triggerOverheat(sensor: IotSensor) {
  busy.value = true
  try {
    const overheat = Number((sensor.max_temp_c + 8.5).toFixed(1))
    await wmsApi.postTelemetry(sensor.code, overheat, 72.0)
    await loadAll()
    await store.loadSnapshot()
    store.toast = {
      id: Date.now(),
      tone: 'error',
      text: `Alert: ${sensor.code} перегрев ${overheat}°C!`,
    }
  } finally {
    busy.value = false
  }
}

async function restoreNormal(sensor: IotSensor) {
  busy.value = true
  try {
    const normal = Number(((sensor.min_temp_c + sensor.max_temp_c) / 2).toFixed(1))
    await wmsApi.postTelemetry(sensor.code, normal, 48.0)
    await loadAll()
    await store.loadSnapshot()
    store.toast = {
      id: Date.now(),
      tone: 'success',
      text: `Норма: ${sensor.code} → ${normal}°C`,
    }
  } finally {
    busy.value = false
  }
}

function viewTempIn3D() {
  store.visualMode = 'temperature'
  store.roofCutaway = true
  void router.push('/')
}

async function submitAnpr() {
  if (!anprPlate.value.trim()) return
  busy.value = true
  try {
    const res = await wmsApi.simulateAnpr(anprPlate.value.trim(), anprCarrier.value.trim(), anprDirection.value)
    await loadAll()
    await store.loadSnapshot()
    store.toast = {
      id: Date.now(),
      tone: 'success',
      text: `ANPR: ${res.plate} → ${res.assigned_dock_code ?? 'ожидание'}`,
    }
  } catch (err) {
    store.toast = {
      id: Date.now(),
      tone: 'error',
      text: err instanceof Error ? err.message : 'Ошибка ANPR',
    }
  } finally {
    busy.value = false
  }
}

async function toggleConnector(c: IntegrationConnector) {
  busy.value = true
  try {
    await wmsApi.toggleIntegration(c.id, !c.enabled)
    await loadAll()
  } catch (err) {
    store.toast = {
      id: Date.now(),
      tone: 'error',
      text: err instanceof Error ? err.message : 'Недостаточно прав для переключения канала',
    }
  } finally {
    busy.value = false
  }
}

async function syncNow(c: IntegrationConnector) {
  busy.value = true
  try {
    const res = await wmsApi.syncIntegration(c.id)
    await loadAll()
    await store.loadSnapshot()
    store.toast = {
      id: Date.now(),
      tone: 'success',
      text: res.message,
    }
  } catch (err) {
    store.toast = {
      id: Date.now(),
      tone: 'error',
      text: err instanceof Error ? err.message : 'Ошибка синхронизации',
    }
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  void loadAll()
})
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-50 p-4 sm:p-6 space-y-5">
    <!-- Header -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-slate-900 flex items-center gap-2">
          <Cpu class="w-5 h-5 text-emerald-600" />
          <span>IoT-Телеметрия, ANPR КПП и Интеграции</span>
        </h1>
        <p class="text-xs text-slate-500">
          Контроль холодовой цепи в реальном времени, распознавание госномеров на воротах и коннекторы 1С / маркетплейсов
        </p>
      </div>
      <div class="flex items-center gap-2">
        <button
          type="button"
          @click="viewTempIn3D"
          class="px-3.5 py-2 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-200 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <Thermometer class="w-4 h-4" />
          <span>Температура в 3D</span>
        </button>
        <button
          type="button"
          @click="loadAll"
          class="px-3 py-2 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-xs font-semibold text-slate-700 flex items-center gap-1.5 cursor-pointer"
        >
          <RefreshCw class="w-3.5 h-3.5" />
          <span>Обновить</span>
        </button>
      </div>
    </div>

    <!-- IoT Sensors -->
    <section class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div
        v-for="s in sensors"
        :key="s.id"
        class="bg-white rounded-2xl border p-4 space-y-3 transition"
        :class="s.status === 'alert' ? 'border-rose-400 ring-2 ring-rose-500/20' : 'border-slate-200'"
      >
        <div class="flex items-start justify-between gap-2">
          <div>
            <div class="text-xs font-bold text-slate-900 font-mono">{{ s.code }} · Зона {{ s.zone_code }}</div>
            <div class="text-[11px] text-slate-500">Норма: {{ s.min_temp_c }}°C … {{ s.max_temp_c }}°C</div>
          </div>
          <span
            class="px-2 py-0.5 rounded-full text-[11px] font-bold flex items-center gap-1"
            :class="s.status === 'alert' ? 'bg-rose-100 text-rose-700' : 'bg-emerald-50 text-emerald-700'"
          >
            <AlertOctagon v-if="s.status === 'alert'" class="w-3 h-3" />
            <CheckCircle2 v-else class="w-3 h-3" />
            {{ s.status === 'alert' ? 'ALERT' : 'OK' }}
          </span>
        </div>

        <div class="flex items-baseline justify-between">
          <div class="text-3xl font-bold font-mono" :class="s.status === 'alert' ? 'text-rose-600' : 'text-slate-900'">
            {{ s.temperature_c > 0 ? '+' : '' }}{{ s.temperature_c }}°C
          </div>
          <div class="text-xs text-slate-500">Влажность: <b>{{ s.humidity_pct }}%</b></div>
        </div>

        <div class="flex gap-2">
          <button
            type="button"
            :disabled="busy"
            @click="triggerOverheat(s)"
            class="flex-1 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-[11px] font-semibold cursor-pointer disabled:opacity-50"
          >
            Тест перегрева (Alert)
          </button>
          <button
            type="button"
            :disabled="busy"
            @click="restoreNormal(s)"
            class="flex-1 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-[11px] font-semibold cursor-pointer disabled:opacity-50"
          >
            Норма
          </button>
        </div>
      </div>
    </section>

    <!-- ANPR Gate Camera Simulator + Log -->
    <section class="grid grid-cols-1 xl:grid-cols-3 gap-5">
      <form @submit.prevent="submitAnpr" class="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
        <h2 class="text-sm font-bold text-slate-900 flex items-center gap-2">
          <Camera class="w-4 h-4 text-blue-600" />
          <span>Симулятор ANPR-камеры КПП</span>
        </h2>
        <p class="text-[11px] text-slate-500">
          Распознавание номера фуры автоматически открывает шлагбаум и назначает свободный док.
        </p>
        <div class="space-y-2.5 text-xs">
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">Госномер</span>
            <input v-model="anprPlate" required class="w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm uppercase" />
          </label>
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">Перевозчик</span>
            <input v-model="anprCarrier" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          </label>
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">Направление</span>
            <select v-model="anprDirection" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white">
              <option value="in">Въезд (назначить док)</option>
              <option value="out">Выезд (освободить док)</option>
            </select>
          </label>
        </div>
        <button
          type="submit"
          :disabled="busy"
          class="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold cursor-pointer disabled:opacity-50"
        >
          Пропустить через КПП
        </button>
      </form>

      <div class="xl:col-span-2 bg-white rounded-2xl border border-slate-200 overflow-x-auto">
        <div class="px-5 py-3.5 border-b border-slate-100">
          <h2 class="text-sm font-bold text-slate-900">Журнал проездов ANPR</h2>
        </div>
        <table class="w-full text-left text-xs min-w-[540px]">
          <thead class="bg-slate-50 border-b border-slate-200 text-slate-500">
            <tr>
              <th class="py-2.5 px-4">Госномер</th>
              <th class="py-2.5 px-4">Перевозчик</th>
              <th class="py-2.5 px-4">Направление</th>
              <th class="py-2.5 px-4">Точность</th>
              <th class="py-2.5 px-4">Док / Рейс</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="l in anprLogs" :key="l.id" class="hover:bg-slate-50">
              <td class="py-2.5 px-4 font-mono font-bold text-slate-900">{{ l.plate }}</td>
              <td class="py-2.5 px-4 text-slate-600">{{ l.carrier }}</td>
              <td class="py-2.5 px-4">
                <span
                  class="px-2 py-0.5 rounded-full text-[11px] font-semibold"
                  :class="l.direction === 'in' ? 'bg-blue-50 text-blue-700' : 'bg-slate-100 text-slate-700'"
                >
                  {{ l.direction === 'in' ? 'Въезд' : 'Выезд' }}
                </span>
              </td>
              <td class="py-2.5 px-4 font-mono">{{ l.confidence_pct }}%</td>
              <td class="py-2.5 px-4 font-mono text-emerald-700 font-semibold">
                {{ l.assigned_dock_code ?? '—' }} {{ l.truck_code ? `(${l.truck_code})` : '' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- External Integration Connectors -->
    <section class="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
      <h2 class="text-sm font-bold text-slate-900 flex items-center gap-2">
        <PlugZap class="w-4 h-4 text-indigo-600" />
        <span>Коннекторы ERP, Маркетплейсов и Уведомлений</span>
      </h2>
      <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5">
        <div
          v-for="c in connectors"
          :key="c.id"
          class="rounded-xl border border-slate-200 p-4 space-y-3 bg-slate-50/50"
        >
          <div class="flex items-start justify-between gap-2">
            <div>
              <div class="text-xs font-bold text-slate-900">{{ c.name }}</div>
              <div class="text-[10px] font-mono text-slate-500">{{ c.code }} · {{ c.category }}</div>
            </div>
            <button
              type="button"
              :disabled="busy"
              @click="toggleConnector(c)"
              class="px-2 py-0.5 rounded-full text-[10px] font-bold cursor-pointer"
              :class="c.enabled ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-600'"
            >
              {{ c.enabled ? 'ВКЛ' : 'ВЫКЛ' }}
            </button>
          </div>
          <div class="text-[11px] text-slate-600 truncate">{{ c.last_message }}</div>
          <div class="flex items-center justify-between pt-1">
            <span class="text-[10px] text-slate-500">Событий: <b>{{ c.events_synced }}</b></span>
            <button
              type="button"
              :disabled="busy || !c.enabled"
              @click="syncNow(c)"
              class="px-3 py-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-[11px] font-semibold cursor-pointer disabled:opacity-40"
            >
              Синхронизировать
            </button>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
