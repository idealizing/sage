import { request, API_BASE_URL } from '@/shared/request'
import { ApiError } from '@/shared/request'
import { getToken } from '@/shared/request/shared'

export interface SessionItem {
  id: string
  title: string
  message_count?: number
  latest_time?: string
}

export interface ChatMessageItem {
  id: string
  role: 'user' | 'assistant' | 'system' | 'tool'
  content: string
  time?: string | null
}

export function fetchSessions() {
  return request<{ sessions: SessionItem[] }>({
    url: '/sessions',
    method: 'GET'
  })
}

export function fetchSessionMessages(threadId: string) {
  return request<{ messages: ChatMessageItem[] }>({
    url: `/sessions/${threadId}/messages`,
    method: 'GET'
  })
}

export function fetchDeleteSession(threadId: string) {
  return request<{ detail: string }>({
    url: `/sessions/${threadId}`,
    method: 'DELETE'
  })
}

export async function fetchSendMessageStream(payload: {
  message: string
  session_id: string
  signal?: AbortSignal
}): Promise<ReadableStream<Uint8Array>> {
  const token = getToken()
  const res = await fetch(`${API_BASE_URL}/chat/completions/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify({ message: payload.message, session_id: payload.session_id }),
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

export async function fetchRagStream(payload: {
  message: string
  session_id: string
  knowledge_base_ids: string[]
  signal?: AbortSignal
}): Promise<ReadableStream<Uint8Array>> {
  const token = getToken()
  const res = await fetch(`${API_BASE_URL}/chat-rag/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify({
      message: payload.message,
      session_id: payload.session_id,
      knowledge_base_ids: payload.knowledge_base_ids,
      top_k: 5,
      use_citations: true
    }),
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
