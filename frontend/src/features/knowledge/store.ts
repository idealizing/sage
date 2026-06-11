import { defineStore } from 'pinia'
import { ref } from 'vue'
import {
  fetchKnowledgeBases,
  fetchCreateKB,
  fetchDocuments,
  fetchUploadDocument,
  fetchDeleteDocument,
  fetchReindexDocument
} from '@/features/knowledge/api'
import type { KnowledgeBaseItem, DocumentItem } from '@/features/knowledge/api'

export type Document = DocumentItem
export type KnowledgeBase = KnowledgeBaseItem

export const useKnowledgeStore = defineStore('knowledge', () => {
  const knowledgeBases = ref<KnowledgeBase[]>([])
  const currentKB = ref<KnowledgeBase | null>(null)
  const documents = ref<Document[]>([])
  const isLoading = ref(false)
  let statusPolling: ReturnType<typeof setInterval> | null = null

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

  async function selectKB(kb: KnowledgeBase) {
    currentKB.value = kb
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

  async function uploadDocument(kbId: string, file: File) {
    const res = await fetchUploadDocument(kbId, file) as any
    const doc: KnowledgeBaseItem | DocumentItem = res?.document || res
    if (doc) {
      documents.value.push(doc as DocumentItem)
      startStatusPolling()
    }
    return doc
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
      // 一次拉取全量，然后逐个更新状态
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

  return {
    knowledgeBases, currentKB, documents, isLoading,
    fetchKnowledgeBases: fetchKBs,
    createKnowledgeBase,
    selectKB, loadDocuments,
    uploadDocument, deleteDocument, reindexDocument,
    startStatusPolling, stopStatusPolling
  }
})
