<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowRightLeft, Bot, Package, Printer, Snowflake, Truck as TruckIcon, Warehouse, Wrench, X } from 'lucide-vue-next'
import LabelPrintModal from './LabelPrintModal.vue'
import { useWarehouseStore } from '../stores/warehouse'

const store = useWarehouseStore()
const labelPalletId = ref<number | null>(null)
const targetCellId = ref<number | null>(null)
const selectedTruckId = ref<number | null>(null)
const selectedPalletId = ref<number | null>(null)

const selectedPallet = computed(() =>
  store.selection?.kind === 'pallet'
    ? store.snapshot?.pallets.find((p) => p.id === store.selection?.id) ?? null
    : null,
)
const palletCell = computed(() =>
  selectedPallet.value ? store.snapshot?.cells.find((c) => c.id === selectedPallet.value?.cell_id) ?? null : null,
)

const selectedDock = computed(() =>
  store.selection?.kind === 'dock'
    ? store.snapshot?.docks.find((d) => d.id === store.selection?.id) ?? null
    : null,
)
const dockTruck = computed(() =>
  selectedDock.value?.truck_id ? store.snapshot?.trucks.find((t) => t.id === selectedDock.value?.truck_id) ?? null : null,
)

const selectedTruck = computed(() =>
  store.selection?.kind === 'truck'
    ? store.snapshot?.trucks.find((t) => t.id === store.selection?.id) ?? null
    : null,
)

const selectedCell = computed(() =>
  store.selection?.kind === 'cell'
    ? store.snapshot?.cells.find((c) => c.id === store.selection?.id) ?? null
    : null,
)

const selectedAgv = computed(() =>
  store.selection?.kind === 'agv'
    ? store.snapshot?.agvs.find((a) => a.id === store.selection?.id) ?? null
    : null,
)

watch(
  () => store.freeCells,
  (cells) => {
    if (cells.length && (!targetCellId.value || !cells.some((c) => c.id === targetCellId.value))) {
      targetCellId.value = cells[0].id
    }
  },
  { immediate: true },
)

watch(
  () => store.enRouteTrucks,
  (trucks) => {
    if (trucks.length && (!selectedTruckId.value || !trucks.some((t) => t.id === selectedTruckId.value))) {
      selectedTruckId.value = trucks[0].id
    }
  },
  { immediate: true },
)

watch(
  () => store.snapshot?.pallets,
  (pallets) => {
    if (pallets?.length && !selectedPalletId.value) {
      selectedPalletId.value = pallets[0].id
    }
  },
  { immediate: true },
)
</script>

