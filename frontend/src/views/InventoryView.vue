<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRightLeft, Printer, Search, Snowflake } from 'lucide-vue-next'
import LabelPrintModal from '../components/LabelPrintModal.vue'
import { useWarehouseStore } from '../stores/warehouse'
import type { Pallet, StorageCell } from '../types/wms'

const store = useWarehouseStore()
const activeTab = ref<'grid' | 'pallets' | 'ledger'>('grid')
const search = ref('')
const zoneFilter = ref<string>('ALL')
const moveTargetPallet = ref<Pallet | null>(null)
const moveTargetCellId = ref<number | null>(null)
const labelPalletId = ref<number | null>(null)

const cells = computed(() => store.snapshot?.cells ?? [])
const pallets = computed(() => store.snapshot?.pallets ?? [])
const movements = computed(() => store.snapshot?.stock_movements ?? [])

const palletByCellId = computed(() => {
  const m = new Map<number, Pallet>()
  for (const p of pallets.value) {
    if (p.cell_id !== null) m.set(p.cell_id, p)
  }
  return m
})

const cellById = computed(() => new Map(cells.value.map((c) => [c.id, c])))

const filteredPallets = computed(() => {
  const q = search.value.trim().toLowerCase()
  return pallets.value.filter((p) => {
    const cell = p.cell_id ? cellById.value.get(p.cell_id) : undefined
    if (zoneFilter.value !== 'ALL' && cell?.zone !== zoneFilter.value) return false
    if (!q) return true
    return (
      p.code.toLowerCase().includes(q) ||
      p.sku.toLowerCase().includes(q) ||
      p.sku_name.toLowerCase().includes(q) ||
      p.lot_number.toLowerCase().includes(q) ||
      (cell?.code.toLowerCase().includes(q) ?? false)
    )
  })
})

function cellsInZone(zone: string): StorageCell[] {
  return cells.value.filter((c) => c.zone === zone)
}

function openMoveModal(p: Pallet) {
  moveTargetPallet.value = p
  moveTargetCellId.value = store.freeCells[0]?.id ?? null
}

