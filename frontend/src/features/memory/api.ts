import { request } from '@/shared/request'

export interface MemoryStats {
  total: number
  types: Record<string, number>
  oldest: string | null
  newest: string | null
}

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

export function fetchMemoryStats() {
  return request<MemoryStats>({
    url: '/memory-viz/stats',
    method: 'GET'
  })
}

export function fetchMemoryVisualization(method: 'pca' | 'umap' | 'tsne' = 'pca') {
  return request<{ points: MemoryPoint[]; clusters: any[]; stats: any }>({
    url: `/memory-viz/visualize?method=${method}`,
    method: 'GET'
  })
}

export function fetchDeleteMemory(memoryKey: string) {
  const encoded = encodeURIComponent(memoryKey)
  return request<{ success: boolean }>({
    url: `/memory-viz/memories/${encoded}`,
    method: 'DELETE'
  })
}
