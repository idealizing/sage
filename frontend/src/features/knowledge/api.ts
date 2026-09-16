import { request } from '@/shared/request'

export interface DocumentItem {
  id: string
  filename: string
  file_type: string
  mime_type: string | null
  file_size: number
  status: string
  current_revision_id: string | null
  created_at: string
  updated_at: string
  page_count: number | null
  chunk_count: number
  job_status: string | null
  job_progress: number | null
  error_message: string | null
}

export interface DocumentListResponse {
  items: DocumentItem[]
  total: number
  page: number
  page_size: number
}

export interface UploadResponse {
  document_id: string
  job_id: string
  status: string
}

export function fetchDocuments(options: {
  page?: number
  pageSize?: number
  search?: string
  signal?: AbortSignal
} = {}) {
  return request<DocumentListResponse>({
    url: '/knowledge/documents',
    method: 'GET',
    signal: options.signal,
    params: {
      page: options.page ?? 1,
      page_size: options.pageSize ?? 20,
      ...(options.search ? { search: options.search } : {}),
    },
  })
}

export function fetchUploadDocument(file: File) {
  const form = new FormData()
  form.append('file', file)
  return request<UploadResponse>({
    url: '/knowledge/documents',
    method: 'POST',
    data: form,
  })
}

export function fetchDocument(documentId: string) {
  return request<DocumentItem>({
    url: `/knowledge/documents/${documentId}`,
    method: 'GET',
  })
}

export function fetchDeleteDocument(documentId: string) {
  return request<{ document_id: string; job_id: string; status: string }>({
    url: `/knowledge/documents/${documentId}`,
    method: 'DELETE',
  })
}

export function fetchReindexDocument(documentId: string) {
  return request<{ document_id: string; revision_id: string; job_id: string }>({
    url: `/knowledge/documents/${documentId}/reindex`,
    method: 'POST',
  })
}

export function fetchDocumentDownloadUrl(documentId: string) {
  return request<{ url: string; expires_in: number }>({
    url: `/knowledge/documents/${documentId}/download-url`,
    method: 'GET',
  })
}
