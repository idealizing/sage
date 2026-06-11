import axios, { AxiosError, type AxiosResponse } from 'axios'
import { getAuthorization, normalizeBackendMessage } from './shared'
import type { RequestOptions } from './type'

const baseURL = '/sage/api/v1'
export const API_BASE_URL = baseURL

const axiosInstance = axios.create({
  baseURL,
  timeout: 60000,
  withCredentials: true
})

axiosInstance.interceptors.request.use(config => {
  const auth = getAuthorization()
  if (auth) config.headers.Authorization = auth
  return config
})

axiosInstance.interceptors.response.use(
  response => response,
  (error) => {
    // 暂时禁用 refresh 逻辑 - 后端需要 cookie 我们没存
    // 401 错误直接透传给调用方
    return Promise.reject(error)
  }
)

export class ApiError extends Error {
  status?: number
  detail?: string
  constructor(message: string, status?: number, detail?: string) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

function extractMessage(err: AxiosError): { message: string; status?: number; detail?: string } {
  const status = err.response?.status
  const data: any = err.response?.data
  const detail = data?.detail || data?.message
  const message = normalizeBackendMessage(typeof detail === 'string' ? detail : err.message)
  return { message, status, detail: typeof detail === 'string' ? detail : undefined }
}

export async function request<T = any>(options: RequestOptions): Promise<T> {
  try {
    const res: AxiosResponse<T> = await axiosInstance.request<T>({
      url: options.url,
      method: options.method || 'GET',
      data: options.data,
      params: options.params,
      headers: options.headers,
      signal: options.signal,
      responseType: options.responseType
    })
    return res.data
  } catch (e) {
    const err = e as AxiosError
    const { message, status, detail } = extractMessage(err)
    throw new ApiError(message, status, detail)
  }
}

export default request
