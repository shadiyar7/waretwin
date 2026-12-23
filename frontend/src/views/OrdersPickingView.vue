<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, CheckCircle2, Plus, Route } from 'lucide-vue-next'
import { useWarehouseStore } from '../stores/warehouse'
import type { OutboundOrder } from '../types/wms'

const store = useWarehouseStore()
const router = useRouter()
const showModal = ref(false)
const customer = ref('Kaspi Express Hub')
const priority = ref<'normal' | 'urgent'>('urgent')
const sku = ref('SKU-101')
const qty = ref(5)

const orders = computed(() => store.snapshot?.outbound_orders ?? [])

function openRouteIn3D(order: OutboundOrder) {
  store.highlightOrderIn3D(order)
  void router.push('/')
}

async function submitOrder() {
  if (!customer.value.trim()) return
  await store.createOrder(customer.value.trim(), priority.value, sku.value.trim(), qty.value)
  showModal.value = false
}

const statusLabel: Record<string, string> = {
  new: 'Новый',
  picking: 'Отбор',
  packed: 'Упакован',
  shipped: 'Отгружен',
}

const nextLabel: Record<string, string> = {
  new: 'Начать отбор',
  picking: 'Упаковать',
  packed: 'Отгрузить',
}
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-50 p-4 sm:p-6 space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-slate-900">Заказы и Волна отбора (Picking)</h1>
        <p class="text-xs text-slate-500">Управление отгрузками клиентам с построением 3D-маршрута до адресной ячейки</p>
      </div>
      <div class="flex items-center gap-2">
        <RouterLink
          to="/ai"
          class="px-3.5 py-2 rounded-xl bg-cyan-50 hover:bg-cyan-100 text-cyan-800 border border-cyan-200 text-xs font-semibold flex items-center gap-1.5"
        >
          <Route class="w-4 h-4" />
          <span>Волна отбора в 3D</span>
        </RouterLink>
        <button
          type="button"
          @click="showModal = true"
          class="px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <Plus class="w-4 h-4" />
          <span>Создать заказ</span>
        </button>
      </div>
    </div>

    <div class="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
      <table class="w-full text-left text-xs min-w-[760px]">
        <thead class="bg-slate-50 border-b border-slate-200 text-slate-500">
          <tr>
            <th class="py-3 px-4">Заказ</th>
            <th class="py-3 px-4">Клиент</th>
            <th class="py-3 px-4">Приоритет</th>
            <th class="py-3 px-4">SKU / Товар</th>
            <th class="py-3 px-4">Ячейка</th>
            <th class="py-3 px-4">Этап</th>
            <th class="py-3 px-4 text-right">Действия</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-for="o in orders" :key="o.id" class="hover:bg-slate-50/80">
            <td class="py-3 px-4 font-mono font-bold text-slate-900">{{ o.code }}</td>
            <td class="py-3 px-4 font-medium text-slate-800">{{ o.customer }}</td>
            <td class="py-3 px-4">
              <span
                class="px-2 py-0.5 rounded-full text-[11px] font-semibold"
                :class="o.priority === 'urgent' ? 'bg-rose-50 text-rose-700' : 'bg-slate-100 text-slate-600'"
              >
                {{ o.priority === 'urgent' ? 'Срочный' : 'Обычный' }}
              </span>
            </td>
            <td class="py-3 px-4">
              <span class="font-mono text-slate-500">{{ o.sku }}</span> · {{ o.sku_name }} (<b>{{ o.qty }} шт</b>)
            </td>
            <td class="py-3 px-4 font-mono font-semibold text-blue-700">{{ o.source_cell_code ?? 'STAGE' }}</td>
            <td class="py-3 px-4">
              <span
                class="px-2 py-0.5 rounded-full text-[11px] font-semibold"
                :class="o.status === 'shipped'
                  ? 'bg-emerald-50 text-emerald-700'
                  : o.status === 'picking'
                    ? 'bg-amber-50 text-amber-700'
                    : o.status === 'packed'
                      ? 'bg-indigo-50 text-indigo-700'
                      : 'bg-slate-100 text-slate-700'"
              >
                {{ statusLabel[o.status] ?? o.status }}
              </span>
            </td>
            <td class="py-3 px-4 text-right space-x-1.5 whitespace-nowrap">
              <button
                v-if="o.source_cell_code"
                type="button"
                @click="openRouteIn3D(o)"
                class="px-2.5 py-1.5 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-semibold inline-flex items-center gap-1 cursor-pointer"
              >
                <Route class="w-3.5 h-3.5" />
                <span>Маршрут в 3D</span>
              </button>
              <button
                v-if="o.status !== 'shipped'"
                type="button"
                :disabled="store.busy"
                @click="store.advanceOrder(o.id, o.version)"
                class="px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
              >
                <span>{{ nextLabel[o.status] ?? 'Далее' }}</span>
                <ArrowRight class="w-3.5 h-3.5" />
              </button>
              <span v-else class="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                <CheckCircle2 class="w-3.5 h-3.5" />
                <span>Отгружен</span>
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Modal -->
    <div v-if="showModal" class="fixed inset-0 z-50 bg-slate-900/35 backdrop-blur-xs flex items-center justify-center p-4" @click.self="showModal = false">
      <form @submit.prevent="submitOrder" class="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-sm p-5 space-y-4">
        <h2 class="text-base font-bold text-slate-900">Новый заказ на отгрузку</h2>
        <div class="space-y-3 text-xs">
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">Клиент</span>
            <input v-model="customer" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          </label>
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">Приоритет</span>
            <select v-model="priority" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white">
              <option value="urgent">Срочный</option>
              <option value="normal">Обычный</option>
            </select>
          </label>
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">SKU</span>
            <select v-model="sku" class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white font-mono">
              <option value="SKU-101">SKU-101 · OLED Дисплеи 55"</option>
              <option value="SKU-204">SKU-204 · Серверные стойки 42U</option>
              <option value="SKU-309">SKU-309 · Вакцина ThermoCold</option>
              <option value="SKU-412">SKU-412 · Йогурт фермерский</option>
              <option value="SKU-518">SKU-518 · Гофротара</option>
              <option value="SKU-625">SKU-625 · Литий-ионные АКБ</option>
            </select>
          </label>
          <label class="block space-y-1">
            <span class="font-medium text-slate-600">Количество (шт)</span>
            <input v-model.number="qty" type="number" min="1" max="50" required class="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
          </label>
        </div>
        <div class="flex justify-end gap-2">
          <button type="button" @click="showModal = false" class="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100 cursor-pointer">Отмена</button>
          <button type="submit" :disabled="store.busy" class="px-4 py-2 rounded-xl text-xs font-semibold bg-blue-600 text-white hover:bg-blue-700 cursor-pointer">Создать заказ</button>
        </div>
      </form>
    </div>
  </div>
</template>
