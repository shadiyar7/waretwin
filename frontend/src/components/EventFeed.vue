<script setup lang="ts">
import { Activity } from 'lucide-vue-next'
import { useWarehouseStore } from '../stores/warehouse'

const store = useWarehouseStore()

function formatTime(iso: string) {
  try {
    return new Date(iso).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  } catch {
    return ''
  }
}
</script>

<template>
  <section
    v-if="store.snapshot"
    class="hidden lg:flex absolute bottom-4 left-3 z-20 w-76 max-h-52 flex-col glass-panel rounded-2xl p-3.5 gap-2 pointer-events-auto"
  >
    <div class="flex items-center justify-between text-xs font-semibold text-slate-700">
      <span class="flex items-center gap-1.5">
        <Activity class="w-3.5 h-3.5 text-blue-600" />
        <span>События Kafka → Redis</span>
      </span>
      <span class="text-[10px] text-slate-400">Audit Log</span>
    </div>

    <div class="overflow-y-auto space-y-1.5 pr-1">
      <div
        v-for="ev in store.snapshot.audit_events.slice(0, 8)"
        :key="ev.id"
        class="rounded-xl bg-white/70 border border-slate-200/70 px-2.5 py-1.5 text-[11px] leading-snug"
      >
        <div class="flex items-center justify-between gap-2 text-slate-400 font-mono text-[10px]">
          <span class="text-blue-700 font-semibold truncate">{{ ev.event_type }}</span>
          <span class="shrink-0">{{ formatTime(ev.created_at) }}</span>
        </div>
        <div class="text-slate-700 mt-0.5">
          {{ (ev.payload?.message as string) || `${ev.entity_type} #${ev.entity_id}` }}
        </div>
        <div v-if="ev.actor_username" class="text-[10px] text-slate-400 mt-0.5 font-mono">
          actor: {{ ev.actor_username }}
        </div>
      </div>
    </div>
  </section>
</template>
