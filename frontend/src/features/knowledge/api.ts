import { request } from '@/shared/request'

export interface KnowledgeBaseItem {
  id: string
  workspace_id: string
  name: string
  description?: string
  status: string
  role: string
  created_at: string
  updated_at?: string
  document_count?: number
  ready_document_count?: number
  processing_document_count?: number
  failed_document_count?: number
  chunk_count?: number
  total_size_bytes?: number
  agent_count?: number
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
  current_revision_id?: string | null
  job_status?: string | null
  job_progress?: number | null
  error_message?: string | null
}

export interface DocumentListResponse {
  items: DocumentItem[]
  total: number
  page: number
  page_size: number
}

export interface DocumentChunkItem {
  id: string
  chunk_index: number
  content: string
  page_start: number | null
  page_end: number | null
  token_count: number | null
}

export interface DocumentChunksResponse {
  document_id: string
  chunks: DocumentChunkItem[]
  total: number
  page: number
  page_size: number
}

export interface DocumentStatusSummaryItem {
  id: string
  status: string
  current_revision_id?: string | null
  job_status?: string | null
  job_progress?: number | null
  error_message?: string | null
}

export function fetchKnowledgeBases(workspaceId: string, includeArchived = false) {
  return request<KnowledgeBaseItem[]>({
    url: `/knowledge-bases/workspaces/${workspaceId}/knowledge-bases`,
    method: 'GET',
    params: includeArchived ? { include_archived: 'true' } : undefined
  })
}

export function fetchCreateKB(workspaceId: string, data: { name: string; description?: string }) {
  return request<KnowledgeBaseItem>({
    url: `/knowledge-bases/workspaces/${workspaceId}/knowledge-bases`,
    method: 'POST',
    data
  })
}

export function fetchUpdateKB(kbId: string, data: { name?: string; description?: string; status?: string }) {
  return request<KnowledgeBaseItem>({
    url: `/knowledge-bases/${kbId}`,
    method: 'PATCH',
    data
  })
}

export function fetchKBById(kbId: string) {
  // Returns a single KB with aggregation fields populated (P0.8 contract).
  // Used by the detail page when the user hard-refreshes — the list cache
  // isn't guaranteed to contain this KB yet (cross-workspace deep links).
  return request<KnowledgeBaseItem>({
    url: `/knowledge-bases/${kbId}`,
    method: 'GET'
  })
}

export function fetchDeleteKB(kbId: string) {
  return request<{ message: string }>({
    url: `/knowledge-bases/${kbId}`,
    method: 'DELETE'
  })
}

export function fetchDocuments(
  kbId: string,
  opts: { page?: number; pageSize?: number; q?: string; status?: string } = {}
) {
  const params: Record<string, string | number> = {}
  if (opts.page) params.page = opts.page
  if (opts.pageSize) params.page_size = opts.pageSize
  if (opts.q) params.q = opts.q
  if (opts.status) params.status = opts.status
  return request<DocumentListResponse>({
    url: `/documents/knowledge-bases/${kbId}/documents`,
    method: 'GET',
    params
  })
}

export function fetchDocumentStatusSummary(kbId: string, ids?: string[]) {
  return request<DocumentStatusSummaryItem[]>({
    url: `/documents/knowledge-bases/${kbId}/documents/status-summary`,
    method: 'GET',
    params: ids && ids.length ? { ids: ids.join(',') } : undefined
  })
}

export function fetchUploadDocument(kbId: string, file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return request<{ document_id: string; job_id: string; status: string }>({
    url: `/documents/knowledge-bases/${kbId}/documents`,
    method: 'POST',
    data: formData,
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

export function fetchDeleteDocument(docId: string) {
  return request<{ message: string }>({
    url: `/documents/${docId}`,
    method: 'DELETE'
  })
}

export function fetchReindexDocument(docId: string) {
  return request<{ message: string }>({
    url: `/documents/${docId}/reindex`,
    method: 'POST'
  })
}

export function fetchBatchDeleteDocuments(documentIds: string[]) {
  return request<{ deleted: string[]; skipped: { id: string; reason: string }[]; deleted_count: number; skipped_count: number }>({
    url: `/documents/batch-delete`,
    method: 'POST',
    data: { document_ids: documentIds }
  })
}

export function fetchBatchReindexDocuments(documentIds: string[]) {
  return request<{ reindexed: { id: string; job_id: string }[]; skipped: { id: string; reason: string }[]; reindexed_count: number; skipped_count: number }>({
    url: `/documents/batch-reindex`,
    method: 'POST',
    data: { document_ids: documentIds }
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

export function fetchDocumentChunks(docId: string, page = 1, pageSize = 50) {
  return request<DocumentChunksResponse>({
    url: `/statistics/documents/${docId}/chunks`,
    method: 'GET',
    params: { page, page_size: pageSize }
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

export interface KBMember {
  user_id: string
  username: string
  display_name: string
  role: string
  created_at: string
}

export function fetchKBMembers(kbId: string) {
  return request<KBMember[]>({
    url: `/knowledge-bases/${kbId}/members`,
    method: 'GET'
  })
}

export function fetchInviteKBMember(kbId: string, username: string, role: string) {
  return request<{ message: string }>({
    url: `/knowledge-bases/${kbId}/members`,
    method: 'POST',
    data: { username, role }
  })
}

export function fetchUpdateKBMember(kbId: string, userId: string, role: string) {
  return request<KBMember>({
    url: `/knowledge-bases/${kbId}/members/${userId}`,
    method: 'PATCH',
    data: { role }
  })
}

export function fetchRemoveKBMember(kbId: string, userId: string) {
  return request<{ message: string }>({
    url: `/knowledge-bases/${kbId}/members/${userId}`,
    method: 'DELETE'
  })
}
