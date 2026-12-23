<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { FileText, Receipt, RefreshCw } from 'lucide-vue-next'
import { wmsApi } from '../api/client'
import { useAuthStore } from '../stores/auth'
import { useWarehouseStore } from '../stores/warehouse'
import type { BillingInvoice, TenantBillingSummary } from '../types/wms'

const auth = useAuthStore()
const store = useWarehouseStore()
const periodDays = ref(30)
const summaries = ref<TenantBillingSummary[]>([])
const invoices = ref<BillingInvoice[]>([])
const busy = ref(false)
const canIssue = computed(() => auth.hasRole('admin', 'manager'))

async function refresh() {
  try {
    const [s, inv] = await Promise.all([wmsApi.billingSummary(periodDays.value), wmsApi.listInvoices()])
    summaries.value = s
    invoices.value = inv
  } catch (e) {
    store.toast = { id: Date.now(), tone: 'error', text: e instanceof Error ? e.message : 'Ошибка загрузки биллинга' }
  }
}

async function issueInvoice(tenantId: number) {
  busy.value = true
  try {
    const inv = await wmsApi.createInvoice(tenantId, periodDays.value)
    store.toast = { id: Date.now(), tone: 'success', text: `Выставлен счёт ${inv.invoice_number}` }
    await refresh()
  } catch (e) {
    store.toast = { id: Date.now(), tone: 'error', text: e instanceof Error ? e.message : 'Ошибка выставления счёта' }
  } finally {
    busy.value = false
  }
}

function fmtMoney(n: number) {
  return new Intl.NumberFormat('ru-RU').format(Math.round(n)) + ' ₸'
}

onMounted(refresh)
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-50 p-4 sm:p-6 space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-xl font-bold text-slate-900">3PL-Биллинг и Счета поклажедателей</h1>
        <p class="text-xs text-slate-500">Автоматический расчёт паллето-дней хранения и складских операций (Stock Ledger)</p>
      </div>
      <div class="flex items-center gap-2">
        <select v-model.number="periodDays" @change="refresh" class="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold">
          <option :value="7">За 7 дней</option>
          <option :value="30">За 30 дней</option>
          <option :value="90">За 90 дней</option>
        </select>
        <button @click="refresh" class="px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-100 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer">
          <RefreshCw class="w-3.5 h-3.5" />
          <span>Пересчитать</span>
        </button>
      </div>
    </div>

    <!-- Per-Tenant Accrual Cards -->
    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div v-for="s in summaries" :key="s.tenant_id" class="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
        <div class="flex items-start justify-between">
          <div>
            <div class="text-[11px] font-mono font-bold text-blue-600">{{ s.tenant_code }}</div>
            <h3 class="text-base font-bold text-slate-900">{{ s.tenant_name }}</h3>
          </div>
          <Receipt class="w-5 h-5 text-slate-400" />
        </div>

        <div class="bg-slate-50 rounded-xl p-3 space-y-1.5 text-xs">
          <div class="flex justify-between"><span class="text-slate-500">Паллет на хранении</span><span class="font-semibold">{{ s.active_pallets }} шт</span></div>
          <div class="flex justify-between"><span class="text-slate-500">Паллето-дни ({{ s.period_days }} дн.)</span><span class="font-mono font-semibold">{{ s.pallet_days }}</span></div>
          <div class="flex justify-between"><span class="text-slate-500">Хранение ({{ s.storage_rate_per_pallet_day }} ₸)</span><span class="font-mono">{{ fmtMoney(s.storage_amount) }}</span></div>
          <div class="flex justify-between"><span class="text-slate-500">Операции ({{ s.operations_count }} × {{ s.handling_fee_per_op }} ₸)</span><span class="font-mono">{{ fmtMoney(s.handling_amount) }}</span></div>
        </div>

        <div class="flex items-center justify-between pt-1">
          <div>
            <div class="text-[10px] uppercase text-slate-400 font-semibold">Итого к оплате</div>
            <div class="text-lg font-black text-slate-900">{{ fmtMoney(s.total_amount) }}</div>
          </div>
          <button
            v-if="canIssue"
            :disabled="busy"
            @click="issueInvoice(s.tenant_id)"
            class="px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <FileText class="w-3.5 h-3.5" />
            <span>Выставить счёт</span>
          </button>
        </div>
      </div>
    </div>

    <!-- Issued Invoices -->
    <div class="bg-white rounded-2xl border border-slate-200 overflow-x-auto">
      <div class="px-4 py-3 border-b border-slate-200 font-bold text-sm text-slate-900">Выставленные счета</div>
      <table class="w-full text-left text-xs min-w-[680px]">
        <thead class="bg-slate-50 border-b border-slate-200 text-slate-500">
          <tr>
            <th class="py-2.5 px-4">Номер счёта</th>
            <th class="py-2.5 px-4">Период</th>
            <th class="py-2.5 px-4">Паллето-дни</th>
            <th class="py-2.5 px-4">Операции</th>
            <th class="py-2.5 px-4">Сумма</th>
            <th class="py-2.5 px-4">Создал</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-100">
          <tr v-if="!invoices.length">
            <td colspan="6" class="py-6 text-center text-slate-400">Счета ещё не выставлялись</td>
          </tr>
          <tr v-for="inv in invoices" :key="inv.id" class="hover:bg-slate-50">
            <td class="py-2.5 px-4 font-mono font-bold text-blue-700">{{ inv.invoice_number }}</td>
            <td class="py-2.5 px-4">{{ inv.period_days }} дн.</td>
            <td class="py-2.5 px-4 font-mono">{{ inv.pallet_days }}</td>
            <td class="py-2.5 px-4 font-mono">{{ inv.operations_count }}</td>
            <td class="py-2.5 px-4 font-mono font-bold">{{ fmtMoney(inv.total_amount) }}</td>
            <td class="py-2.5 px-4 font-mono text-slate-500">{{ inv.created_by }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
