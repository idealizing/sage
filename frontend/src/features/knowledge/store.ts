import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import {
  fetchKnowledgeBases,
  fetchCreateKB,
  fetchUpdateKB,
  fetchDeleteKB,
  fetchKBById,
  fetchDocuments,
  fetchDocumentStatusSummary,
  fetchUploadDocument,
  fetchDeleteDocument,
  fetchReindexDocument,
  fetchBatchDeleteDocuments,
  fetchBatchReindexDocuments,
  fetchDocumentDetail,
  fetchDocumentChunks
} from '@/features/knowledge/api'
import type {
  KnowledgeBaseItem,
  DocumentItem,
  DocumentDetail,
  DocumentChunkItem,
  DocumentStatusSummaryItem,
  SearchHit,
} from '@/features/knowledge/api'
import { getApiErrorMessage } from '@/shared/utils/error'

export type Document = DocumentItem
export type KnowledgeBase = KnowledgeBaseItem

// Backend document statuses that the worker actually emits (worker.py: parsing/chunking/embedding).
// 'processing' is the legacy frontend name and is no longer used in predicates.
export type DocumentStatus = 'uploading' | 'queued' | 'parsing' | 'chunking' | 'embedding' | 'ready' | 'failed' | 'deleted'

export const PENDING_STATUSES: DocumentStatus[] = ['uploading', 'queued', 'parsing', 'chunking', 'embedding']
export const FAILED_STATUSES: DocumentStatus[] = ['failed']
export const READY_STATUSES: DocumentStatus[] = ['ready']

export function isPending(d: Pick<Document, 'status'>): boolean {
  return PENDING_STATUSES.includes(d.status as DocumentStatus)
}

export interface UploadTask {
  id: string
  file: File
  status: 'queued' | 'uploading' | 'success' | 'failed'
  progress: number
  error?: string
  documentId?: string
}

