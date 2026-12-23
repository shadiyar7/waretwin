<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Check, Copy, Printer, X } from 'lucide-vue-next'
import { wmsApi } from '../api/client'
import type { PalletLabel } from '../types/wms'

const props = defineProps<{ palletId: number }>()
const emit = defineEmits<{ close: [] }>()

const label = ref<PalletLabel | null>(null)
const err = ref<string | null>(null)
const tab = ref<'preview' | 'zpl'>('preview')
const copied = ref(false)

onMounted(async () => {
  try {
    label.value = await wmsApi.getPalletLabel(props.palletId)
  } catch (e) {
    err.value = e instanceof Error ? e.message : 'Ошибка загрузки этикетки'
  }
})

// Deterministic 11x11 visual QR-style matrix derived from barcode string
const qrCells = computed(() => {
  const str = label.value?.barcode ?? 'WARETWIN'
  const cells: Array<{ x: number; y: number }> = []
  let h = 2166136261
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  for (let y = 0; y < 11; y++) {
    for (let x = 0; x < 11; x++) {
      const corner = (x < 3 && y < 3) || (x > 7 && y < 3) || (x < 3 && y > 7)
      const bit = ((h ^ Math.imul(x + 1, 31) ^ Math.imul(y + 1, 97)) >>> ((x + y) % 16)) & 1
      if (corner || bit) cells.push({ x, y })
    }
  }
  return cells
})

function copyZpl() {
  if (!label.value) return
  void navigator.clipboard?.writeText(label.value.zpl)
  copied.value = true
  window.setTimeout(() => (copied.value = false), 1500)
}

function printLabel() {
  window.print()
}
</script>

<template>
  <div class="fixed inset-0 z-50 bg-slate-900/45 backdrop-blur-xs flex items-center justify-center p-4" @click.self="emit('close')">
    <div class="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md overflow-hidden">
      <div class="flex items-center justify-between px-5 py-3.5 border-b border-slate-200">
        <div class="font-bold text-sm text-slate-900">Этикетка паллеты (QR / Zebra ZPL-II)</div>
        <button @click="emit('close')" class="p-1 rounded-lg hover:bg-slate-100 text-slate-500 cursor-pointer">
          <X class="w-4 h-4" />
        </button>
      </div>

      <div v-if="err" class="p-5 text-xs text-rose-700">{{ err }}</div>
      <div v-else-if="!label" class="p-5 text-xs text-slate-500">Загрузка этикетки...</div>
      <div v-else class="p-5 space-y-4">
        <div class="inline-flex rounded-xl bg-slate-100 p-1 text-xs font-semibold">
          <button @click="tab = 'preview'" class="px-3 py-1 rounded-lg cursor-pointer" :class="tab === 'preview' ? 'bg-white shadow-xs text-slate-900' : 'text-slate-600'">Превью этикетки</button>
          <button @click="tab = 'zpl'" class="px-3 py-1 rounded-lg cursor-pointer" :class="tab === 'zpl' ? 'bg-white shadow-xs text-slate-900' : 'text-slate-600'">Код ZPL-II</button>
        </div>

        <div v-if="tab === 'preview'" class="rounded-xl border-2 border-slate-900 p-4 bg-white space-y-3">
          <div class="flex items-start justify-between gap-3">
            <div class="space-y-1">
              <div class="text-xl font-black font-mono tracking-tight">{{ label.pallet_code }}</div>
              <div class="text-xs font-semibold text-slate-800">{{ label.sku }} · {{ label.sku_name }}</div>
              <div class="text-[11px] font-mono text-slate-600">
                Ячейка: <b class="text-slate-900">{{ label.cell_code }}</b> · {{ label.storage_regime.toUpperCase() }}
              </div>
              <div class="text-[11px] font-mono text-slate-600">
                Партия: {{ label.lot_number }} · {{ label.weight_kg }} кг
              </div>
              <div class="text-[11px] font-mono text-slate-600">
                Клиент: <b>{{ label.tenant_code }}</b> · Срок: {{ label.expiry_date ?? 'N/A' }}
              </div>
            </div>
            <svg viewBox="0 0 11 11" class="w-24 h-24 shrink-0 border border-slate-200 p-1 rounded">
              <rect v-for="(c, i) in qrCells" :key="i" :x="c.x" :y="c.y" width="0.92" height="0.92" fill="#0f172a" />
            </svg>
          </div>
          <div class="border-t border-dashed border-slate-300 pt-2 font-mono text-[10px] text-center text-slate-600">
            {{ label.barcode }}
          </div>
        </div>

        <pre v-else class="rounded-xl bg-slate-900 text-emerald-300 p-3.5 text-[11px] font-mono overflow-x-auto leading-relaxed">{{ label.zpl }}</pre>

        <div class="flex items-center justify-end gap-2">
          <button @click="copyZpl" class="px-3 py-2 rounded-xl border border-slate-300 hover:bg-slate-50 text-xs font-semibold flex items-center gap-1.5 cursor-pointer">
            <Check v-if="copied" class="w-3.5 h-3.5 text-emerald-600" />
            <Copy v-else class="w-3.5 h-3.5" />
            <span>{{ copied ? 'Скопировано' : 'Копировать ZPL' }}</span>
          </button>
          <button @click="printLabel" class="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer">
            <Printer class="w-3.5 h-3.5" />
            <span>Печать</span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
