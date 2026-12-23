<script setup lang="ts">
import { onMounted } from 'vue'
import { AlertTriangle, Bot, RefreshCw, Zap } from 'lucide-vue-next'
import { useWarehouseStore } from '../stores/warehouse'

const store = useWarehouseStore()

onMounted(() => {
  void store.loadAnalytics()
})
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-50 p-4 sm:p-6 space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-slate-900">Аналитика и What-If Симулятор</h1>
        <p class="text-xs text-slate-500">Загрузка зон хранения, ABC-структура запасов, телеметрия роботов AGV и инъекция стресс-сценариев</p>
      </div>
      <button
        type="button"
        @click="store.loadAnalytics()"
        class="px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-100 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
      >
        <RefreshCw class="w-3.5 h-3.5" />
        <span>Обновить метрики</span>
      </button>
    </div>

    <!-- What-If Failure Injection Panel -->
    <div class="bg-slate-900 text-white rounded-2xl p-5 space-y-3">
      <div class="flex items-center justify-between gap-2">
        <div>
          <h2 class="text-sm font-bold flex items-center gap-2">
            <Zap class="w-4 h-4 text-amber-400" />
            <span>What-If & Failure Injection Симулятор (через Outbox → Kafka)</span>
          </h2>
          <p class="text-xs text-slate-400 mt-0.5">События реально записываются в PostgreSQL и мгновенно отражаются на 3D-сцене</p>
        </div>
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
        <button
          :disabled="store.busy"
          @click="store.runScenario('peak_wave')"
          class="rounded-xl bg-blue-600 hover:bg-blue-500 p-3 text-left transition cursor-pointer disabled:opacity-50"
        >
          <div class="font-bold">Пиковая волна заказов</div>
          <div class="text-[11px] text-blue-100 mt-0.5">+1 фура на подъезде и срочный заказ</div>
        </button>
        <button
          :disabled="store.busy"
          @click="store.runScenario('dock_fault')"
          class="rounded-xl bg-rose-600 hover:bg-rose-500 p-3 text-left transition cursor-pointer disabled:opacity-50"
        >
          <div class="font-bold flex items-center gap-1.5"><AlertTriangle class="w-3.5 h-3.5" />Поломка дока</div>
          <div class="text-[11px] text-rose-100 mt-0.5">Выводит свободные ворота в аварию/ТО</div>
        </button>
        <button
          :disabled="store.busy"
          @click="store.runScenario('agv_dispatch')"
          class="rounded-xl bg-emerald-600 hover:bg-emerald-500 p-3 text-left transition cursor-pointer disabled:opacity-50"
        >
          <div class="font-bold flex items-center gap-1.5"><Bot class="w-3.5 h-3.5" />Перенаправить флот AGV</div>
          <div class="text-[11px] text-emerald-100 mt-0.5">Запускает миссии роботов по аллеям</div>
        </button>
      </div>
    </div>

    <div v-if="store.analytics" class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <!-- Zone Utilization -->
      <div class="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
        <h3 class="text-sm font-bold text-slate-900">Заполненность зон A / B / C</h3>
        <div class="space-y-3">
          <div v-for="z in store.analytics.zones" :key="z.zone" class="space-y-1">
            <div class="flex justify-between text-xs">
              <span class="font-semibold text-slate-700">Зона {{ z.zone }} ({{ z.occupied_cells }}/{{ z.total_cells }} ячеек)</span>
              <span class="font-mono font-bold text-slate-900">{{ z.pct }}% · {{ z.units }} шт</span>
            </div>
            <div class="w-full h-3 rounded-full bg-slate-100 overflow-hidden">
              <div
                class="h-full rounded-full transition-all duration-500"
                :class="z.zone === 'A' ? 'bg-blue-600' : z.zone === 'B' ? 'bg-cyan-500' : 'bg-emerald-500'"
                :style="{ width: `${z.pct}%` }"
              />
            </div>
          </div>
        </div>
      </div>

      <!-- ABC Breakdown -->
      <div class="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
        <h3 class="text-sm font-bold text-slate-900">ABC-анализ запасов</h3>
        <div class="space-y-3">
          <div v-for="a in store.analytics.abc" :key="a.abc_class" class="space-y-1">
            <div class="flex justify-between text-xs">
              <span class="font-semibold text-slate-700">Класс {{ a.abc_class }} ({{ a.pallets }} паллет)</span>
              <span class="font-mono font-bold text-slate-900">{{ a.pct_units }}% · {{ a.units }} шт</span>
            </div>
            <div class="w-full h-3 rounded-full bg-slate-100 overflow-hidden">
              <div
                class="h-full rounded-full transition-all duration-500"
                :class="a.abc_class === 'A' ? 'bg-rose-500' : a.abc_class === 'B' ? 'bg-amber-500' : 'bg-sky-500'"
                :style="{ width: `${a.pct_units}%` }"
              />
            </div>
          </div>
        </div>
        <div class="pt-2 border-t border-slate-100 flex justify-between text-xs text-slate-500">
          <span>На карантине (заморожено): <b class="text-purple-700">{{ store.analytics.frozen_pallets }}</b></span>
          <span>Записей в Stock Ledger: <b class="text-slate-900">{{ store.analytics.movements_total }}</b></span>
        </div>
      </div>

      <!-- Order & ASN Funnels -->
      <div class="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
        <h3 class="text-sm font-bold text-slate-900">Воронка приёмок и отгрузок</h3>
        <div class="grid grid-cols-2 gap-3 text-xs">
          <div class="rounded-xl bg-slate-50 p-3 space-y-1">
            <div class="font-semibold text-slate-600">Приёмка (ASN)</div>
            <div class="flex justify-between"><span>Ожидаются</span><b>{{ store.analytics.asn_counts.expected }}</b></div>
            <div class="flex justify-between"><span>На рампе</span><b>{{ store.analytics.asn_counts.arrived }}</b></div>
            <div class="flex justify-between"><span>Размещены</span><b class="text-emerald-700">{{ store.analytics.asn_counts.putaway_done }}</b></div>
          </div>
          <div class="rounded-xl bg-slate-50 p-3 space-y-1">
            <div class="font-semibold text-slate-600">Заказы (Outbound)</div>
            <div class="flex justify-between"><span>Новые</span><b>{{ store.analytics.order_counts.new }}</b></div>
            <div class="flex justify-between"><span>В отборе</span><b>{{ store.analytics.order_counts.picking }}</b></div>
            <div class="flex justify-between"><span>Упакованы</span><b>{{ store.analytics.order_counts.packed }}</b></div>
            <div class="flex justify-between"><span>Отгружены</span><b class="text-emerald-700">{{ store.analytics.order_counts.shipped }}</b></div>
          </div>
        </div>
      </div>

      <!-- AGV Fleet Cards -->
      <div v-if="store.snapshot" class="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-bold text-slate-900">Флот роботов AGV / AMR</h3>
          <span class="text-xs text-slate-500">Всего миссий: <b>{{ store.analytics.agv_tasks_total }}</b></span>
        </div>
        <div class="grid grid-cols-2 gap-2.5">
          <div v-for="r in store.snapshot.agvs" :key="r.id" class="rounded-xl border border-slate-200 p-3 text-xs space-y-1">
            <div class="flex items-center justify-between font-bold">
              <span class="font-mono">{{ r.code }}</span>
              <span class="text-emerald-700">{{ r.battery_pct }}%</span>
            </div>
            <div class="text-[11px] text-slate-500 truncate">{{ r.current_task }}</div>
            <div class="text-[10px] font-mono text-slate-400">{{ r.status }} · {{ r.tasks_completed }} миссий</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