export const useKnowledgeStore = defineStore('knowledge', () => {
  const knowledgeBases = ref<KnowledgeBase[]>([])
  const currentKB = ref<KnowledgeBase | null>(null)
  const documents = ref<Document[]>([])
  const documentsTotal = ref(0)
  const documentsPage = ref(1)
  const documentsPageSize = ref(50)
  const documentsQuery = ref('')
  const documentsStatusFilter = ref<'all' | 'pending' | 'ready' | 'failed'>('all')
  const isLoading = ref(false)
  let statusPolling: ReturnType<typeof setInterval> | null = null

  // KB list filters
  const kbSearchQuery = ref('')
  const kbSortBy = ref<'updated' | 'name' | 'docs'>('updated')
  const kbArchivedFilter = ref<'active' | 'archived' | 'all'>('active')
  // Phase 1: list view toggle (cards vs. table). Persisted in localStorage so
  // the user's preference survives reload. Default is 'cards' to match the
  // pre-Phase 1 look — flipping to 'table' is a deliberate user choice.
  const kbViewMode = ref<'cards' | 'table'>(
    (typeof localStorage !== 'undefined' && localStorage.getItem('sage_kb_view_mode') as 'cards' | 'table') || 'cards'
  )

  // Aggregates over the *current* kb list view (post filter+sort). Drives the
  // StatsStrip on the KB list page. The list filter is honoured so a
  // workspace admin viewing "archived only" sees archived-only totals.
  const kbStats = computed(() => {
    const list = filteredKnowledgeBases.value
    const docCount = list.reduce((s, kb) => s + (kb.document_count || 0), 0)
    const processingCount = list.reduce((s, kb) => s + (kb.processing_document_count || 0), 0)
    const failedCount = list.reduce((s, kb) => s + (kb.failed_document_count || 0), 0)
    const readyCount = list.reduce((s, kb) => s + (kb.ready_document_count || 0), 0)
    const totalSize = list.reduce((s, kb) => s + (kb.total_size_bytes || 0), 0)
    return {
      kbCount: list.length,
      docCount,
      processingCount,
      failedCount,
      readyCount,
      totalSizeBytes: totalSize,
    }
  })

  function setViewMode(mode: 'cards' | 'table') {
    kbViewMode.value = mode
    try { localStorage.setItem('sage_kb_view_mode', mode) } catch {}
  }
  const filteredKnowledgeBases = computed(() => {
    const q = kbSearchQuery.value.trim().toLowerCase()
    let list = knowledgeBases.value
    if (q) list = list.filter(kb => kb.name.toLowerCase().includes(q))
    if (kbArchivedFilter.value !== 'all') {
      list = list.filter(kb => kb.status === kbArchivedFilter.value)
    }
    list = [...list].sort((a, b) => {
      if (kbSortBy.value === 'name') return a.name.localeCompare(b.name)
      if (kbSortBy.value === 'docs') {
        return (b.document_count || 0) - (a.document_count || 0)
      }
      const at = a.updated_at || a.created_at || ''
      const bt = b.updated_at || b.created_at || ''
      return bt.localeCompare(at)
    })
    return list
  })

  // Document list (current page). Status filter is applied client-side on the
  // current page only — server-side ?status= is the source of truth for totals.
  const filteredDocuments = computed(() => {
    if (documentsStatusFilter.value === 'all') return documents.value
    if (documentsStatusFilter.value === 'pending') return documents.value.filter(isPending)
    if (documentsStatusFilter.value === 'ready') return documents.value.filter(d => d.status === 'ready')
    return documents.value.filter(d => d.status === 'failed')
  })

  // Counts for the status tabs. Sourced from the KB-level aggregation fields
  // (not from the current page) so the counts match the workspace truth even
  // when the page is filtered.
  const statusCounts = computed(() => {
    const kb = currentKB.value
    if (!kb) return { all: 0, pending: 0, ready: 0, failed: 0 }
    return {
      all: kb.document_count ?? 0,
      pending: kb.processing_document_count ?? 0,
      ready: kb.ready_document_count ?? 0,
      failed: kb.failed_document_count ?? 0,
    }
  })

  // Detail page upload queue
  const uploadQueue = ref<UploadTask[]>([])
  const isUploading = computed(() =>
    uploadQueue.value.some(t => t.status === 'uploading' || t.status === 'queued')
  )

  // Document detail
  const currentDocumentDetail = ref<DocumentDetail | null>(null)
  const currentDocumentChunks = ref<DocumentChunkItem[]>([])
  const currentDocumentChunksTotal = ref(0)
  const chunksLoading = ref(false)

  // KB search
  const kbSearchResults = ref<SearchHit[]>([])
  const kbSearching = ref(false)
  const lastKbSearchQuery = ref('')

  // ==================== KB list ops ====================
  async function fetchKBs(workspaceId: string, includeArchived?: boolean) {
    // When the caller omits ``includeArchived``, derive it from the
    // archived filter so toggling the filter UI re-fetches the right set.
    // The previous default of ``false`` meant ``kbArchivedFilter='archived'``
    // never actually loaded archived KBs from the backend.
    const include = includeArchived ?? (kbArchivedFilter.value !== 'active')
    isLoading.value = true
    try {
      const list = await fetchKnowledgeBases(workspaceId, include)
      knowledgeBases.value = list || []
    } finally {
      isLoading.value = false
    }
  }

  async function createKnowledgeBase(workspaceId: string, name: string, description = '') {
    const kb = await fetchCreateKB(workspaceId, { name, description })
    if (kb) {
      knowledgeBases.value.push(kb)
    }
    return kb
  }

  async function updateKnowledgeBase(kbId: string, data: { name?: string; description?: string; status?: string }) {
    const kb = await fetchUpdateKB(kbId, data)
    if (kb) {
      const idx = knowledgeBases.value.findIndex(k => k.id === kbId)
      if (idx >= 0) knowledgeBases.value[idx] = kb
      if (currentKB.value?.id === kbId) currentKB.value = kb
    }
    return kb
  }

  async function archiveKnowledgeBase(kbId: string) {
    return await updateKnowledgeBase(kbId, { status: 'archived' })
  }

  async function unarchiveKnowledgeBase(kbId: string) {
    return await updateKnowledgeBase(kbId, { status: 'active' })
  }

  async function setArchivedFilter(
    value: 'active' | 'archived' | 'all',
    workspaceId: string | null,
  ) {
    // Centralised so the Phase 1 KB list UI doesn't have to remember to
    // re-fetch after flipping the filter. ``workspaceId === null`` skips
    // the fetch (still updates the local filter ref) — useful before the
    // workspace store has resolved on a cold reload.
    kbArchivedFilter.value = value
    if (workspaceId) {
      await fetchKBs(workspaceId, value !== 'active')
    }
  }

  async function deleteKnowledgeBase(kbId: string) {
    await fetchDeleteKB(kbId)
    knowledgeBases.value = knowledgeBases.value.filter(k => k.id !== kbId)
    if (currentKB.value?.id === kbId) currentKB.value = null
  }

  async function fetchSingleKB(kbId: string) {
    // Phase 1 + Phase 1.1 hotfix: deep-link / hard-refresh of /knowledge/:kbId
    // needs aggregation fields. P0.8 made the single-KB GET return them.
    //
    // Three outcomes on the backend:
    //   200 → KB exists and is accessible; populate list cache + currentKB
    //   404 → KB does not exist; caller (KnowledgeDetailView) shows a
    //         "not found" empty state
    //   403 → KB exists but the user has no membership; caller shows a
    //         "no access" empty state
    // We rethrow the ApiError so the view can inspect ``err.status``.
    const kb = await fetchKBById(kbId)
    if (kb) {
      const idx = knowledgeBases.value.findIndex(k => k.id === kbId)
      if (idx >= 0) knowledgeBases.value[idx] = kb
      currentKB.value = kb
    }
    return kb
  }

  // ==================== KB detail ops ====================
  async function selectKB(kb: KnowledgeBase) {
    currentKB.value = kb
    documentsStatusFilter.value = 'all'
    documentsPage.value = 1
    await loadDocuments(kb.id, { page: 1 })
  }

  async function loadDocuments(
    kbId: string,
    opts: { page?: number; q?: string; status?: string } = {}
  ) {
    const page = opts.page ?? documentsPage.value
    documentsQuery.value = opts.q ?? documentsQuery.value
    const statusParam =
      opts.status !== undefined ? opts.status :
      documentsStatusFilter.value === 'all' ? undefined : documentsStatusFilter.value
    try {
      const res = await fetchDocuments(kbId, {
        page,
        pageSize: documentsPageSize.value,
        q: documentsQuery.value || undefined,
        status: statusParam,
      })
      documents.value = res.items
      documentsTotal.value = res.total
      documentsPage.value = res.page
      documentsPageSize.value = res.page_size
      startStatusPolling()
    } catch {
      documents.value = []
      documentsTotal.value = 0
    }
  }

  async function setDocumentsPage(page: number) {
    if (!currentKB.value) return
    await loadDocuments(currentKB.value.id, { page })
  }

  async function setDocumentsQuery(q: string) {
    documentsQuery.value = q
    if (!currentKB.value) return
    await loadDocuments(currentKB.value.id, { page: 1, q })
  }

  function enqueueUploads(kbId: string, files: File[]) {
    const tasks: UploadTask[] = files.map(file => ({
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      file,
      status: 'queued',
      progress: 0
    }))
    uploadQueue.value.push(...tasks)
    void processUploadQueue(kbId)
  }

  async function processUploadQueue(kbId: string) {
    while (true) {
      const next = uploadQueue.value.find(t => t.status === 'queued')
      if (!next) break
      next.status = 'uploading'
      next.progress = 0
      try {
        await uploadSingle(kbId, next)
        next.status = 'success'
        next.progress = 100
      } catch (e: unknown) {
        next.status = 'failed'
        next.error = getApiErrorMessage(e, '上传失败')
      }
    }
    setTimeout(() => {
      uploadQueue.value = uploadQueue.value.filter(t => t.status === 'uploading' || t.status === 'queued')
    }, 2000)
    // Refresh KB-level counts and the current page.
    if (currentKB.value?.id === kbId) {
      await loadDocuments(kbId)
    }
  }

  async function uploadSingle(kbId: string, task: UploadTask) {
    const res = await fetchUploadDocument(kbId, task.file)
    if (res?.document_id) {
      task.documentId = res.document_id
    }
  }

  function cancelUpload(taskId: string) {
    const task = uploadQueue.value.find(t => t.id === taskId)
    if (task && task.status !== 'uploading') {
      uploadQueue.value = uploadQueue.value.filter(t => t.id !== taskId)
    }
  }

  function clearFinishedUploads() {
    uploadQueue.value = uploadQueue.value.filter(t => t.status === 'uploading' || t.status === 'queued')
  }

  async function uploadDocument(kbId: string, file: File) {
    enqueueUploads(kbId, [file])
    return null
  }

  async function deleteDocument(docId: string) {
    await fetchDeleteDocument(docId)
    documents.value = documents.value.filter(d => d.id !== docId)
    documentsTotal.value = Math.max(0, documentsTotal.value - 1)
  }

  async function reindexDocument(docId: string) {
    return await fetchReindexDocument(docId)
  }

  async function batchDeleteDocuments(docIds: string[]) {
    const res = await fetchBatchDeleteDocuments(docIds)
    const removedSet = new Set(res.deleted)
    documents.value = documents.value.filter(d => !removedSet.has(d.id))
    documentsTotal.value = Math.max(0, documentsTotal.value - res.deleted_count)
    return res
  }

  async function batchReindexDocuments(docIds: string[]) {
    return await fetchBatchReindexDocuments(docIds)
  }

  // Lightweight polling: hit the dedicated status-summary endpoint with the
  // ids currently in the page, instead of re-fetching the entire document
  // list. Polling stops as soon as no pending docs are present.
  function startStatusPolling() {
    stopStatusPolling()
    statusPolling = setInterval(async () => {
      if (!currentKB.value || documents.value.length === 0) return
      const pending = documents.value.filter(isPending)
      if (pending.length === 0) { stopStatusPolling(); return }
      try {
        const summary: DocumentStatusSummaryItem[] = await fetchDocumentStatusSummary(
          currentKB.value.id,
          pending.map(d => d.id)
        )
        const byId = new Map(summary.map(s => [s.id, s]))
        for (const doc of pending) {
          const s = byId.get(doc.id)
          if (s) {
            doc.status = s.status
            doc.job_status = s.job_status
            doc.job_progress = s.job_progress
            doc.error_message = s.error_message
          }
        }
      } catch {}
    }, 3000)
  }

  function stopStatusPolling() {
    if (statusPolling) { clearInterval(statusPolling); statusPolling = null }
  }

  // ==================== Document detail ====================
  async function loadDocumentDetail(docId: string) {
    currentDocumentDetail.value = null
    currentDocumentChunks.value = []
    currentDocumentChunksTotal.value = 0
    chunksLoading.value = true
    try {
      const detail = await fetchDocumentDetail(docId)
      currentDocumentDetail.value = detail
      const res = await fetchDocumentChunks(docId, 1, 50)
      currentDocumentChunks.value = res.chunks
      currentDocumentChunksTotal.value = res.total
    } catch (e) {
      // UI shows error
    } finally {
      chunksLoading.value = false
    }
  }

  function clearDocumentDetail() {
    currentDocumentDetail.value = null
    currentDocumentChunks.value = []
    currentDocumentChunksTotal.value = 0
  }

  // ==================== KB search ====================
  async function searchInKB(kbId: string, query: string, topK = 10) {
    if (!query.trim()) {
      kbSearchResults.value = []
      lastKbSearchQuery.value = ''
      return
    }
    kbSearching.value = true
    lastKbSearchQuery.value = query
    try {
      const res = await (await import('@/features/knowledge/api')).fetchKBSearch({
        query, knowledge_base_ids: [kbId], top_k: topK
      })
      kbSearchResults.value = res.chunks || []
    } catch {
      kbSearchResults.value = []
    } finally {
      kbSearching.value = false
    }
  }

  function clearKBSearch() {
    kbSearchResults.value = []
    lastKbSearchQuery.value = ''
  }

  // ==================== Reset ====================
  function resetKBDetail() {
    currentKB.value = null
    documents.value = []
    documentsTotal.value = 0
    documentsPage.value = 1
    documentsQuery.value = ''
    documentsStatusFilter.value = 'all'
    uploadQueue.value = []
    stopStatusPolling()
  }

  return {
    // state
    knowledgeBases, currentKB, documents,
    documentsTotal, documentsPage, documentsPageSize,
    documentsQuery, documentsStatusFilter,
    isLoading,
    kbSearchQuery, kbSortBy, kbArchivedFilter, filteredKnowledgeBases,
    kbViewMode, kbStats,
    uploadQueue, isUploading,
    currentDocumentDetail, currentDocumentChunks, currentDocumentChunksTotal, chunksLoading,
    kbSearchResults, kbSearching, lastKbSearchQuery,
    statusCounts, filteredDocuments,
    // KB list
    fetchKBs,
    createKnowledgeBase, updateKnowledgeBase,
    archiveKnowledgeBase, unarchiveKnowledgeBase, deleteKnowledgeBase,
    setArchivedFilter, setViewMode, fetchSingleKB,
    // KB detail
    selectKB, loadDocuments, resetKBDetail,
    setDocumentsPage, setDocumentsQuery,
    enqueueUploads, cancelUpload, clearFinishedUploads,
    uploadDocument, deleteDocument, reindexDocument,
    batchDeleteDocuments, batchReindexDocuments,
    startStatusPolling, stopStatusPolling,
    // Doc detail
    loadDocumentDetail, clearDocumentDetail,
    // KB search
    searchInKB, clearKBSearch,
  }
})
