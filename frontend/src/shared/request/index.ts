import axios, { AxiosError, type AxiosResponse } from 'axios'
import { clearToken, getAuthorization, getSessionGeneration, getToken, normalizeBackendMessage, setToken } from './shared'
import type { RequestOptions } from './type'

export const API_BASE_URL = '/sage/api/v1'
const axiosInstance = axios.create({ baseURL: API_BASE_URL, timeout: 60000, withCredentials: true })
axiosInstance.interceptors.request.use(config => {
  const auth = getAuthorization()
  if (auth) config.headers.Authorization = auth
  return config
})

export class ApiError extends Error {
  constructor(message: string, public status?: number, public detail?: string) {
    super(message)
  }
}

let refreshPromise: Promise<void> | null = null

/** Share token rotation across concurrent REST and streaming requests. */
export async function refreshAccessToken(previousToken: string) {
  if (getToken() !== previousToken) return
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const response = await axios.post<{ access_token: string }>(`${API_BASE_URL}/auth/refresh`, null, {
        withCredentials: true,
        timeout: 15000,
      })
      if (!response.data.access_token) throw new ApiError('登录续期失败', 401)
      // A response from before logout must never restore that session.
      if (getToken() === previousToken) setToken(response.data.access_token, true)
    })().catch((error: unknown) => {
      const status = axios.isAxiosError(error) ? error.response?.status : undefined
      if ((status === 401 || status === 403) && getToken() === previousToken) clearToken()
      throw error
    }).finally(() => { refreshPromise = null })
  }
  await refreshPromise
}

function extractMessage(err: AxiosError): { message: string; status?: number; detail?: string } {
  const status = err.response?.status
  const data: unknown = err.response?.data
  let detail: unknown
  if (typeof data === 'object' && data !== null) {
    const payload = data as Record<string, unknown>
    detail = payload.detail ?? payload.message
  }
  return {
    message: normalizeBackendMessage(typeof detail === 'string' ? detail : err.message),
    status,
    detail: typeof detail === 'string' ? detail : undefined,
  }
}

export async function request<T = unknown>(options: RequestOptions): Promise<T> {
  const generation = getSessionGeneration()
  const ensureSameSession = () => {
    if (generation !== getSessionGeneration()) throw new DOMException('Session changed', 'AbortError')
  }
  const previousToken = getToken()
  const execute = () => axiosInstance.request<T>({
    url: options.url, method: options.method || 'GET', data: options.data,
    params: options.params, headers: options.headers, signal: options.signal,
    responseType: options.responseType,
  })
  try {
    let res: AxiosResponse<T>
    try {
      res = await execute()
    } catch (error: unknown) {
      const canRefresh = previousToken && options.url !== '/auth/refresh' &&
        options.url !== '/auth/login' && options.url !== '/auth/register' &&
        axios.isAxiosError(error) && error.response?.status === 401
      if (!canRefresh) throw error
      ensureSameSession()
      await refreshAccessToken(previousToken)
      ensureSameSession()
      if (!getToken()) throw new ApiError('登录已过期，请重新登录', 401)
      res = await execute()
    }
    ensureSameSession()
    return res.data
  } catch (error: unknown) {
    if (axios.isCancel(error)) throw new DOMException('Request aborted', 'AbortError')
    if (!axios.isAxiosError(error)) throw error
    const { message, status, detail } = extractMessage(error)
    throw new ApiError(message, status, detail)
  }
}

/** Retry only an HTTP 401 received before an SSE response starts. */
export async function fetchWithAuth(url: string, options: NonNullable<Parameters<typeof fetch>[1]>): Promise<Response> {
  const generation = getSessionGeneration()
  const ensureSameSession = () => {
    if (generation !== getSessionGeneration()) throw new DOMException('Session changed', 'AbortError')
  }
  const previousToken = getToken()
  const execute = () => {
    const headers = new Headers(options.headers)
    const authorization = getAuthorization()
    if (authorization) headers.set('Authorization', authorization)
    else headers.delete('Authorization')
    return fetch(url, { ...options, headers, credentials: 'include' })
  }
  let response = await execute()
  if (response.status === 401 && previousToken) {
    await response.body?.cancel()
    ensureSameSession()
    await refreshAccessToken(previousToken)
    ensureSameSession()
    options.signal?.throwIfAborted()
    if (!getToken()) throw new ApiError('登录已过期，请重新登录', 401)
    response = await execute()
  }
  ensureSameSession()
  return response
}

export default request
