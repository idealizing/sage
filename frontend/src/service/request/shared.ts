const TOKEN_KEY = 'sage_access_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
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
