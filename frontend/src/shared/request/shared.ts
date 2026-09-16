import { ref, watch } from 'vue'

const TOKEN_KEY = 'sage_access_token'
export const accessToken = ref<string | null>(localStorage.getItem(TOKEN_KEY))

const sessionGeneration = ref(0)
export function getSessionGeneration() { return sessionGeneration.value }
export function onSessionChange(reset: () => void) {
  watch(sessionGeneration, reset, { flush: 'sync' })
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string, refresh = false) {
  if (!refresh) sessionGeneration.value += 1
  accessToken.value = token
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  sessionGeneration.value += 1
  accessToken.value = null
  localStorage.removeItem(TOKEN_KEY)
}

export function getAuthorization(): string | null {
  const token = getToken()
  return token ? `Bearer ${token}` : null
}

const backendMessageMap: Record<string, string> = {
  'Invalid username or password': '用户名或密码错误',
  'Username already exists': '用户名已存在',
  'Token has expired': '登录已过期，请重新登录',
  'Not authenticated': '请先登录'
}

export function normalizeBackendMessage(message: string | undefined): string {
  if (!message) return '请求失败'
  return backendMessageMap[message] || message
}
