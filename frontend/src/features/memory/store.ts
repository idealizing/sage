import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import {
  fetchCompleteGoalMemory,
  fetchCreateMemory,
  fetchDeleteMemory,
  fetchForgetMemory,
  fetchMemoryDetail,
  fetchMemoryList,
  fetchMemoryStats,
  fetchMemoryVisualization,
  fetchPinMemory,
  fetchReviveMemory,
  fetchUnpinMemory,
  fetchUpdateMemory,
} from '@/features/memory/api'
import type {
  ForgetPolicy,
  LifecycleFilter,
  MemoryDetail,
  MemoryListParams,
  MemoryPoint,
  MemoryReviveRequest,
  MemoryStats,
  MemoryType,
} from '@/features/memory/api'

// Re-export the list type alias so consumers can refer to it via the store.
export type { MemoryDetail } from '@/features/memory/api'

export interface MemoryFilters {
  query: string
  type: '' | MemoryType
  source: '' | string
  min_confidence: number
  /** rc.2:lifecycle 过滤 —— 'active'(默认)/ 'forgotten' / 'all'。 */
  lifecycle: LifecycleFilter
}

const DEFAULT_FILTERS: MemoryFilters = {
  query: '',
  type: '',
  source: '',
  min_confidence: 0,
  lifecycle: 'active',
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
      lifecycle: filters.value.lifecycle,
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
  /**
   * 加载详情。详情抽屉在"已遗忘" tab 上看 forgotten 记忆,
   * 必须传 lifecycle='all',否则后端 get_active 会返 None。
   */
  async function loadDetail(key: string, lifecycle: 'active' | 'all' = 'all') {
    detailLoading.value = true
    detailError.value = null
    try {
      currentDetail.value = await fetchMemoryDetail(key, lifecycle)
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
  /**
   * 创建一条记忆。
   *
   * 调用方契约(rc.2 严格互斥):
   * - **永久记忆**:都不传 forget_policy / expires_*
   * - **TTL 记忆**:只传 ``expires_in_days`` 或 ``expires_in_hours`` 之一
   *   (推荐相对天数,LLM/前端不必手算 UTC ISO)
   * - **目标记忆**:type='goal' + forget_policy(kind='goal'),不传任何 expires_*
   *
   * 后端会 400 拒绝混传。MemoryView 的 onCreate 用三选一的 lifecycle mode
   * 强制了这一点;其它调用方(如未来的 chat/REST 中转)请遵守。
   */
  async function createMemory(payload: {
    content: string
    type?: MemoryType
    confidence?: number
    entities?: string[]
    forget_policy?: ForgetPolicy
    expires_in_days?: number
    expires_in_hours?: number
    is_pinned?: boolean
  }) {
    const created = await fetchCreateMemory(payload)
    // Refresh the current page so totals / pagination stay accurate.
    await loadList()
    void loadStats()
    return created
  }

  async function updateMemory(key: string, payload: {
    content?: string
    confidence?: number
    entities?: string[]
    forget_policy?: ForgetPolicy
    is_pinned?: boolean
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
    void loadStats()
  }

  // ----- Lifecycle actions(rc.2)-----

  /**
   * 软标 forget —— 与 deleteMemory 不同,可 revive。
   * 列表当前若是 active 视图,该记忆从列表移除;若是 all/forgotten 视图,
   * 行更新成 forgotten 样式但留在列表里。
   */
  async function forgetMemory(key: string, reason: 'manual' | 'superseded' = 'manual') {
    const updated = await fetchForgetMemory(key, { reason })
    _applyLifecycleChange(key, updated)
    void loadStats()
    return updated
  }

  async function reviveMemory(key: string, payload: MemoryReviveRequest = {}) {
    const updated = await fetchReviveMemory(key, payload)
    _applyLifecycleChange(key, updated)
    void loadStats()
    return updated
  }

  async function pinMemory(key: string) {
    const updated = await fetchPinMemory(key)
    _applyLifecycleChange(key, updated)
    void loadStats()
    return updated
  }

  async function unpinMemory(key: string) {
    const updated = await fetchUnpinMemory(key)
    // unpin 可能立即触发 forgotten —— _applyLifecycleChange 处理两种状态
    _applyLifecycleChange(key, updated)
    void loadStats()
    return updated
  }

  async function completeGoalMemory(key: string) {
    const updated = await fetchCompleteGoalMemory(key)
    _applyLifecycleChange(key, updated)
    void loadStats()
    return updated
  }

  /**
   * Lifecycle 写操作的统一收尾:
   * - 在 list cache 里 patch / 移除该记录(根据当前 lifecycle 过滤决定)
   * - 同步 currentDetail
   * 抽公共逻辑避免 5 个 action 各自维护一份。
   */
  function _applyLifecycleChange(key: string, updated: MemoryDetail) {
    const idx = memories.value.findIndex(m => m.key === key)
    if (idx >= 0) {
      const lf = filters.value.lifecycle
      const visibleAfter =
        lf === 'all' ||
        (lf === 'active' && updated.lifecycle === 'active') ||
        (lf === 'forgotten' && updated.lifecycle === 'forgotten')
      if (visibleAfter) {
        memories.value[idx] = updated
      } else {
        memories.value = memories.value.filter(m => m.key !== key)
        total.value = Math.max(0, total.value - 1)
      }
    }
    if (currentDetail.value?.key === key) currentDetail.value = updated
  }

  // ----- Stats -----
  async function loadStats() {
    isLoadingStats.value = true
    try {
      stats.value = await fetchMemoryStats()
    } catch {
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
    } catch {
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
    // lifecycle (rc.2)
    forgetMemory, reviveMemory, pinMemory, unpinMemory, completeGoalMemory,
    // stats
    loadStats,
    // viz
    loadVisualization,
  }
})