async function confirmMove() {
  if (!moveTargetPallet.value || !moveTargetCellId.value) return
  await store.movePallet(moveTargetPallet.value.id, moveTargetCellId.value, moveTargetPallet.value.version)
  moveTargetPallet.value = null
}
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-50 p-4 sm:p-6 space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-slate-900">Остатки, Стеллажи и Журнал (Stock Ledger)</h1>
        <p class="text-xs text-slate-500">2D-матрица 72 ячеек (в стиле ShelfGrid), управление партиями/карантином и аудит движений</p>
      </div>
      <div class="inline-flex rounded-xl bg-white border border-slate-200 p-1 text-xs font-semibold">
        <button @click="activeTab = 'grid'" class="px-3 py-1.5 rounded-lg cursor-pointer" :class="activeTab === 'grid' ? 'bg-blue-600 text-white' : 'text-slate-600'">Матрица стеллажей</button>
        <button @click="activeTab = 'pallets'" class="px-3 py-1.5 rounded-lg cursor-pointer" :class="activeTab === 'pallets' ? 'bg-blue-600 text-white' : 'text-slate-600'">Реестр паллет ({{ pallets.length }})</button>
        <button @click="activeTab = 'ledger'" class="px-3 py-1.5 rounded-lg cursor-pointer" :class="activeTab === 'ledger' ? 'bg-blue-600 text-white' : 'text-slate-600'">Журнал движений</button>
      </div>
    </div>

    <!-- Tab 1: Visual ShelfGrid -->
    <div v-if="activeTab === 'grid'" class="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <div v-for="zone in ['A', 'B', 'C']" :key="zone" class="bg-white rounded-2xl border border-slate-200 p-4 space-y-3">
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-bold text-slate-900">Зона {{ zone }}</h2>
          <span class="text-xs text-slate-500">
            {{ cellsInZone(zone).filter((c) => c.occupied).length }} / {{ cellsInZone(zone).length }} занято
          </span>
        </div>
        <div class="grid grid-cols-3 gap-1.5">
          <button
            v-for="c in cellsInZone(zone)"
            :key="c.id"
            type="button"
            @click="() => {
              const p = palletByCellId.get(c.id)
              if (p) openMoveModal(p)
            }"
            class="rounded-xl border p-2 text-left transition text-[11px]"
            :class="!c.occupied
              ? 'border-emerald-200 bg-emerald-50/40 text-emerald-700'
              : palletByCellId.get(c.id)?.frozen
                ? 'border-purple-300 bg-purple-50 text-purple-900 cursor-pointer hover:border-purple-500'
                : 'border-blue-200 bg-blue-50/70 text-slate-900 cursor-pointer hover:border-blue-500'"
          >
            <div class="font-mono font-bold flex items-center justify-between">
              <span>{{ c.code }}</span>
              <span v-if="palletByCellId.get(c.id)" class="text-[10px] px-1 rounded bg-white/80">
                {{ palletByCellId.get(c.id)?.abc_class }}
              </span>
            </div>
            <div class="text-[10px] truncate mt-0.5 opacity-80">
              {{ palletByCellId.get(c.id) ? `${palletByCellId.get(c.id)?.code} · ${palletByCellId.get(c.id)?.qty} шт` : 'Свободна' }}
            </div>
          </button>
        </div>
      </div>
    </div>

    <!-- Tab 2: Pallets Registry -->
    <div v-else-if="activeTab === 'pallets'" class="space-y-3">
      <div class="flex flex-wrap items-center gap-2">
        <div class="relative flex-1 min-w-[220px] max-w-sm">
          <Search class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input v-model="search" placeholder="Поиск по паллете, SKU, партии, ячейке..." class="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 bg-white text-xs" />
        </div>
        <select v-model="zoneFilter" class="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium">
          <option value="ALL">Все зоны</option>
          <option value="A">Зона A</option>
          <option value="B">Зона B</option>
          <option value="C">Зона C</option>
        </select>
      </div>

      <div class="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
        <table class="w-full text-left text-xs min-w-[820px]">
          <thead class="bg-slate-50 border-b border-slate-200 text-slate-500">
            <tr>
              <th class="py-2.5 px-4">Паллета</th>
              <th class="py-2.5 px-4">SKU / Товар</th>
              <th class="py-2.5 px-4">Партия / Срок</th>
              <th class="py-2.5 px-4">ABC</th>
              <th class="py-2.5 px-4">Ячейка</th>
              <th class="py-2.5 px-4">Кол-во</th>
              <th class="py-2.5 px-4 text-right">Операции</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="p in filteredPallets" :key="p.id" class="hover:bg-slate-50">
              <td class="py-2.5 px-4 font-mono font-bold">
                {{ p.code }}
                <span v-if="p.frozen" class="ml-1 px-1.5 py-0.5 rounded bg-purple-100 text-purple-800 text-[10px]">КАРАНТИН</span>
              </td>
              <td class="py-2.5 px-4"><span class="font-mono text-slate-500">{{ p.sku }}</span> · {{ p.sku_name }}</td>
              <td class="py-2.5 px-4 font-mono text-[11px] text-slate-600">
                <div>{{ p.lot_number }} {{ p.expiry_date ? `· до ${p.expiry_date}` : '' }}</div>
                <div class="text-[10px] text-slate-400">{{ p.storage_regime ?? 'dry' }} · {{ p.weight_kg ?? 350 }} кг</div>
              </td>
              <td class="py-2.5 px-4"><span class="px-2 py-0.5 rounded bg-slate-100 font-bold">{{ p.abc_class }}</span></td>
              <td class="py-2.5 px-4 font-mono font-semibold text-blue-700">{{ p.cell_id ? cellById.get(p.cell_id)?.code : 'STAGE' }}</td>
              <td class="py-2.5 px-4 tabular-nums font-semibold">{{ p.qty }} шт</td>
              <td class="py-2.5 px-4 text-right space-x-1.5 whitespace-nowrap">
                <button
                  @click="labelPalletId = p.id"
                  class="px-2 py-1 rounded-lg border border-slate-200 bg-white text-slate-700 font-semibold hover:bg-slate-100 inline-flex items-center gap-1 cursor-pointer"
                  title="Печать этикетки QR/ZPL"
                >
                  <Printer class="w-3 h-3" />
                  <span>ZPL</span>
                </button>
                <button
                  @click="store.freezePallet(p.id, !p.frozen, p.version)"
                  class="px-2.5 py-1 rounded-lg border border-purple-200 bg-purple-50 text-purple-800 font-semibold hover:bg-purple-100 inline-flex items-center gap-1 cursor-pointer"
                >
                  <Snowflake class="w-3 h-3" />
                  <span>{{ p.frozen ? 'Разморозить' : 'Заморозить' }}</span>
                </button>
                <button
                  :disabled="p.frozen"
                  @click="openMoveModal(p)"
                  class="px-2.5 py-1 rounded-lg bg-blue-600 text-white font-semibold hover:bg-blue-700 disabled:opacity-40 inline-flex items-center gap-1 cursor-pointer"
                >
                  <ArrowRightLeft class="w-3 h-3" />
                  <span>Переместить</span>
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Tab 3: Stock Ledger -->
    <div v-else class="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
      <table class="w-full text-left text-xs min-w-[700px]">
        <thead class="bg-slate-50 border-b border-slate-200 text-slate-500">
          <tr>
            <th class="py-2.5 px-4">Тип</th>
            <th class="py-2.5 px-4">Паллета</th>
            <th class="py-2.5 px-4">SKU</th>
            <th class="py-2.5 px-4">Откуда → Куда</th>
            <th class="py-2.5 px-4">Δ Кол-во</th>
            <th class="py-2.5 px-4">Документ</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="m in movements" :key="m.id" class="hover:bg-slate-50">
            <td class="py-2.5 px-4 font-mono font-semibold uppercase text-blue-700">{{ m.movement_type }}</td>
            <td class="py-2.5 px-4 font-mono font-bold">{{ m.pallet_code }}</td>
            <td class="py-2.5 px-4 font-mono text-slate-600">{{ m.sku }}</td>
            <td class="py-2.5 px-4 font-mono">{{ m.from_location }} → {{ m.to_location }}</td>
            <td class="py-2.5 px-4 font-mono font-bold" :class="m.qty_delta > 0 ? 'text-emerald-600' : m.qty_delta < 0 ? 'text-rose-600' : 'text-slate-500'">
              {{ m.qty_delta > 0 ? `+${m.qty_delta}` : m.qty_delta }}
            </td>
            <td class="py-2.5 px-4 font-mono text-slate-500">{{ m.ref_code }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Clean Move Modal -->
    <div v-if="moveTargetPallet" class="fixed inset-0 z-50 bg-slate-900/35 backdrop-blur-xs flex items-center justify-center p-4" @click.self="moveTargetPallet = null">
      <div class="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-sm p-5 space-y-4">
        <h3 class="text-base font-bold text-slate-900">Переместить {{ moveTargetPallet.code }} (v{{ moveTargetPallet.version }})</h3>
        <div class="space-y-2 text-xs">
          <label class="block font-medium text-slate-600">Целевая свободная ячейка</label>
          <select v-model.number="moveTargetCellId" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono bg-white">
            <option v-for="c in store.freeCells" :key="c.id" :value="c.id">{{ c.code }} (Зона {{ c.zone }}, ярус {{ c.level }})</option>
          </select>
        </div>
        <div class="flex justify-end gap-2">
          <button @click="moveTargetPallet = null" class="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100 cursor-pointer">Отмена</button>
          <button :disabled="store.busy" @click="confirmMove" class="px-4 py-2 rounded-xl text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 cursor-pointer">Подтвердить</button>
        </div>
      </div>
    </div>

    <LabelPrintModal v-if="labelPalletId !== null" :pallet-id="labelPalletId" @close="labelPalletId = null" />
  </div>
</template>
