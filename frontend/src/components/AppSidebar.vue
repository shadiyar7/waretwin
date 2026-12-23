<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  BarChart3,
  Box,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Cpu,
  Layers,
  LayoutGrid,
  LogOut,
  PackageCheck,
  Radio,
  Receipt,
  Smartphone,
  Sparkles,
} from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { useWarehouseStore } from '../stores/warehouse'

const auth = useAuthStore()
const store = useWarehouseStore()
const route = useRoute()
const router = useRouter()
const collapsed = ref(false)

function handleLogout() {
  store.disconnectWs()
  auth.logout()
  void router.push('/login')
}

const navItems = [
  { to: '/', label: '3D Двойник', icon: Box, badge: () => null },
  { to: '/inbound', label: 'Приёмка (ASN)', icon: PackageCheck, badge: () => store.openAsnCount || null },
  { to: '/orders', label: 'Заказы и Отбор', icon: ClipboardList, badge: () => store.openOrdersCount || null },
  { to: '/inventory', label: 'Остатки и Стеллажи', icon: Layers, badge: () => null },
  { to: '/analytics', label: 'Аналитика и What-If', icon: BarChart3, badge: () => null },
  { to: '/ai', label: 'AI-Оптимизация', icon: Sparkles, badge: () => null },
  { to: '/integrations', label: 'IoT и Интеграции', icon: Cpu, badge: () => null },
  { to: '/layout', label: 'Конструктор', icon: LayoutGrid, badge: () => null },
  { to: '/billing', label: 'Биллинг 3PL', icon: Receipt, badge: () => null },
  { to: '/mobile', label: 'ТСД Кладовщика', icon: Smartphone, badge: () => null },
]
</script>

<template>
  <aside
    class="shrink-0 bg-slate-900 text-slate-100 flex flex-col justify-between border-r border-slate-800 transition-all duration-200 z-40"
    :class="collapsed ? 'w-16' : 'w-56'"
  >
    <div class="p-3 space-y-5">
      <!-- Brand -->
      <div class="flex items-center justify-between gap-2 px-1">
        <div class="flex items-center gap-2.5 min-w-0">
          <div class="w-8 h-8 rounded-xl bg-blue-600 text-white flex items-center justify-center shrink-0 shadow-sm">
            <Box class="w-4 h-4" />
          </div>
          <div v-if="!collapsed" class="leading-tight truncate">
            <div class="text-sm font-bold text-white">WareTwin</div>
            <div class="text-[10px] text-slate-400">Enterprise 3D WMS</div>
          </div>
        </div>
        <button
          type="button"
          @click="collapsed = !collapsed"
          class="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer shrink-0"
          :title="collapsed ? 'Развернуть меню' : 'Свернуть меню'"
        >
          <ChevronRight v-if="collapsed" class="w-4 h-4" />
          <ChevronLeft v-else class="w-4 h-4" />
        </button>
      </div>

      <!-- Navigation -->
      <nav class="space-y-1">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="flex items-center justify-between gap-2.5 px-2.5 py-2 rounded-xl text-xs font-medium transition"
          :class="route.path === item.to
            ? 'bg-blue-600 text-white shadow-sm'
            : 'text-slate-300 hover:bg-slate-800 hover:text-white'"
          :title="collapsed ? item.label : undefined"
        >
          <div class="flex items-center gap-2.5 min-w-0">
            <component :is="item.icon" class="w-4 h-4 shrink-0" />
            <span v-if="!collapsed" class="truncate">{{ item.label }}</span>
          </div>
          <span
            v-if="!collapsed && item.badge()"
            class="px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-slate-800 text-blue-300"
            :class="route.path === item.to ? 'bg-blue-500 text-white' : ''"
          >
            {{ item.badge() }}
          </span>
        </RouterLink>
      </nav>
    </div>

    <!-- Bottom Live Status + User -->
    <div class="p-3 border-t border-slate-800 space-y-2">
      <div class="flex items-center gap-2 px-1.5 py-1.5 rounded-xl bg-slate-800/70 text-[11px]">
        <Radio class="w-3.5 h-3.5 shrink-0" :class="store.wsConnected ? 'text-emerald-400' : 'text-amber-400'" />
        <div v-if="!collapsed" class="min-w-0">
          <div class="font-semibold text-slate-200 truncate">{{ store.wsConnected ? 'Live Kafka + WS' : 'WS Reconnect...' }}</div>
          <div class="text-[10px] text-slate-400 truncate">{{ store.snapshot?.warehouse.code ?? 'WH-01' }} · 4 AGV</div>
        </div>
      </div>

      <div v-if="auth.user" class="flex items-center justify-between gap-2 px-1.5 py-1.5 rounded-xl bg-slate-800/50 text-[11px]">
        <div v-if="!collapsed" class="min-w-0">
          <div class="font-semibold text-white truncate">{{ auth.user.username }}</div>
          <div class="text-[10px] text-blue-300 uppercase tracking-wide truncate">{{ auth.user.role }}</div>
        </div>
        <button
          type="button"
          @click="handleLogout"
          class="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-800 cursor-pointer shrink-0"
          title="Выйти"
        >
          <LogOut class="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  </aside>
</template>
