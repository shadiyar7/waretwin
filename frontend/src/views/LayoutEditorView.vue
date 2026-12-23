<script setup lang="ts">
import { computed, ref } from 'vue'
import { Layers, Plus, Save, Trash2 } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { useWarehouseStore } from '../stores/warehouse'

const auth = useAuthStore()
const store = useWarehouseStore()
const canEdit = computed(() => auth.hasRole('admin', 'manager'))

const zones = computed(() => store.snapshot?.zones ?? [])
const cells = computed(() => store.snapshot?.cells ?? [])

const rackZone = ref('A')
const rackAisle = ref(1)
const rackBay = ref(5)
const rackX = ref(-16.2)
const rackZ = ref(10.5)

const drafts = ref<Record<number, { name: string; temp_regime: string; max_weight_kg: number }>>({})

function getDraft(z: { id: number; name: string; temp_regime: string; max_weight_kg: number }) {
  if (!drafts.value[z.id]) {
    drafts.value[z.id] = {
      name: z.name,
      temp_regime: z.temp_regime,
      max_weight_kg: z.max_weight_kg,
    }
  }
  return drafts.value[z.id]
}

async function saveZone(id: number) {
  const d = drafts.value[id]
  if (!d) return
  await store.updateZone(id, d)
}

async function submitRack() {
  await store.addRackBay({
    zone: rackZone.value,
    aisle: rackAisle.value,
    bay: rackBay.value,
    x: rackX.value,
    z: rackZ.value,
  })
}
</script>

<template>
  <div class="h-full overflow-y-auto bg-slate-50 p-4 sm:p-6 space-y-5">
    <div>
      <h1 class="text-xl font-bold text-slate-900">No-Code Конструктор склада</h1>
      <p class="text-xs text-slate-500">Настройка температурных режимов зон, лимитов веса и динамическое добавление стеллажных секций (синхронно с 3D)</p>
    </div>

    <div v-if="!canEdit" class="rounded-xl bg-amber-50 border border-amber-200 px-4 py-2.5 text-xs text-amber-800">
      Режим просмотра: редактировать топологию и зоны могут только роли <b>admin</b> и <b>manager</b>.
    </div>

    <!-- Zone Rules -->
    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div v-for="z in zones" :key="z.id" class="bg-white rounded-2xl border border-slate-200 p-4 space-y-3">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <span class="w-3 h-3 rounded-full" :style="{ backgroundColor: z.color_hex }" />
            <span class="font-bold text-sm">Зона {{ z.code }}</span>
          </div>
          <span class="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100">{{ z.temp_regime }}</span>
        </div>

        <label class="block space-y-1 text-xs">
          <span class="text-slate-500">Название</span>
          <input v-model="getDraft(z).name" :disabled="!canEdit" class="w-full rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs disabled:bg-slate-50" />
        </label>

        <div class="grid grid-cols-2 gap-2 text-xs">
          <label class="block space-y-1">
            <span class="text-slate-500">Режим</span>
            <select v-model="getDraft(z).temp_regime" :disabled="!canEdit" class="w-full rounded-xl border border-slate-300 px-2 py-1.5 bg-white disabled:bg-slate-50">
              <option value="dry">dry (сухой)</option>
              <option value="chilled">chilled (+4°C)</option>
              <option value="frozen">frozen (-18°C)</option>
            </select>
          </label>
          <label class="block space-y-1">
            <span class="text-slate-500">Лимит (кг)</span>
            <input v-model.number="getDraft(z).max_weight_kg" type="number" :disabled="!canEdit" class="w-full rounded-xl border border-slate-300 px-2 py-1.5 disabled:bg-slate-50" />
          </label>
        </div>

        <button
          v-if="canEdit"
          :disabled="store.busy"
          @click="saveZone(z.id)"
          class="w-full py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
        >
          <Save class="w-3.5 h-3.5" />
          <span>Сохранить зону</span>
        </button>
      </div>
    </div>

    <!-- Add Rack Bay Form -->
    <form v-if="canEdit" @submit.prevent="submitRack" class="bg-white rounded-2xl border border-slate-200 p-4 space-y-3">
      <div class="text-sm font-bold text-slate-900 flex items-center gap-2">
        <Layers class="w-4 h-4 text-blue-600" />
        <span>Добавить стеллажную секцию (+3 яруса/ячейки)</span>
      </div>
      <div class="grid grid-cols-2 sm:grid-cols-6 gap-2.5 text-xs items-end">
        <label class="block space-y-1">
          <span class="text-slate-500">Зона</span>
          <select v-model="rackZone" class="w-full rounded-xl border border-slate-300 px-2.5 py-2 bg-white">
            <option v-for="z in zones" :key="z.id" :value="z.code">{{ z.code }}</option>
          </select>
        </label>
        <label class="block space-y-1">
          <span class="text-slate-500">Аллея</span>
          <input v-model.number="rackAisle" type="number" min="1" max="9" class="w-full rounded-xl border border-slate-300 px-2.5 py-2" />
        </label>
        <label class="block space-y-1">
          <span class="text-slate-500">Секция (Bay)</span>
          <input v-model.number="rackBay" type="number" min="1" max="9" class="w-full rounded-xl border border-slate-300 px-2.5 py-2" />
        </label>
        <label class="block space-y-1">
          <span class="text-slate-500">Коорд. X (м)</span>
          <input v-model.number="rackX" type="number" step="0.5" class="w-full rounded-xl border border-slate-300 px-2.5 py-2" />
        </label>
        <label class="block space-y-1">
          <span class="text-slate-500">Коорд. Z (м)</span>
          <input v-model.number="rackZ" type="number" step="0.5" class="w-full rounded-xl border border-slate-300 px-2.5 py-2" />
        </label>
        <button type="submit" :disabled="store.busy" class="py-2 px-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-semibold flex items-center justify-center gap-1 cursor-pointer">
          <Plus class="w-4 h-4" />
          <span>Добавить</span>
        </button>
      </div>
    </form>

    <!-- Cells List (with delete for empty cells) -->
    <div class="bg-white rounded-2xl border border-slate-200 p-4 space-y-3">
      <div class="flex items-center justify-between">
        <h2 class="text-sm font-bold text-slate-900">Текущие ячейки ({{ cells.length }})</h2>
        <span class="text-xs text-slate-500">Свободные ячейки можно удалять</span>
      </div>
      <div class="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-6 gap-2">
        <div
          v-for="c in cells"
          :key="c.id"
          class="rounded-xl border px-2.5 py-2 text-[11px] flex items-center justify-between gap-1"
          :class="c.occupied ? 'border-blue-200 bg-blue-50/60' : 'border-emerald-200 bg-emerald-50/50'"
        >
          <div class="min-w-0">
            <div class="font-mono font-bold truncate">{{ c.code }}</div>
            <div class="text-[10px] text-slate-500">{{ c.max_weight_kg ?? 1000 }} кг</div>
          </div>
          <button
            v-if="canEdit && !c.occupied"
            @click="store.deleteEmptyCell(c.id)"
            class="p-1 rounded-lg text-rose-500 hover:bg-rose-100 cursor-pointer shrink-0"
            title="Удалить пустую ячейку"
          >
            <Trash2 class="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
