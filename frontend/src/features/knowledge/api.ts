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
