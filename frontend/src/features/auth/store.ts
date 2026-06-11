import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { fetchLogin, fetchRegister, fetchMe, fetchLogout } from '@/features/auth/api'
import { setToken, clearToken, getToken } from '@/shared/request/shared'

export type User = {
  id: string
  username: string
  display_name: string
  status: string
  created_at: string
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const token = ref<string | null>(getToken())
  const isLoading = ref(false)

  const isAuthenticated = computed(() => !!token.value && !!user.value)
  const isAdmin = computed(() => false)

  async function login(username: string, password: string) {
    isLoading.value = true
    try {
      const res = await fetchLogin(username, password)
      token.value = res.access_token
      setToken(res.access_token)
      await fetchUser()
      return { success: true }
    } catch (e: any) {
      return { success: false, error: e.message || '登录失败' }
    } finally {
      isLoading.value = false
    }
  }

  async function register(username: string, password: string, display_name?: string) {
    isLoading.value = true
    try {
      await fetchRegister(username, password, display_name || username)
      return await login(username, password)
    } catch (e: any) {
      return { success: false, error: e.message || '注册失败' }
    } finally {
      isLoading.value = false
    }
  }

  async function logout() {
    try { await fetchLogout() } catch {}
    token.value = null
    user.value = null
    clearToken()
  }

  async function fetchUser() {
    if (!token.value) return
    try {
      user.value = await fetchMe()
    } catch {
      token.value = null
      user.value = null
      clearToken()
    }
  }

  async function checkAuth() {
    if (token.value) await fetchUser()
  }

  return { user, token, isLoading, isAuthenticated, isAdmin, login, register, logout, fetchUser, checkAuth }
})
