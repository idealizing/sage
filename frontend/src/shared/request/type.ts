export interface RequestOptions {
  url: string
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH'
  data?: any
  params?: Record<string, any>
  headers?: Record<string, string>
  signal?: AbortSignal
  responseType?: 'json' | 'text' | 'blob' | 'stream'
}
