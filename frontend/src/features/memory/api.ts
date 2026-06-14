import { request } from '@/shared/request'

// ----- Management surface (Phase 2: migrated from /memory-viz) -----

export type MemoryType = 'entity' | 'preference' | 'fact' | 'event'
export type MemorySource = 'chat' | 'mcp' | 'web' | string

export interface MemoryDetail {
  key: string
  type: MemoryType
  content: string
  keyword: string
  confidence: number
  source_session: string | null
  source: MemorySource | null
  entities: string[]
  metadata: Record<string, any>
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
  metadata?: Record<string, any>
}

export interface MemoryUpdateRequest {
  content?: string
  confidence?: number
  entities?: string[]
  metadata?: Record<string, any>
}

function toQuery(params: MemoryListParams | Record<string, any>): string {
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

export function fetchMemoryVisualization(method: 'pca' | 'umap' | 'tsne' = 'pca') {
  return request<{ points: MemoryPoint[]; clusters: any[]; stats: any }>({
    url: `/memory-viz/visualize?method=${method}`,
    method: 'GET',
  })
}