<template>
  <aside
    v-if="store.snapshot"
    class="absolute top-16 right-3 z-20 w-[calc(100%-24px)] sm:w-80 max-h-[calc(100%-130px)] overflow-y-auto glass-panel rounded-2xl p-4 space-y-4 pointer-events-auto"
  >
    <!-- Pallet Inspector -->
    <template v-if="selectedPallet">
      <div class="flex items-start justify-between gap-2">
        <div class="flex items-center gap-2.5">
          <div class="w-9 h-9 rounded-xl bg-amber-100 text-amber-700 flex items-center justify-center">
            <Package class="w-5 h-5" />
          </div>
          <div>
            <div class="text-[11px] font-semibold uppercase text-slate-500">
              Паллета · Класс {{ selectedPallet.abc_class }} · v{{ selectedPallet.version }}
            </div>
            <h3 class="text-sm font-bold text-slate-900">{{ selectedPallet.code }}</h3>
          </div>
        </div>
        <button @click="store.selection = null" class="p-1 rounded-lg hover:bg-slate-900/5 text-slate-500 cursor-pointer">
          <X class="w-4 h-4" />
        </button>
      </div>

      <div class="bg-white/75 rounded-xl p-3 border border-slate-200/80 space-y-1.5 text-xs">
        <div class="flex justify-between gap-2"><span class="text-slate-500">SKU</span><span class="font-mono font-semibold">{{ selectedPallet.sku }}</span></div>
        <div class="flex justify-between gap-2"><span class="text-slate-500">Товар</span><span class="font-medium text-right">{{ selectedPallet.sku_name }}</span></div>
        <div class="flex justify-between gap-2"><span class="text-slate-500">Партия</span><span class="font-mono">{{ selectedPallet.lot_number }}</span></div>
        <div class="flex justify-between gap-2"><span class="text-slate-500">Режим / Вес</span><span class="font-mono">{{ selectedPallet.storage_regime ?? 'dry' }} · {{ selectedPallet.weight_kg ?? 350 }} кг</span></div>
        <div v-if="selectedPallet.expiry_date" class="flex justify-between gap-2"><span class="text-slate-500">Срок годности</span><span class="font-mono">{{ selectedPallet.expiry_date }}</span></div>
        <div class="flex justify-between gap-2"><span class="text-slate-500">Количество</span><span class="font-semibold">{{ selectedPallet.qty }} шт</span></div>
        <div class="flex justify-between gap-2"><span class="text-slate-500">Ячейка</span><span class="font-mono font-semibold text-blue-700">{{ palletCell?.code ?? 'Зона приёмки' }}</span></div>
        <div class="flex justify-between gap-2">
          <span class="text-slate-500">Карантин</span>
          <span class="font-semibold" :class="selectedPallet.frozen ? 'text-purple-700' : 'text-emerald-700'">
            {{ selectedPallet.frozen ? 'Заморожена' : 'Доступна' }}
          </span>
        </div>
      </div>

      <div class="space-y-2 pt-1 border-t border-slate-200/80">
        <label class="block text-xs font-semibold text-slate-700">Переместить в свободную ячейку</label>
        <select v-model.number="targetCellId" class="w-full rounded-xl border border-slate-300 bg-white px-2.5 py-2 text-xs font-mono">
          <option v-for="c in store.freeCells" :key="c.id" :value="c.id">
            {{ c.code }} (Зона {{ c.zone }}, ярус {{ c.level }})
          </option>
        </select>
        <button
          type="button"
          :disabled="!targetCellId || store.busy || selectedPallet.frozen"
          @click="targetCellId && store.movePallet(selectedPallet.id, targetCellId, selectedPallet.version)"
          class="w-full py-2 px-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-50 cursor-pointer"
        >
          <ArrowRightLeft class="w-3.5 h-3.5" />
          <span>{{ selectedPallet.frozen ? 'Разблокируйте для перемещения' : 'Переместить паллету' }}</span>
        </button>

        <button
          type="button"
          :disabled="store.busy"
          @click="store.freezePallet(selectedPallet.id, !selectedPallet.frozen, selectedPallet.version)"
          class="w-full py-2 px-3 rounded-xl border border-purple-200 bg-purple-50 hover:bg-purple-100 text-purple-800 text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
        >
          <Snowflake class="w-3.5 h-3.5" />
          <span>{{ selectedPallet.frozen ? 'Снять карантин' : 'Поставить на карантин' }}</span>
        </button>

        <button
          type="button"
          @click="labelPalletId = selectedPallet.id"
          class="w-full py-2 px-3 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
        >
          <Printer class="w-3.5 h-3.5" />
          <span>Печать этикетки QR / ZPL</span>
        </button>
      </div>
    </template>

    <!-- AGV Robot Inspector -->
    <template v-else-if="selectedAgv">
      <div class="flex items-start justify-between gap-2">
        <div class="flex items-center gap-2.5">
          <div class="w-9 h-9 rounded-xl bg-amber-100 text-amber-700 flex items-center justify-center">
            <Bot class="w-5 h-5" />
          </div>
          <div>
            <div class="text-[11px] font-semibold uppercase text-slate-500">Автономный робот AMR</div>
            <h3 class="text-sm font-bold text-slate-900">{{ selectedAgv.code }}</h3>
          </div>
        </div>
        <button @click="store.selection = null" class="p-1 rounded-lg hover:bg-slate-900/5 text-slate-500 cursor-pointer">
          <X class="w-4 h-4" />
        </button>
      </div>
      <div class="bg-white/75 rounded-xl p-3 border border-slate-200/80 space-y-1.5 text-xs">
        <div class="flex justify-between"><span class="text-slate-500">Статус</span><span class="font-semibold">{{ selectedAgv.status }}</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Батарея</span><span class="font-semibold text-emerald-700">{{ selectedAgv.battery_pct }}%</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Задача</span><span class="font-medium text-right">{{ selectedAgv.current_task }}</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Выполнено миссий</span><span class="font-mono font-semibold">{{ selectedAgv.tasks_completed }}</span></div>
      </div>
    </template>

    <!-- Dock Inspector -->
    <template v-else-if="selectedDock">
      <div class="flex items-start justify-between gap-2">
        <div class="flex items-center gap-2.5">
          <div class="w-9 h-9 rounded-xl bg-blue-100 text-blue-700 flex items-center justify-center">
            <Warehouse class="w-5 h-5" />
          </div>
          <div>
            <div class="text-[11px] font-semibold uppercase text-slate-500">Док · v{{ selectedDock.version }}</div>
            <h3 class="text-sm font-bold text-slate-900">Ворота {{ selectedDock.code }}</h3>
          </div>
        </div>
        <button @click="store.selection = null" class="p-1 rounded-lg hover:bg-slate-900/5 text-slate-500 cursor-pointer">
          <X class="w-4 h-4" />
        </button>
      </div>

      <div class="bg-white/75 rounded-xl p-3 border border-slate-200/80 space-y-1.5 text-xs">
        <div class="flex justify-between"><span class="text-slate-500">Статус</span><span class="font-semibold">{{ selectedDock.status }}</span></div>
        <div v-if="dockTruck" class="flex justify-between">
          <span class="text-slate-500">Фура у ворот</span>
          <button @click="store.selection = { kind: 'truck', id: dockTruck.id }" class="font-mono font-semibold text-blue-600 underline cursor-pointer">
            {{ dockTruck.code }}
          </button>
        </div>
      </div>

      <div v-if="selectedDock.status === 'free'" class="space-y-2">
        <label class="block text-xs font-semibold text-slate-700">Поставить фуру в док</label>
        <select v-if="store.enRouteTrucks.length" v-model.number="selectedTruckId" class="w-full rounded-xl border border-slate-300 bg-white px-2.5 py-2 text-xs">
          <option v-for="t in store.enRouteTrucks" :key="t.id" :value="t.id">
            {{ t.code }} · {{ t.carrier }}
          </option>
        </select>
        <p v-else class="text-xs text-slate-500">Нет фур в пути. Нажмите «Принять фуру» сверху.</p>
        <button
          type="button"
          :disabled="!selectedTruckId || !store.enRouteTrucks.length || store.busy"
          @click="selectedTruckId && store.assignDock(selectedDock.id, selectedTruckId, selectedDock.version)"
          class="w-full py-2 px-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold disabled:opacity-50 cursor-pointer"
        >
          Поставить фуру
        </button>
      </div>

      <button
        v-if="selectedDock.status === 'occupied'"
        type="button"
        :disabled="store.busy"
        @click="store.releaseDock(selectedDock.id, selectedDock.version)"
        class="w-full py-2 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-50 cursor-pointer"
      >
        Завершить разгрузку и освободить док
      </button>

      <button
        v-if="selectedDock.status !== 'occupied'"
        type="button"
        :disabled="store.busy"
        @click="store.toggleDockMaintenance(selectedDock.id, selectedDock.version)"
        class="w-full py-2 px-3 rounded-xl border border-slate-300 hover:bg-slate-100 text-slate-700 text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
      >
        <Wrench class="w-3.5 h-3.5" />
        <span>{{ selectedDock.status === 'maintenance' ? 'Открыть док после ТО' : 'Закрыть док на ТО' }}</span>
      </button>
    </template>

    <!-- Truck Inspector -->
    <template v-else-if="selectedTruck">
      <div class="flex items-start justify-between gap-2">
        <div class="flex items-center gap-2.5">
          <div class="w-9 h-9 rounded-xl bg-indigo-100 text-indigo-700 flex items-center justify-center">
            <TruckIcon class="w-5 h-5" />
          </div>
          <div>
            <div class="text-[11px] font-semibold uppercase text-slate-500">Транспорт · v{{ selectedTruck.version }}</div>
            <h3 class="text-sm font-bold text-slate-900">{{ selectedTruck.code }}</h3>
          </div>
        </div>
        <button @click="store.selection = null" class="p-1 rounded-lg hover:bg-slate-900/5 text-slate-500 cursor-pointer">
          <X class="w-4 h-4" />
        </button>
      </div>

      <div class="bg-white/75 rounded-xl p-3 border border-slate-200/80 space-y-1.5 text-xs">
        <div class="flex justify-between"><span class="text-slate-500">Перевозчик</span><span class="font-medium">{{ selectedTruck.carrier }}</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Госномер</span><span class="font-mono">{{ selectedTruck.plate }}</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Этап</span><span class="font-semibold text-blue-700">{{ selectedTruck.status }}</span></div>
        <div class="flex justify-between"><span class="text-slate-500">Паллет</span><span>{{ selectedTruck.pallets_done }} / {{ selectedTruck.pallets_total }}</span></div>
      </div>

      <button
        type="button"
        :disabled="store.busy"
        @click="store.advanceTruck(selectedTruck.id, selectedTruck.version)"
        class="w-full py-2 px-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold disabled:opacity-50 cursor-pointer"
      >
        Перевести на следующий этап
      </button>
    </template>

    <!-- Free Cell Inspector -->
    <template v-else-if="selectedCell">
      <div class="flex items-start justify-between gap-2">
        <div>
          <div class="text-[11px] font-semibold uppercase text-emerald-600">Свободная ячейка</div>
          <h3 class="text-sm font-bold text-slate-900 font-mono">{{ selectedCell.code }}</h3>
        </div>
        <button @click="store.selection = null" class="p-1 rounded-lg hover:bg-slate-900/5 text-slate-500 cursor-pointer">
          <X class="w-4 h-4" />
        </button>
      </div>
      <div class="space-y-2 text-xs">
        <label class="block font-semibold text-slate-700">Поставить сюда паллету:</label>
        <select v-model.number="selectedPalletId" class="w-full rounded-xl border border-slate-300 bg-white px-2.5 py-2 text-xs">
          <option v-for="p in store.snapshot.pallets" :key="p.id" :value="p.id">
            {{ p.code }} · {{ p.sku_name }}
          </option>
        </select>
        <button
          type="button"
          :disabled="!selectedPalletId || store.busy"
          @click="() => {
            const p = store.snapshot?.pallets.find((x) => x.id === selectedPalletId)
            if (p) store.movePallet(p.id, selectedCell!.id, p.version)
          }"
          class="w-full py-2 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-50 cursor-pointer"
        >
          Разместить в {{ selectedCell.code }}
        </button>
      </div>
    </template>

    <!-- Default Overview -->
    <template v-else>
      <div class="space-y-1">
        <div class="text-[11px] font-semibold uppercase text-slate-500">Обзор объекта</div>
        <h3 class="text-sm font-bold text-slate-900">{{ store.snapshot.warehouse.name }}</h3>
        <p class="text-xs text-slate-500">Кликните по доку, фуре, роботу AGV или включите «Срез крыши».</p>
      </div>

      <div class="space-y-1.5">
        <div class="text-xs font-semibold text-slate-700">Доки ({{ store.snapshot.docks.length }})</div>
        <div class="grid grid-cols-3 gap-1.5">
          <button
            v-for="d in store.snapshot.docks"
            :key="d.id"
            @click="store.selection = { kind: 'dock', id: d.id }"
            class="rounded-xl border px-2 py-1.5 text-xs font-semibold transition cursor-pointer text-left"
            :class="d.status === 'free'
              ? 'border-emerald-200 bg-emerald-50/70 text-emerald-800 hover:border-emerald-400'
              : d.status === 'occupied'
                ? 'border-blue-200 bg-blue-50/70 text-blue-800 hover:border-blue-400'
                : 'border-rose-200 bg-rose-50/70 text-rose-800 hover:border-rose-400'"
          >
            {{ d.code }}
            <span class="block text-[10px] font-normal opacity-80">{{ d.status }}</span>
          </button>
        </div>
      </div>

      <div class="space-y-1.5">
        <div class="text-xs font-semibold text-slate-700">Роботы AGV ({{ store.snapshot.agvs.length }})</div>
        <div class="grid grid-cols-2 gap-1.5">
          <button
            v-for="a in store.snapshot.agvs"
            :key="a.id"
            @click="store.selection = { kind: 'agv', id: a.id }"
            class="rounded-xl border border-slate-200/80 bg-white/70 hover:bg-white px-2 py-1.5 text-xs text-left cursor-pointer"
          >
            <div class="font-mono font-semibold text-slate-800 flex items-center justify-between">
              <span>{{ a.code }}</span>
              <span class="text-[10px] text-emerald-700">{{ a.battery_pct }}%</span>
            </div>
            <div class="text-[10px] text-slate-500 truncate">{{ a.status }}</div>
          </button>
        </div>
      </div>

      <div class="space-y-1.5">
        <div class="text-xs font-semibold text-slate-700">Активные фуры</div>
        <div class="space-y-1">
          <button
            v-for="t in store.snapshot.trucks"
            :key="t.id"
            @click="store.selection = { kind: 'truck', id: t.id }"
            class="w-full flex items-center justify-between rounded-xl border border-slate-200/80 bg-white/60 hover:bg-white px-2.5 py-1.5 text-xs cursor-pointer"
          >
            <span class="font-mono font-semibold text-slate-800">{{ t.code }}</span>
            <span class="text-slate-500 truncate mx-2">{{ t.carrier }}</span>
            <span class="px-1.5 py-0.5 rounded bg-slate-100 text-[10px] font-semibold">{{ t.status }}</span>
          </button>
        </div>
      </div>
    </template>
  </aside>
  <LabelPrintModal v-if="labelPalletId !== null" :pallet-id="labelPalletId" @close="labelPalletId = null" />
</template>
