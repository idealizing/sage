import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import {
  fetchCreateMemory,
  fetchDeleteMemory,
  fetchMemoryDetail,
  fetchMemoryList,
  fetchMemoryStats,
  fetchMemoryVisualization,
  fetchUpdateMemory,
} from '@/features/memory/api'
import type {
  MemoryDetail,
  MemoryListParams,
  MemoryPoint,
  MemoryStats,
} from '@/features/memory/api'

// Re-export the list type alias so consumers can refer to it via the store.
export type { MemoryDetail } from '@/features/memory/api'

export interface MemoryFilters {
  query: string
  type: '' | 'entity' | 'preference' | 'fact' | 'event'
  source: '' | string
  min_confidence: number
}

const DEFAULT_FILTERS: MemoryFilters = {
  query: '',
  type: '',
  source: '',
  min_confidence: 0,
}

export const useMemoryStore = defineStore('memory', () => {
  // ----- Management list state -----
  const memories = ref<MemoryDetail[]>([])
  const total = ref(0)
  const page = ref(1)
  const pageSize = ref(50)
  const filters = ref<MemoryFilters>({ ...DEFAULT_FILTERS })
  const isLoadingList = ref(false)
  const listError = ref<string | null>(null)

  // ----- Detail drawer state -----
  const currentDetail = ref<MemoryDetail | null>(null)
  const detailLoading = ref(false)
  const detailError = ref<string | null>(null)

  // ----- Stats -----
  const stats = ref<MemoryStats | null>(null)
  const isLoadingStats = ref(false)

  // ----- Visualization (unchanged surface, fed by /memory-viz) -----
  const points = ref<MemoryPoint[]>([])
  const isLoadingViz = ref(false)
  const vizMethod = ref<'pca' | 'umap' | 'tsne'>('pca')

  // ----- Computed: filter params for the API call -----
  const listParams = computed<MemoryListParams>(() => {
    const p: MemoryListParams = {
      page: page.value,
      page_size: pageSize.value,
    }
    const q = filters.value.query.trim()
    if (q) p.query = q
    if (filters.value.type) p.type = filters.value.type
    if (filters.value.source) p.source = filters.value.source
    if (filters.value.min_confidence > 0) p.min_confidence = filters.value.min_confidence
    return p
  })

  // ----- List actions -----
  async function loadList() {
    isLoadingList.value = true
    listError.value = null
    try {
      const res = await fetchMemoryList(listParams.value)
      memories.value = res.items || []
      total.value = res.total
      page.value = res.page
      pageSize.value = res.page_size
    } catch (e) {
      listError.value = e instanceof Error ? e.message : String(e)
      memories.value = []
      total.value = 0
    } finally {
      isLoadingList.value = false
    }
  }

  /**
   * 收口:setFilter + 自动 reset page=1 + loadList。
   *
   * 之前 MemoryList 5 个 onChange handler 各自重复
   *   memoryStore.setFilter('x', v); void memoryStore.loadList()
   * 模式;现在统一走这个 action。
   */
  async function setFilterAndLoad<K extends keyof MemoryFilters>(
    key: K,
    value: MemoryFilters[K]
  ): Promise<void> {
    filters.value[key] = value
    page.value = 1
    await loadList()
  }

  function setFilter<K extends keyof MemoryFilters>(key: K, value: MemoryFilters[K]) {
    filters.value[key] = value
    page.value = 1  // filter change → first page
  }

  /**
   * 设置页码并 reload。Page 变化不影响 filters;放在 store 里集中触发 loadList。
   */
  async function setPageAndLoad(p: number): Promise<void> {
    if (p === page.value) return
    page.value = p
    await loadList()
  }

  function setPage(p: number) {
    page.value = p
  }

  function resetFilters() {
    filters.value = { ...DEFAULT_FILTERS }
    page.value = 1
  }

  // ----- Detail actions -----
  async function loadDetail(key: string) {
    detailLoading.value = true
    detailError.value = null
    try {
      currentDetail.value = await fetchMemoryDetail(key)
    } catch (e) {
      detailError.value = e instanceof Error ? e.message : String(e)
      currentDetail.value = null
    } finally {
      detailLoading.value = false
    }
  }

  function clearDetail() {
    currentDetail.value = null
    detailError.value = null
  }

  // ----- Mutate actions -----
  async function createMemory(payload: {
    content: string
    type?: 'entity' | 'preference' | 'fact' | 'event'
    confidence?: number
    entities?: string[]
  }) {
    const created = await fetchCreateMemory(payload)
    // Refresh the current page so totals / pagination stay accurate.
    await loadList()
    return created
  }

  async function updateMemory(key: string, payload: {
    content?: string
    confidence?: number
    entities?: string[]
  }) {
    const updated = await fetchUpdateMemory(key, payload)
    // Update inline in the list cache.
    const idx = memories.value.findIndex(m => m.key === key)
    if (idx >= 0) memories.value[idx] = updated
    if (currentDetail.value?.key === key) currentDetail.value = updated
    return updated
  }

  async function deleteMemory(key: string) {
    await fetchDeleteMemory(key)
    memories.value = memories.value.filter(m => m.key !== key)
    total.value = Math.max(0, total.value - 1)
    if (currentDetail.value?.key === key) currentDetail.value = null
  }

  // ----- Stats -----
  async function loadStats() {
    isLoadingStats.value = true
    try {
      stats.value = await fetchMemoryStats()
    } catch (e) {
      // stats 是非关键路径,失败只静默;UI 会自然不渲染 stats strip
      stats.value = null
    } finally {
      isLoadingStats.value = false
    }
  }

  // ----- Visualization -----
  async function loadVisualization(method: 'pca' | 'umap' | 'tsne' = 'pca') {
    isLoadingViz.value = true
    vizMethod.value = method
    try {
      const res = await fetchMemoryVisualization(method)
      points.value = res?.points || []
    } catch (e) {
      // viz 失败也只静默(原行为)
      points.value = []
    } finally {
      isLoadingViz.value = false
    }
  }

  return {
    // state
    memories, total, page, pageSize, filters, isLoadingList, listError,
    currentDetail, detailLoading, detailError,
    stats, isLoadingStats,
    points, isLoadingViz, vizMethod,
    // list
    loadList, setFilter, setPage, setFilterAndLoad, setPageAndLoad, resetFilters, listParams,
    // detail
    loadDetail, clearDetail,
    // mutate
    createMemory, updateMemory, deleteMemory,
    // stats
    loadStats,
    // viz
    loadVisualization,
  }
})
