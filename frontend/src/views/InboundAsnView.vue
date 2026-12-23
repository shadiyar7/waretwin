<script setup lang="ts">
import { computed, ref } from 'vue'
import { CheckCircle2, PackagePlus, Plus, Truck } from 'lucide-vue-next'
import { useWarehouseStore } from '../stores/warehouse'

const store = useWarehouseStore()
const showModal = ref(false)
const supplier = ref('Huawei Digital Power')
const sku = ref('SKU-625')
const skuName = ref('Литий-ионные АКБ 48V')
const expectedQty = ref(20)

const asns = computed(() => store.snapshot?.asn_notices ?? [])
const counts = computed(() => ({
  expected: asns.value.filter((a) => a.status === 'expected').length,
  arrived: asns.value.filter((a) => a.status === 'arrived').length,
  done: asns.value.filter((a) => a.status === 'putaway_done').length,
}))

async function submitAsn() {
  if (!supplier.value.trim() || !sku.value.trim()) return
  await store.createAsn(supplier.value.trim(), sku.value.trim(), skuName.value.trim(), expectedQty.value)
  showModal.value = false
}
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-50 p-4 sm:p-6 space-y-5">
    <!-- Header -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-slate-900">Приёмка (ASN) и Двор</h1>
        <p class="text-xs text-slate-500">Ожидаемые поставки, контроль ворот и автоматическое размещение (Putaway) в свободные ячейки 3D-склада</p>
      </div>
      <button
        type="button"
        @click="showModal = true"
        class="px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
      >
        <Plus class="w-4 h-4" />
        <span>Новая ASN-поставка</span>
      </button>
    </div>

    <!-- Summary Bar -->
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <div class="bg-white rounded-2xl border border-slate-200 p-4">
        <div class="text-xs text-slate-500">Ожидаются в пути</div>
        <div class="text-2xl font-bold text-amber-600 mt-1">{{ counts.expected }}</div>
      </div>
      <div class="bg-white rounded-2xl border border-slate-200 p-4">
        <div class="text-xs text-slate-500">Прибыли (ждут Putaway)</div>
        <div class="text-2xl font-bold text-blue-600 mt-1">{{ counts.arrived }}</div>
      </div>
      <div class="bg-white rounded-2xl border border-slate-200 p-4">
        <div class="text-xs text-slate-500">Размещены на стеллажах</div>
        <div class="text-2xl font-bold text-emerald-600 mt-1">{{ counts.done }}</div>
      </div>
    </div>

    <!-- Dock Strip -->
    <div v-if="store.snapshot" class="bg-white rounded-2xl border border-slate-200 p-4 space-y-2.5">
      <div class="text-xs font-semibold text-slate-700">Состояние ворот приёмки (Docks)</div>
      <div class="grid grid-cols-2 sm:grid-cols-6 gap-2">
        <div
          v-for="d in store.snapshot.docks"
          :key="d.id"
          class="rounded-xl border px-3 py-2 text-xs"
          :class="d.status === 'free'
            ? 'border-emerald-200 bg-emerald-50/70 text-emerald-900'
            : d.status === 'occupied'
              ? 'border-blue-200 bg-blue-50/70 text-blue-900'
              : 'border-rose-200 bg-rose-50/70 text-rose-900'"
        >
          <div class="font-bold">{{ d.code }}</div>
          <div class="text-[11px] opacity-80">{{ d.status }}</div>
        </div>
      </div>
    </div>

    <!-- ASN Table -->
    <div class="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
      <table class="w-full text-left text-xs min-w-[700px]">
        <thead class="bg-slate-50 border-b border-slate-200 text-slate-500">
          <tr>
            <th class="py-3 px-4">ASN</th>
            <th class="py-3 px-4">Поставщик</th>
            <th class="py-3 px-4">SKU / Товар</th>
            <th class="py-3 px-4">Кол-во</th>
            <th class="py-3 px-4">Статус</th>
            <th class="py-3 px-4 text-right">Действие</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="a in asns" :key="a.id" class="hover:bg-slate-50/80">
            <td class="py-3 px-4 font-mono font-bold text-slate-900">{{ a.code }}</td>
            <td class="py-3 px-4 font-medium text-slate-800">{{ a.supplier }}</td>
            <td class="py-3 px-4">
              <span class="font-mono text-slate-500">{{ a.sku }}</span> · {{ a.sku_name }}
            </td>
            <td class="py-3 px-4 tabular-nums">{{ a.received_qty }} / {{ a.expected_qty }} шт</td>
            <td class="py-3 px-4">
              <span
                class="px-2 py-0.5 rounded-full text-[11px] font-semibold"
                :class="a.status === 'putaway_done'
                  ? 'bg-emerald-50 text-emerald-700'
                  : a.status === 'arrived'
                    ? 'bg-blue-50 text-blue-700'
                    : 'bg-amber-50 text-amber-700'"
              >
                {{ a.status === 'putaway_done' ? 'Размещено' : a.status === 'arrived' ? 'На рампе' : 'Ожидается' }}
              </span>
            </td>
            <td class="py-3 px-4 text-right">
              <button
                v-if="a.status === 'expected'"
                :disabled="store.busy"
                @click="store.arriveAsn(a.id, a.version)"
                class="px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white font-semibold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
              >
                <Truck class="w-3.5 h-3.5" />
                <span>Принять на рампу</span>
              </button>
              <button
                v-else-if="a.status === 'arrived'"
                :disabled="store.busy"
                @click="store.putawayAsn(a.id, a.version)"
                class="px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
              >
                <PackagePlus class="w-3.5 h-3.5" />
                <span>Авто-размещение (Putaway)</span>
              </button>
              <span v-else class="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                <CheckCircle2 class="w-3.5 h-3.5" />
                <span>Паллета #{{ a.pallet_id }}</span>
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Modal -->
    <div v-if="showModal" class="fixed inset-0 z-50 bg-slate-900/35 backdrop-blur-xs flex items-center justify-center p-4" @click.self="showModal = false">
      <form @submit.prevent="submitAsn" class="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-sm p-5 space-y-4">
        <h2 class="text-base font-bold text-slate-900">Создать поставку ASN</h2>
        <div class="space-y-3 text-xs">
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">Поставщик</span>
            <input v-model="supplier" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          </label>
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">SKU код</span>
            <input v-model="sku" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono" />
          </label>
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">Наименование</span>
            <input v-model="skuName" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          </label>
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">Количество (шт)</span>
            <input v-model.number="expectedQty" type="number" min="1" max="100" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          </label>
        </div>
        <div class="flex justify-end gap-2">
          <button type="button" @click="showModal = false" class="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100 cursor-pointer">Отмена</button>
          <button type="submit" :disabled="store.busy" class="px-4 py-2 rounded-xl text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 cursor-pointer">Создать</button>
        </div>
      </form>
    </div>
  </div>
</template>
