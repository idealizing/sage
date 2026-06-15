import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { fetchLogin, fetchRegister, fetchMe, fetchLogout } from '@/features/auth/api'
import { setToken, clearToken, getToken } from '@/shared/request/shared'
import { useWorkspaceStore } from '@/features/workspace/store'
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
  const token = ref<string | null>(getToken())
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
      // 预加载工作空间，确保登录完成后 ChatView 挂载时 currentWorkspace 已就绪，
      // 避免 ChatView 因 currentWorkspace 为 null 而丢弃 ?sessionId URL 参数。
      const workspace = useWorkspaceStore()
      await workspace.fetchWorkspaces().catch(() => {})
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
    try { await fetchLogout() } catch {}
    token.value = null
    user.value = null
    clearToken()

    // 防止共享设备 / 浏览器场景下,前一个用户的工作空间残留泄露给新用户
    // (workspaces / currentWorkspace 内存 + localStorage['sage_current_workspace'])。
    const workspace = useWorkspaceStore()
    workspace.$reset()
    localStorage.removeItem('sage_current_workspace')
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
    try {
      if (token.value) await fetchUser()
    } finally {
      // Mark the probe as done in finally so a 401 doesn't leave the
      // app hanging on a "not yet checked" state forever.
      authReady.value = true
    }
  }

  return { user, token, isLoading, isAuthenticated, isAdmin, authReady, login, register, logout, fetchUser, checkAuth }
})
