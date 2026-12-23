<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Box, Lock, ShieldCheck, User as UserIcon } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { useWarehouseStore } from '../stores/warehouse'

const auth = useAuthStore()
const wms = useWarehouseStore()
const router = useRouter()

const username = ref('admin')
const password = ref('admin123')

const demoAccounts = [
  { label: 'Администратор', role: 'admin', user: 'admin', pass: 'admin123', color: 'border-blue-200 bg-blue-50 text-blue-800' },
  { label: 'Диспетчер двора', role: 'dispatcher', user: 'dispatcher', pass: 'disp123', color: 'border-cyan-200 bg-cyan-50 text-cyan-800' },
  { label: 'Кладовщик ТСД', role: 'operator', user: 'operator', pass: 'oper123', color: 'border-emerald-200 bg-emerald-50 text-emerald-800' },
  { label: 'Клиент Kaspi (RO)', role: 'client', user: 'client', pass: 'client123', color: 'border-purple-200 bg-purple-50 text-purple-800' },
]

function fill(u: string, p: string) {
  username.value = u
  password.value = p
}

async function onSubmit() {
  const ok = await auth.login(username.value.trim(), password.value)
  if (ok) {
    wms.disconnectWs()
    await wms.loadSnapshot()
    wms.connectWs()
    await router.push('/')
  }
}
</script>

<template>
  <div class="min-h-screen w-full bg-slate-900 flex items-center justify-center p-4">
    <div class="w-full max-w-md bg-white rounded-3xl shadow-2xl overflow-hidden border border-slate-200">
      <div class="bg-slate-900 text-white p-6 space-y-2 border-b border-slate-800">
        <div class="flex items-center gap-3">
          <div class="w-10 h-10 rounded-2xl bg-blue-600 flex items-center justify-center">
            <Box class="w-5 h-5" />
          </div>
          <div>
            <h1 class="text-lg font-bold tracking-tight">WareTwin 3D WMS</h1>
            <p class="text-xs text-slate-400">JWT · RBAC · Multi-Tenant · Outbox/Kafka</p>
          </div>
        </div>
      </div>

      <form @submit.prevent="onSubmit" class="p-6 space-y-4">
        <div v-if="auth.error" class="rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2 text-xs font-medium text-rose-700">
          {{ auth.error }}
        </div>

        <label class="block space-y-1 text-xs">
          <span class="font-semibold text-slate-600">Логин</span>
          <div class="relative">
            <UserIcon class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input v-model="username" required autocomplete="username" class="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-blue-500" />
          </div>
        </label>

        <label class="block space-y-1 text-xs">
          <span class="font-semibold text-slate-600">Пароль</span>
          <div class="relative">
            <Lock class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input v-model="password" type="password" required autocomplete="current-password" class="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-blue-500" />
          </div>
        </label>

        <button
          type="submit"
          :disabled="auth.loading"
          class="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold flex items-center justify-center gap-2 transition cursor-pointer disabled:opacity-50"
        >
          <ShieldCheck class="w-4 h-4" />
          <span>{{ auth.loading ? 'Вход...' : 'Войти в систему' }}</span>
        </button>

        <div class="pt-3 border-t border-slate-100 space-y-2">
          <div class="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Демо-аккаунты (быстрая подстановка)</div>
          <div class="grid grid-cols-2 gap-2">
            <button
              v-for="acc in demoAccounts"
              :key="acc.user"
              type="button"
              @click="fill(acc.user, acc.pass)"
              class="rounded-xl border px-2.5 py-2 text-left text-[11px] transition hover:opacity-90 cursor-pointer"
              :class="acc.color"
            >
              <div class="font-bold">{{ acc.label }}</div>
              <div class="font-mono text-[10px] opacity-80">{{ acc.user }} / {{ acc.pass }}</div>
            </button>
          </div>
        </div>
      </form>
    </div>
  </div>
</template>
