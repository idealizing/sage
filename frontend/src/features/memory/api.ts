import { request } from '@/shared/request'

// ----- Management surface (Phase 2: migrated from /memory-viz) -----

export type MemoryType = 'entity' | 'preference' | 'fact' | 'event'
export type MemorySource = 'chat' | 'mcp' | 'web' | string

/**
 * 记忆 metadata 是开放 key-value 表(后端可能塞任意 JSON)。
 * 用 `unknown` 而非 `any`:使用方必须 narrow 才能进一步取值,避免
 * 隐式 any 链式污染整条调用栈。
 */
export type MemoryMetadata = Record<string, unknown>

export interface MemoryDetail {
  key: string
  type: MemoryType
  content: string
  keyword: string
  confidence: number
  source_session: string | null
  source: MemorySource | null
  entities: string[]
  metadata: MemoryMetadata
  created_at: string
  updated_at: string
  score?: number | null
}

export interface MemoryListResponse {
  items: MemoryDetail[]
  total: number
  page: number
  page_size: number
}

export interface MemoryStats {
  total: number
  types: Record<string, number>
  sources: Record<string, number>
  oldest: string | null
  newest: string | null
}

export interface MemoryListParams {
  query?: string
  type?: MemoryType
  source?: MemorySource
  min_confidence?: number
  page?: number
  page_size?: number
}

export interface MemoryCreateRequest {
  content: string
  type?: MemoryType
  confidence?: number
  source_session?: string
  entities?: string[]
  metadata?: MemoryMetadata
}

export interface MemoryUpdateRequest {
  content?: string
  confidence?: number
  entities?: string[]
  metadata?: MemoryMetadata
}

function toQuery(params: MemoryListParams | Record<string, unknown>): string {
  const usp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue
    usp.set(k, String(v))
  }
  const s = usp.toString()
  return s ? `?${s}` : ''
}

export function fetchMemoryList(params: MemoryListParams = {}) {
  return request<MemoryListResponse>({
    url: `/memories${toQuery(params)}`,
    method: 'GET',
  })
}

export function fetchMemoryDetail(key: string) {
  // Backend uses {key:path}, so slashes in the key are URL-encoded.
  const encoded = encodeURIComponent(key)
  return request<MemoryDetail>({
    url: `/memories/${encoded}`,
    method: 'GET',
  })
}

export function fetchCreateMemory(payload: MemoryCreateRequest) {
  return request<MemoryDetail>({
    url: '/memories',
    method: 'POST',
    data: payload,
  })
}

export function fetchUpdateMemory(key: string, payload: MemoryUpdateRequest) {
  const encoded = encodeURIComponent(key)
  return request<MemoryDetail>({
    url: `/memories/${encoded}`,
    method: 'PATCH',
    data: payload,
  })
}

export function fetchDeleteMemory(key: string) {
  const encoded = encodeURIComponent(key)
  return request<null>({
    url: `/memories/${encoded}`,
    method: 'DELETE',
  })
}

export function fetchMemoryStats() {
  return request<MemoryStats>({
    url: '/memories/stats',
    method: 'GET',
  })
}

// ----- Visualization surface (unchanged) -----

export interface MemoryPoint {
  x: number
  y: number
  cluster: number
  memory_key: string
  content: string
  type: string
  confidence: number
  created_at: string
  keyword: string
}

/**
 * Viz 接口的 `clusters` / `stats` 是后端 ad-hoc 字段,前端只用
 * `points`,其它字段用 `unknown` 兜底(不强制 consumers 处理)。
 */
export interface MemoryVisualizationResponse {
  points: MemoryPoint[]
  clusters: unknown[]
  stats: Record<string, unknown>
}

export function fetchMemoryVisualization(method: 'pca' | 'umap' | 'tsne' = 'pca') {
  return request<MemoryVisualizationResponse>({
    url: `/memory-viz/visualize?method=${method}`,
    method: 'GET',
  })
}
