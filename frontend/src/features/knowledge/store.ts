import { onSessionChange } from '@/shared/request/shared'
import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  fetchDeleteDocument,
  fetchDocument,
  fetchDocumentDownloadUrl,
  fetchDocuments,
  fetchReindexDocument,
  fetchUploadDocument,
  type DocumentItem,
} from './api'

export interface UploadTask {
  id: string
  file: File
  status: 'queued' | 'uploading' | 'complete' | 'failed'
  error?: string
}

export const useKnowledgeStore = defineStore('knowledge', () => {
  const documents = ref<DocumentItem[]>([])
  const total = ref(0)
  const page = ref(1)
  const pageSize = ref(20)
  const search = ref('')
  const isLoading = ref(false)
  const currentDocument = ref<DocumentItem | null>(null)
  const uploadQueue = ref<UploadTask[]>([])
  let pollHandle: ReturnType<typeof setTimeout> | null = null

  let pollingEnabled = false
  let requestVersion = 0
  let requestController: AbortController | null = null

  const hasProcessingDocuments = computed(() =>
    documents.value.some((document) =>
      ['uploading', 'queued', 'parsing', 'chunking', 'embedding', 'deleting'].includes(document.status)
    )
  )

  async function loadDocuments(background = false) {
    const version = ++requestVersion
    requestController?.abort()
    const controller = new AbortController()
    requestController = controller
    if (pollHandle) clearTimeout(pollHandle)
    pollHandle = null
    isLoading.value = !background
    try {
      const response = await fetchDocuments({
        page: page.value, pageSize: pageSize.value, search: search.value.trim(),
        signal: controller.signal,
      })
      if (version !== requestVersion) return
      documents.value = response.items
      total.value = response.total
      schedulePolling()
    } catch (error: unknown) {
      if (controller.signal.aborted) return
      throw error
    } finally {
      if (version === requestVersion) {
        isLoading.value = false
        requestController = null
      }
    }
  }

  async function refresh() {
    await loadDocuments()
  }

  async function uploadFiles(files: File[]) {
    const tasks = files.map<UploadTask>((file) => ({
      id: crypto.randomUUID(),
      file,
      status: 'queued',
    }))
    uploadQueue.value.push(...tasks)
    const taskIds = new Set(tasks.map((task) => task.id))
    const reactiveTasks = uploadQueue.value.filter((task) => taskIds.has(task.id))
    let cursor = 0
    async function worker() {
      while (cursor < reactiveTasks.length) {
        const task = reactiveTasks[cursor]
        cursor += 1
        if (!task) continue
        task.status = 'uploading'
        try {
          await fetchUploadDocument(task.file)
          task.status = 'complete'
        } catch (error: unknown) {
          task.status = 'failed'
          task.error = error instanceof Error ? error.message : '上传失败'
        }
      }
    }
    await Promise.all(Array.from({ length: Math.min(3, reactiveTasks.length) }, () => worker()))
    await refresh()
  }

  async function loadDocument(documentId: string) {
    currentDocument.value = await fetchDocument(documentId)
  }

  async function deleteDocument(documentId: string) {
    await fetchDeleteDocument(documentId)
    await refresh()
  }

  async function reindexDocument(documentId: string) {
    await fetchReindexDocument(documentId)
    await refresh()
  }

  async function downloadDocument(documentId: string) {
    const response = await fetchDocumentDownloadUrl(documentId)
    window.location.assign(response.url)
  }

  function clearFinishedUploads() {
    uploadQueue.value = uploadQueue.value.filter((task) =>
      task.status === 'queued' || task.status === 'uploading'
    )
  }

  function schedulePolling() {
    if (!pollingEnabled || !hasProcessingDocuments.value || pollHandle) return
    pollHandle = setTimeout(() => {
      pollHandle = null
      void loadDocuments(true).catch((error: unknown) => {
        console.warn('Knowledge polling paused after a refresh failure.', error)
        // Retry more slowly without replacing the existing document list.
        if (pollingEnabled) pollHandle = setTimeout(() => {
          pollHandle = null
          schedulePolling()
        }, 12000)
      })
    }, 3000)
  }

  function resumePolling() {
    pollingEnabled = true
    schedulePolling()
  }

  function stopPolling() {
    pollingEnabled = false
    if (pollHandle) clearTimeout(pollHandle)
    pollHandle = null
    requestController?.abort()
    requestVersion += 1
    requestController = null
    isLoading.value = false
  }

  onSessionChange(() => {
    stopPolling()
    documents.value = []
    currentDocument.value = null
    uploadQueue.value = []
    total.value = 0
    page.value = 1
    search.value = ''
  })

  return {
    documents,
    total,
    page,
    pageSize,
    search,
    isLoading,
    currentDocument,
    uploadQueue,
    hasProcessingDocuments,
    loadDocuments,
    refresh,
    uploadFiles,
    loadDocument,
    deleteDocument,
    reindexDocument,
    downloadDocument,
    clearFinishedUploads,
    stopPolling,
    resumePolling,
  }
})
