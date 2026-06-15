import { ApiError } from '@/shared/request'

/**
 * 把任意被 `throw` 出来的东西归一成一个对用户友好的中文短句。
 *
 * 背景:auth / knowledge / agents / mcp 的 store 在 try/catch 里把
 * 原始 unknown 通过 `{ success: false, error: e.message }` 回传,
 * 但 API 错误经 axios 拦截器后已经是 ApiError 实例,只有 `.message`
 * 是给用户看的;.detail 是后端 raw 结构(可能是 "Invalid credentials" /
 * 401 / 长 traceback),直接显示会泄露实现细节。
 *
 * 优先级:
 *  1. ApiError.message  (已经过 `normalizeBackendMessage` 的中文化)
 *  2. ApiError.detail  (兜底,某些后端没把 message 字段填好)
 *  3. 普通 Error.message
 *  4. 字符串直接返回
 *  5. fallback (默认 '操作失败')
 *
 * 用法:
 *   try { await authStore.login(...) }
 *   catch (e) { error.value = getApiErrorMessage(e) }
 */
export function getApiErrorMessage(e: unknown, fallback = '操作失败'): string {
  if (e == null) return fallback
  if (e instanceof ApiError) {
    return e.message || e.detail || fallback
  }
  if (e instanceof Error) {
    return e.message || fallback
  }
  if (typeof e === 'string') {
    return e
  }
  return fallback
}
