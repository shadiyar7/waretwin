<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Box,
  PackagePlus,
  RefreshCw,
  Route,
  Send,
  Sparkles,
  TrendingDown,
} from 'lucide-vue-next'
import { wmsApi } from '../api/client'
import { useWarehouseStore } from '../stores/warehouse'
import type {
  CopilotResponse,
  SafetyStockItem,
  SlottingRecommendation,
  WaveRouteResponse,
} from '../types/wms'

const store = useWarehouseStore()
const router = useRouter()

const loading = ref(false)
const wave = ref<WaveRouteResponse | null>(null)
const slotting = ref<SlottingRecommendation[]>([])
const safetyStock = ref<SafetyStockItem[]>([])

const question = ref('')
const asking = ref(false)
const copilotReply = ref<CopilotResponse | null>(null)

const quickPrompts = [
  'Какие срочные заказы на отбор?',
  'Какие партии скоро истекут (FEFO)?',
  'Есть ли дефицит по запасам?',
  'Покажи паллеты на карантине',
  'Как работают роботы AGV?',
  'Дай советы по слоттингу',
]

async function refreshAll() {
  loading.value = true
  try {
    const [w, s, ss] = await Promise.all([
      wmsApi.computeWaveRoute(),
      wmsApi.getSlotting(),
      wmsApi.getSafetyStock(),
    ])
    wave.value = w
    slotting.value = s
    safetyStock.value = ss
  } catch (err) {
    store.toast = {
      id: Date.now(),
      tone: 'error',
      text: err instanceof Error ? err.message : 'Ошибка загрузки AI-модуля',
    }
  } finally {
    loading.value = false
  }
}

function showWaveIn3D() {
  if (!wave.value || wave.value.waypoints.length < 2) return
  store.showWaveIn3D(wave.value.waypoints, wave.value.stop_cells)
  void router.push('/')
}

async function applySlottingMove(rec: SlottingRecommendation) {
  await store.movePallet(rec.pallet_id, rec.to_cell_id, rec.pallet_version)
  await refreshAll()
}

async function createReplenishmentAsn(item: SafetyStockItem) {
  const qty = Math.max(10, item.recommended_order_qty || 20)
  await store.createAsn(`AI-Auto (${item.abc_class})`, item.sku, item.sku_name, qty)
  await refreshAll()
}

async function sendPrompt(text?: string) {
  const q = (text ?? question.value).trim()
  if (!q) return
  question.value = q
  asking.value = true
  try {
    copilotReply.value = await wmsApi.askCopilot(q)
  } catch (err) {
    store.toast = {
      id: Date.now(),
      tone: 'error',
      text: err instanceof Error ? err.message : 'Ошибка AI Copilot',
    }
  } finally {
    asking.value = false
  }
}

function highlightCopilotCells() {
  if (!copilotReply.value?.highlight_cells.length) return
  store.highlightCellsIn3D(copilotReply.value.highlight_cells)
  void router.push('/')
}

