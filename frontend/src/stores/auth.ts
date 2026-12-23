import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import type { TokenResponse, User } from '../types/wms'

const TOKEN_KEY = 'waretwin_jwt'
const USER_KEY = 'waretwin_user'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(localStorage.getItem(TOKEN_KEY))
  const user = ref<User | null>(
    (() => {
      try {
        const raw = localStorage.getItem(USER_KEY)
        return raw ? (JSON.parse(raw) as User) : null
      } catch {
        return null
      }
    })(),
  )
  const loading = ref(false)
  const error = ref<string | null>(null)

  const isAuthenticated = computed(() => Boolean(token.value && user.value))

  function hasRole(...roles: string[]): boolean {
    return Boolean(user.value && roles.includes(user.value.role))
  }

  function setSession(data: TokenResponse) {
    token.value = data.access_token
    user.value = data.user
    localStorage.setItem(TOKEN_KEY, data.access_token)
    localStorage.setItem(USER_KEY, JSON.stringify(data.user))
  }

  function logout() {
    token.value = null
    user.value = null
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  }

  async function login(username: string, password: string): Promise<boolean> {
    loading.value = true
    error.value = null
    try {
      const res = await fetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
      })
      if (!res.ok) {
        let msg = `HTTP ${res.status}`
        try {
          const d = (await res.json()) as { detail?: string }
          if (d?.detail) msg = d.detail
        } catch {
          // ignore
        }
        error.value = msg
        return false
      }
      const data = (await res.json()) as TokenResponse
      setSession(data)
      return true
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'Ошибка входа'
      return false
    } finally {
      loading.value = false
    }
  }

  async function fetchMe(): Promise<boolean> {
    if (!token.value) return false
    try {
      const res = await fetch('/api/v1/auth/me', {
        headers: { Authorization: `Bearer ${token.value}` },
      })
      if (!res.ok) {
        logout()
        return false
      }
      const me = (await res.json()) as User
      user.value = me
      localStorage.setItem(USER_KEY, JSON.stringify(me))
      return true
    } catch {
      return false
    }
  }

  return {
    token,
    user,
    loading,
    error,
    isAuthenticated,
    hasRole,
    login,
    fetchMe,
    logout,
  }
})
