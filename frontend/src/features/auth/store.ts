import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { fetchLogin, fetchRegister, fetchMe, fetchLogout } from '@/features/auth/api'
import { setToken, clearToken, accessToken } from '@/shared/request/shared'
import { ApiError } from '@/shared/request'
import { getApiErrorMessage } from '@/shared/utils/error'

export type User = {
  id: string
  username: string
  display_name: string
  status: string
  created_at: string
}

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const token = accessToken
  const isLoading = ref(false)
  // authReady flips true once checkAuth() has finished its first probe
  // (success OR failure — 401 included). Guards and the renderer wait on
  // this so they never see a stale `token || user` state that lets an
  // expired token masquerade as logged in.
  const authReady = ref(false)

  // Strict: a session is authenticated only when BOTH a token AND a
  // user object are present. Routing decisions on `token || user` are
  // unsafe because an expired token is still in localStorage and
  // ``user`` is null until fetchMe() resolves.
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
    } catch (e: unknown) {
      return { success: false, error: getApiErrorMessage(e, '登录失败') }
    } finally {
      isLoading.value = false
    }
  }

  async function register(username: string, password: string, display_name?: string) {
    isLoading.value = true
    try {
      await fetchRegister(username, password, display_name || username)
      return await login(username, password)
    } catch (e: unknown) {
      return { success: false, error: getApiErrorMessage(e, '注册失败') }
    } finally {
      isLoading.value = false
    }
  }

  async function logout() {
    try {
      await fetchLogout()
    } catch (error: unknown) {
      console.warn('Server logout failed; clearing the local session.', error)
    }
    token.value = null
    user.value = null
    clearToken()

  }

  async function fetchUser() {
    if (!token.value) return
    try {
      user.value = await fetchMe()
    } catch (error: unknown) {
      user.value = null
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) clearToken()
      throw error
    }
  }

  async function checkAuth() {
    try {
      if (token.value) await fetchUser()
    } catch (error: unknown) {
      console.warn('Session validation failed.', error)
    } finally {
      // Mark the probe as done in finally so a 401 doesn't leave the
      // app hanging on a "not yet checked" state forever.
      authReady.value = true
    }
  }

  return { user, token, isLoading, isAuthenticated, isAdmin, authReady, login, register, logout, fetchUser, checkAuth }
})