onMounted(() => {
  void refreshAll()
  void sendPrompt('Какие срочные заказы на отбор?')
})
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-50 p-4 sm:p-6 space-y-5">
    <!-- Header -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-slate-900 flex items-center gap-2">
          <Sparkles class="w-5 h-5 text-cyan-600" />
          <span>AI-Оптимизация и Операционный Copilot</span>
        </h1>
        <p class="text-xs text-slate-500">
          TSP-маршрутизация волны отбора, ABC-слоттинг с учётом зон/веса, прогноз Safety Stock и живой AI-ассистент смены
        </p>
      </div>
      <button
        type="button"
        :disabled="loading"
        @click="refreshAll"
        class="px-3.5 py-2 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
      >
        <RefreshCw class="w-3.5 h-3.5" :class="loading ? 'animate-spin' : ''" />
        <span>Пересчитать AI</span>
      </button>
    </div>

    <!-- Top Grid: Wave Picking Optimizer + AI Ops Copilot -->
    <div class="grid grid-cols-1 xl:grid-cols-2 gap-5">
      <!-- Wave Picking Optimizer -->
      <section class="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
        <div class="flex items-start justify-between gap-3">
          <div>
            <h2 class="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Route class="w-4 h-4 text-cyan-600" />
              <span>Wave Picking Optimizer (TSP + 2-opt)</span>
            </h2>
            <p class="text-[11px] text-slate-500 mt-0.5">
              Оптимизация обхода всех активных заказов (new / picking) по проходам склада
            </p>
          </div>
          <button
            type="button"
            :disabled="!wave || wave.stops.length === 0"
            @click="showWaveIn3D"
            class="px-3.5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-40 shrink-0"
          >
            <Box class="w-3.5 h-3.5" />
            <span>Показать волну в 3D</span>
          </button>
        </div>

        <div v-if="wave && wave.stops.length > 0" class="space-y-4">
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            <div class="rounded-xl bg-slate-50 border border-slate-100 p-3">
              <div class="text-[10px] text-slate-500">Без оптимизации</div>
              <div class="text-base font-bold text-slate-800 font-mono">{{ wave.naive_distance_m }} м</div>
            </div>
            <div class="rounded-xl bg-cyan-50 border border-cyan-100 p-3">
              <div class="text-[10px] text-cyan-700">Маршрут TSP</div>
              <div class="text-base font-bold text-cyan-900 font-mono">{{ wave.optimized_distance_m }} м</div>
            </div>
            <div class="rounded-xl bg-emerald-50 border border-emerald-100 p-3">
              <div class="text-[10px] text-emerald-700 flex items-center gap-1">
                <TrendingDown class="w-3 h-3" /> Экономия
              </div>
              <div class="text-base font-bold text-emerald-800 font-mono">-{{ wave.saved_pct }}%</div>
            </div>
            <div class="rounded-xl bg-slate-50 border border-slate-100 p-3">
              <div class="text-[10px] text-slate-500">Оценка времени</div>
              <div class="text-base font-bold text-slate-800 font-mono">~{{ wave.estimated_time_min }} мин</div>
            </div>
          </div>

          <div class="space-y-1.5 max-h-56 overflow-y-auto pr-1">
            <div
              v-for="(s, idx) in wave.stops"
              :key="s.order_id"
              class="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-50 border border-slate-100 text-xs"
            >
              <div class="flex items-center gap-2.5 min-w-0">
                <span class="w-5 h-5 rounded-full bg-cyan-600 text-white text-[10px] font-bold flex items-center justify-center shrink-0">
                  {{ idx + 1 }}
                </span>
                <div class="truncate">
                  <span class="font-mono font-bold text-slate-900">{{ s.order_code }}</span>
                  <span class="text-slate-500"> · {{ s.sku }} ({{ s.qty }} шт) · {{ s.customer }}</span>
                </div>
              </div>
              <div class="flex items-center gap-2 shrink-0">
                <span class="font-mono font-semibold text-blue-700">{{ s.cell_code }}</span>
                <span class="text-[10px] text-slate-400">+{{ s.distance_from_prev_m }}м</span>
              </div>
            </div>
          </div>
        </div>
        <div v-else class="text-xs text-slate-500 py-8 text-center bg-slate-50 rounded-xl border border-dashed border-slate-200">
          Нет активных заказов (new / picking) для построения волны. Создайте заказ на экране «Заказы и Отбор».
        </div>
      </section>

      <!-- AI Ops Copilot -->
      <section class="bg-white rounded-2xl border border-slate-200 p-5 flex flex-col gap-3">
        <div>
          <h2 class="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Bot class="w-4 h-4 text-indigo-600" />
            <span>AI Ops Copilot (живые данные БД)</span>
          </h2>
          <p class="text-[11px] text-slate-500 mt-0.5">
            Задайте вопрос о срочных заказах, FEFO-партиях, дефицитах, карантине или работе флота AGV
          </p>
        </div>

        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="p in quickPrompts"
            :key="p"
            type="button"
            @click="sendPrompt(p)"
            class="px-2.5 py-1 rounded-full bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-[11px] font-medium text-slate-600 cursor-pointer transition"
          >
            {{ p }}
          </button>
        </div>

        <form @submit.prevent="sendPrompt()" class="flex gap-2">
          <input
            v-model="question"
            type="text"
            placeholder="Например: Какие партии скоро истекут?"
            class="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
          />
          <button
            type="submit"
            :disabled="asking || !question.trim()"
            class="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <Send class="w-3.5 h-3.5" />
            <span>Спросить</span>
          </button>
        </form>

        <div v-if="copilotReply" class="rounded-xl bg-indigo-50/70 border border-indigo-100 p-3.5 space-y-2.5 text-xs flex-1">
          <div class="whitespace-pre-line text-slate-800 leading-relaxed">{{ copilotReply.answer }}</div>
          <div v-if="copilotReply.suggested_action" class="text-[11px] text-indigo-800 bg-white/80 rounded-lg px-2.5 py-1.5 border border-indigo-100">
            <b>Рекомендация:</b> {{ copilotReply.suggested_action }}
          </div>
          <div v-if="copilotReply.highlight_cells.length > 0" class="flex flex-wrap items-center justify-between gap-2 pt-1">
            <span class="text-[11px] text-slate-600">
              Ячейки: <b class="font-mono text-amber-800">{{ copilotReply.highlight_cells.join(', ') }}</b>
            </span>
            <button
              type="button"
              @click="highlightCopilotCells"
              class="px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-[11px] font-semibold flex items-center gap-1 cursor-pointer"
            >
              <Box class="w-3.5 h-3.5" />
              <span>Подсветить ячейки в 3D</span>
            </button>
          </div>
        </div>
      </section>
    </div>

    <!-- AI Slotting Recommendations -->
    <section class="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
      <div>
        <h2 class="text-sm font-bold text-slate-900">AI Slotting — рекомендации по перестановке</h2>
        <p class="text-[11px] text-slate-500">
          Поиск ходовых паллет (класс A или частые движения) в глубине/верхних ярусах с подбором ближайшей совместимой ячейки
        </p>
      </div>

      <div v-if="slotting.length > 0" class="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <div
          v-for="r in slotting"
          :key="`${r.pallet_id}-${r.to_cell_id}`"
          class="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 flex flex-col justify-between gap-2.5"
        >
          <div class="space-y-1">
            <div class="flex items-center justify-between gap-2 text-xs">
              <div class="flex items-center gap-2 font-bold text-slate-900">
                <span class="font-mono">{{ r.pallet_code }}</span>
                <span class="px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 text-[10px]">{{ r.abc_class }}</span>
                <span class="text-slate-500 font-normal truncate">{{ r.sku_name }}</span>
              </div>
              <span class="text-[11px] font-semibold text-emerald-700 shrink-0">-{{ r.estimated_meters_saved_week }} м/нед</span>
            </div>
            <p class="text-[11px] text-slate-600">{{ r.reason }}</p>
          </div>
          <div class="flex items-center justify-between gap-2 pt-1">
            <div class="flex items-center gap-1.5 font-mono text-xs font-bold">
              <span class="px-2 py-0.5 rounded bg-slate-200 text-slate-700">{{ r.from_cell }}</span>
              <ArrowRight class="w-3.5 h-3.5 text-slate-400" />
              <span class="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800">{{ r.to_cell }}</span>
            </div>
            <button
              type="button"
              :disabled="store.busy"
              @click="applySlottingMove(r)"
              class="px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-[11px] font-semibold cursor-pointer disabled:opacity-50"
            >
              Применить перестановку
            </button>
          </div>
        </div>
      </div>
      <div v-else class="text-xs text-slate-500 py-6 text-center bg-slate-50 rounded-xl border border-dashed border-slate-200">
        Размещение паллет уже оптимально — горячие SKU находятся в ближней зоне отгрузки.
      </div>
    </section>

    <!-- Safety Stock Forecast -->
    <section class="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
      <div class="px-5 py-4 border-b border-slate-100">
        <h2 class="text-sm font-bold text-slate-900 flex items-center gap-2">
          <AlertTriangle class="w-4 h-4 text-amber-500" />
          <span>Прогноз неснижаемого запаса (Safety Stock)</span>
        </h2>
      </div>
      <table class="w-full text-left text-xs min-w-[760px]">
        <thead class="bg-slate-50 border-b border-slate-200 text-slate-500">
          <tr>
            <th class="py-2.5 px-4">SKU / Товар</th>
            <th class="py-2.5 px-4">Класс / Режим</th>
            <th class="py-2.5 px-4 text-right">Остаток</th>
            <th class="py-2.5 px-4 text-right">Порог</th>
            <th class="py-2.5 px-4 text-right">Дней запаса</th>
            <th class="py-2.5 px-4">Статус</th>
            <th class="py-2.5 px-4 text-right">Пополнение</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="item in safetyStock" :key="item.sku" class="hover:bg-slate-50/70">
            <td class="py-2.5 px-4">
              <div class="font-mono font-bold text-slate-900">{{ item.sku }}</div>
              <div class="text-[11px] text-slate-500">{{ item.sku_name }}</div>
            </td>
            <td class="py-2.5 px-4">
              <span class="px-1.5 py-0.5 rounded bg-slate-100 font-semibold text-[10px] mr-1">{{ item.abc_class }}</span>
              <span class="text-[11px] text-slate-500">{{ item.storage_regime }}</span>
            </td>
            <td class="py-2.5 px-4 text-right font-mono font-bold text-slate-900">{{ item.current_qty }} шт</td>
            <td class="py-2.5 px-4 text-right font-mono text-slate-500">{{ item.threshold_qty }} шт</td>
            <td class="py-2.5 px-4 text-right font-mono">{{ item.days_of_cover }} дн</td>
            <td class="py-2.5 px-4">
              <span
                class="px-2 py-0.5 rounded-full text-[11px] font-semibold"
                :class="item.status === 'critical'
                  ? 'bg-rose-50 text-rose-700'
                  : item.status === 'warning'
                    ? 'bg-amber-50 text-amber-700'
                    : 'bg-emerald-50 text-emerald-700'"
              >
                {{ item.status === 'critical' ? 'Критично' : item.status === 'warning' ? 'Внимание' : 'Норма' }}
              </span>
            </td>
            <td class="py-2.5 px-4 text-right">
              <button
                v-if="item.status !== 'ok'"
                type="button"
                :disabled="store.busy"
                @click="createReplenishmentAsn(item)"
                class="px-2.5 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
              >
                <PackagePlus class="w-3.5 h-3.5" />
                <span>Создать ASN-дозакупку ({{ item.recommended_order_qty }})</span>
              </button>
              <span v-else class="text-[11px] text-slate-400">Достаточно</span>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>
