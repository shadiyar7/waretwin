<script setup lang="ts">
import { computed, ref } from 'vue'
import { CheckCircle2, QrCode, ScanBarcode } from 'lucide-vue-next'
import { useWarehouseStore } from '../stores/warehouse'

const store = useWarehouseStore()
const mode = ref<'pick' | 'putaway'>('pick')
const scannedBarcode = ref('')

const pickTasks = computed(() =>
  (store.snapshot?.outbound_orders ?? []).filter((o) => o.status !== 'shipped'),
)
const putawayTasks = computed(() =>
  (store.snapshot?.asn_notices ?? []).filter((a) => a.status === 'arrived'),
)

function quickScan(code: string) {
  scannedBarcode.value = code
}
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-100 p-4 sm:p-6 flex justify-center">
    <div class="w-full max-w-md bg-white rounded-3xl border border-slate-200 shadow-xl overflow-hidden flex flex-col self-start">
      <!-- Handheld Header -->
      <div class="bg-slate-900 text-white p-4 space-y-3">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <ScanBarcode class="w-5 h-5 text-emerald-400" />
            <span class="font-bold text-sm">ТСД Терминал · WH-01</span>
          </div>
          <span class="text-[11px] px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 font-semibold">
            {{ store.wsConnected ? 'ONLINE' : 'OFFLINE' }}
          </span>
        </div>

        <div class="relative">
          <QrCode class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            v-model="scannedBarcode"
            placeholder="Скан штрихкода ячейки / заказа..."
            class="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-xs text-white placeholder-slate-400 font-mono"
          />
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
                {{ o.source_cell_code ?? 'STAGE' }} (сжать для скана)
              </button>
            </div>
            <button
              :disabled="store.busy"
              @click="store.advanceOrder(o.id, o.version)"
              class="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <CheckCircle2 class="w-4 h-4" />
              <span>Подтвердить шаг ({{ o.status }})</span>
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
              @click="store.putawayAsn(a.id, a.version)"
              class="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold cursor-pointer disabled:opacity-50"
            >
              Разместить в свободную ячейку
            </button>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
