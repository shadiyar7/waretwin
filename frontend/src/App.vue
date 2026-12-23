<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { useWarehouseStore } from './stores/warehouse'
import AppSidebar from './components/AppSidebar.vue'

const store = useWarehouseStore()

onMounted(async () => {
  await store.loadSnapshot()
  store.connectWs()
})

onBeforeUnmount(() => {
  store.disconnectWs()
})
</script>

<template>
  <div class="flex w-screen h-screen overflow-hidden bg-slate-100">
    <AppSidebar />

    <main class="relative flex-1 min-w-0 h-full overflow-hidden">
      <RouterView />

      <!-- Loading overlay -->
      <div
        v-if="store.loading"
        class="fixed inset-0 z-50 bg-slate-100/80 backdrop-blur-xs flex items-center justify-center text-sm font-semibold text-slate-700"
      >
        Загрузка цифрового двойника склада...
      </div>

      <!-- Toast notification -->
      <div
        v-if="store.toast"
        class="fixed bottom-4 right-4 z-50 rounded-xl px-4 py-2.5 text-xs font-semibold shadow-lg border"
        :class="store.toast.tone === 'error'
          ? 'bg-rose-600 text-white border-rose-500'
          : store.toast.tone === 'success'
            ? 'bg-emerald-600 text-white border-emerald-500'
            : 'bg-slate-900 text-white border-slate-700'"
      >
        {{ store.toast.text }}
      </div>
    </main>
  </div>
</template>
