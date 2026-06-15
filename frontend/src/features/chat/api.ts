import { request, API_BASE_URL } from '@/shared/request'
import { ApiError } from '@/shared/request'
import { getToken } from '@/shared/request/shared'

export interface SessionItem {
  session_id: string
  title: string
  message_count?: number
  latest_time?: string
}

export interface Citation {
  chunk_id: string
  document_id: string
  knowledge_base_id: string
  source: string        // 文件名 (was: filename)
  content: string       // 摘录片段
  page_start?: number
  page_end?: number
  score?: number
}

export interface ChatMessageItem {
  id: string
  role: 'user' | 'assistant' | 'system' | 'tool'
  content: string
  citations?: string[]   // backend stores chunk_id uuid[]; frontend keeps raw
  time?: string | null
}

export function fetchSessions(workspaceId: string) {
  return request<{ sessions: SessionItem[] }>({
    url: `/sessions`,
    method: 'GET',
    params: { workspace_id: workspaceId }
  })
}

export function fetchSessionMessages(sessionId: string, workspaceId: string) {
  return request<{ session_id: string; messages: ChatMessageItem[] }>({
    url: `/sessions/${sessionId}/messages`,
    method: 'GET',
    params: { workspace_id: workspaceId }
  })
}

export function fetchDeleteSession(sessionId: string, workspaceId: string) {
  return request<{ deleted: number }>({
    url: `/sessions/${sessionId}`,
    method: 'DELETE',
    params: { workspace_id: workspaceId }
  })
}

export interface ChatStreamRequest {
  message: string
  session_id: string           // client-generated UUID
  workspace_id: string        // required
  knowledge_base_ids?: string[] // optional scope
  signal?: AbortSignal
}

export interface ChatStreamEvent {
  type: 'token' | 'tool_start' | 'tool_end' | 'citations' | 'error'
  content?: string
  tool?: string
  input?: Record<string, unknown>
  output?: string
  citations?: Citation[]
  message?: string
}

export async function fetchSendMessageStream(
  payload: ChatStreamRequest
): Promise<ReadableStream<Uint8Array>> {
  const token = getToken()
  const body: Record<string, unknown> = {
    message: payload.message,
    session_id: payload.session_id,
    workspace_id: payload.workspace_id,
  }
  if (payload.knowledge_base_ids?.length) {
    body.knowledge_base_ids = payload.knowledge_base_ids
  }

  const res = await fetch(`${API_BASE_URL}/chat/completions/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify(body),
    signal: payload.signal,
    credentials: 'include'
  })

  if (!res.ok || !res.body) {
    const text = await res.text().catch(() => '')
    let detail = text
    try {
      const json = JSON.parse(text)
      detail = json.detail || json.message || text
    } catch { /* ignore parse errors */ }
    throw new ApiError(detail || res.statusText, res.status)
  }

  return res.body
}