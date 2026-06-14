import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import {
  fetchKnowledgeBases,
  fetchCreateKB,
  fetchDocuments,
  fetchUploadDocument,
  fetchDeleteDocument,
  fetchReindexDocument,
  fetchDocumentDetail,
  fetchKBSearch
} from '@/features/knowledge/api'
import type {
  KnowledgeBaseItem,
  DocumentItem,
  DocumentDetail,
  SearchHit
} from '@/features/knowledge/api'

export type Document = DocumentItem
export type KnowledgeBase = KnowledgeBaseItem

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
  const isLoading = ref(false)
  let statusPolling: ReturnType<typeof setInterval> | null = null

  // 主页列表搜索/排序(A5)
  const kbSearchQuery = ref('')
  const kbSortBy = ref<'updated' | 'name' | 'docs'>('updated')
  const filteredKnowledgeBases = computed(() => {
    const q = kbSearchQuery.value.trim().toLowerCase()
    let list = knowledgeBases.value
    if (q) list = list.filter(kb => kb.name.toLowerCase().includes(q))
    list = [...list].sort((a, b) => {
      if (kbSortBy.value === 'name') return a.name.localeCompare(b.name)
      if (kbSortBy.value === 'docs') {
        return (b.document_count || 0) - (a.document_count || 0)
      }
      // updated: KB 没有 updated 字段时 fallback 到 created_at
      const at = (a as any).updated_at || a.created_at || ''
      const bt = (b as any).updated_at || b.created_at || ''
      return bt.localeCompare(at)
    })
    return list
  })

  // 详情页状态(A1)
  const uploadQueue = ref<UploadTask[]>([])
  const isUploading = computed(() =>
    uploadQueue.value.some(t => t.status === 'uploading' || t.status === 'queued')
  )

  // 文档详情页状态(A2)
  const currentDocumentDetail = ref<DocumentDetail | null>(null)
  const currentDocumentChunks = ref<SearchHit[]>([])
  const chunksLoading = ref(false)

  // KB 内纯检索(B1/KBSearchPanel)
  const kbSearchResults = ref<SearchHit[]>([])
  const kbSearching = ref(false)
  const lastKbSearchQuery = ref('')

  // 文档状态筛选(B1)
  const statusFilter = ref<'all' | 'pending' | 'ready' | 'failed'>('all')
  const filteredDocuments = computed(() => {
    if (statusFilter.value === 'all') return documents.value
    if (statusFilter.value === 'pending') {
      return documents.value.filter(d =>
        d.status === 'uploading' || d.status === 'queued' || d.status === 'processing'
      )
    }
    if (statusFilter.value === 'ready') return documents.value.filter(d => d.status === 'ready')
    return documents.value.filter(d => d.status === 'failed')
  })
  const statusCounts = computed(() => ({
    all: documents.value.length,
    pending: documents.value.filter(d =>
      d.status === 'uploading' || d.status === 'queued' || d.status === 'processing'
    ).length,
    ready: documents.value.filter(d => d.status === 'ready').length,
    failed: documents.value.filter(d => d.status === 'failed').length
  }))

  // ==================== KB 主页操作 ====================
  async function fetchKBs(workspaceId: string) {
    isLoading.value = true
    try {
      const list = await fetchKnowledgeBases(workspaceId)
      knowledgeBases.value = (list || []).map(kb => ({ ...kb, document_count: 0 } as any))
    } finally {
      isLoading.value = false
    }
  }

  async function createKnowledgeBase(workspaceId: string, name: string, description = '') {
    const kb = await fetchCreateKB(workspaceId, { name, description })
    if (kb) {
      knowledgeBases.value.push({ ...kb, document_count: 0 } as any)
    }
    return kb
  }

  // ==================== KB 详情页操作 ====================
  async function selectKB(kb: KnowledgeBase) {
    currentKB.value = kb
    statusFilter.value = 'all'
    await loadDocuments(kb.id)
  }

  async function loadDocuments(kbId: string) {
    try {
      documents.value = await fetchDocuments(kbId)
      startStatusPolling()
    } catch {
      documents.value = []
    }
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
      } catch (e: any) {
        next.status = 'failed'
        next.error = e?.message || '上传失败'
      }
    }
    // 清理已完成的任务(2 秒后)
    setTimeout(() => {
      uploadQueue.value = uploadQueue.value.filter(t => t.status === 'uploading' || t.status === 'queued')
    }, 2000)
  }

  async function uploadSingle(kbId: string, task: UploadTask) {
    const res: any = await fetchUploadDocument(kbId, task.file)
    const doc = res?.document || res
    if (doc?.id) {
      task.documentId = doc.id
      documents.value.push(doc as DocumentItem)
      startStatusPolling()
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

  // 单文件上传(兼容旧调用)
  async function uploadDocument(kbId: string, file: File) {
    enqueueUploads(kbId, [file])
    return null
  }

  async function deleteDocument(docId: string) {
    await fetchDeleteDocument(docId)
    documents.value = documents.value.filter(d => d.id !== docId)
  }

  async function reindexDocument(docId: string) {
    return await fetchReindexDocument(docId)
  }

  function startStatusPolling() {
    stopStatusPolling()
    statusPolling = setInterval(async () => {
      if (!currentKB.value || documents.value.length === 0) return
      const pending = documents.value.filter(d =>
        d.status === 'uploading' || d.status === 'queued' || d.status === 'processing'
      )
      if (pending.length === 0) { stopStatusPolling(); return }
      try {
        const fresh = await fetchDocuments(currentKB.value.id)
        for (const doc of pending) {
          const found = fresh.find(d => d.id === doc.id)
          if (found) Object.assign(doc, found)
        }
      } catch {}
    }, 3000)
  }

  function stopStatusPolling() {
    if (statusPolling) { clearInterval(statusPolling); statusPolling = null }
  }

  // ==================== 文档详情页操作 ====================
  async function loadDocumentDetail(docId: string) {
    currentDocumentDetail.value = null
    currentDocumentChunks.value = []
    chunksLoading.value = true
    try {
      const detail = await fetchDocumentDetail(docId)
      currentDocumentDetail.value = detail
      const kbId = detail.knowledge_base_id
      const res = await fetchKBSearch({
        query: ' ',
        knowledge_base_ids: [kbId],
        top_k: 100,
        document_id: docId
      })
      currentDocumentChunks.value = res.chunks || []
    } catch (e) {
      // 留空,UI 显示错误
    } finally {
      chunksLoading.value = false
    }
  }

  function clearDocumentDetail() {
    currentDocumentDetail.value = null
    currentDocumentChunks.value = []
  }

  // ==================== KB 内检索 ====================
  async function searchInKB(kbId: string, query: string, topK = 10) {
    if (!query.trim()) {
      kbSearchResults.value = []
      lastKbSearchQuery.value = ''
      return
    }
    kbSearching.value = true
    lastKbSearchQuery.value = query
    try {
      const res = await fetchKBSearch({ query, knowledge_base_ids: [kbId], top_k: topK })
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

  // ==================== 重置 ====================
  function resetKBDetail() {
    currentKB.value = null
    documents.value = []
    uploadQueue.value = []
    statusFilter.value = 'all'
    stopStatusPolling()
  }

  return {
    // state
    knowledgeBases, currentKB, documents, isLoading,
    kbSearchQuery, kbSortBy, filteredKnowledgeBases,
    uploadQueue, isUploading,
    currentDocumentDetail, currentDocumentChunks, chunksLoading,
    kbSearchResults, kbSearching, lastKbSearchQuery,
    statusFilter, filteredDocuments, statusCounts,
    // KB list
    fetchKBs,
    createKnowledgeBase,
    // KB detail
    selectKB, loadDocuments, resetKBDetail,
    enqueueUploads, cancelUpload, clearFinishedUploads,
    uploadDocument, deleteDocument, reindexDocument,
    startStatusPolling, stopStatusPolling,
    // Doc detail
    loadDocumentDetail, clearDocumentDetail,
    // KB search
    searchInKB, clearKBSearch,
  }
})