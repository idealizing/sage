import { request } from '@/shared/request'

export interface KnowledgeBaseItem {
  id: string
  workspace_id: string
  name: string
  description?: string
  status: string
  role: string
  created_at: string
  document_count?: number
}

export interface DocumentItem {
  id: string
  knowledge_base_id: string
  filename: string
  file_type: string
  mime_type?: string
  file_size?: number
  status: string
  created_at: string
  job_progress?: number
}

export function fetchKnowledgeBases(workspaceId: string) {
  return request<KnowledgeBaseItem[]>({
    url: `/knowledge-bases/workspaces/${workspaceId}/knowledge-bases`,
    method: 'GET'
  })
}

export function fetchCreateKB(workspaceId: string, data: { name: string; description?: string }) {
  return request<KnowledgeBaseItem>({
    url: `/knowledge-bases/workspaces/${workspaceId}/knowledge-bases`,
    method: 'POST',
    data
  })
}

export function fetchDocuments(kbId: string) {
  return request<DocumentItem[]>({
    url: `/documents/knowledge-bases/${kbId}/documents`,
    method: 'GET'
  })
}

export function fetchUploadDocument(kbId: string, file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return request<{ document?: DocumentItem; [k: string]: any }>({
    url: `/documents/knowledge-bases/${kbId}/documents`,
    method: 'POST',
    data: formData,
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

export function fetchDeleteDocument(docId: string) {
  return request<any>({
    url: `/documents/${docId}`,
    method: 'DELETE'
  })
}

export function fetchReindexDocument(docId: string) {
  return request<any>({
    url: `/documents/${docId}/reindex`,
    method: 'POST'
  })
}

export interface DocumentDetail {
  id: string
  knowledge_base_id: string
  filename: string
  file_type: string
  status: string
  current_revision_id?: string
  created_at: string
  job_status?: string | null
  job_progress?: number | null
  error_message?: string | null
}

export function fetchDocumentDetail(docId: string) {
  return request<DocumentDetail>({
    url: `/documents/${docId}`,
    method: 'GET'
  })
}

export interface SearchHit {
  chunk_id: string
  document_id: string
  knowledge_base_id: string
  content: string
  context_content: string
  page_start: number
  page_end: number
  section_path: string[]
  score: number
  search_type: string
}

export function fetchKBSearch(params: {
  query: string
  knowledge_base_ids: string[]
  top_k?: number
  document_id?: string
}) {
  return request<{ chunks: SearchHit[]; total: number; query_time_ms: number; search_types: string[] }>({
    url: `/search/`,
    method: 'POST',
    data: {
      query: params.query || ' ',
      knowledge_base_ids: params.knowledge_base_ids,
      top_k: params.top_k ?? 10,
      filters: params.document_id ? { document_id: params.document_id } : undefined
    }
  })
}

export function fetchKBSearchHealth() {
  return request<{ status: string; service: string }>({
    url: `/search/health`,
    method: 'GET'
  })
}
