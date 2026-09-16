import { API_BASE_URL, ApiError, fetchWithAuth, request } from '@/shared/request'

export interface SessionItem {
  session_id: string
  title: string
  message_count: number
  last_time: string | null
}

export interface Citation {
  chunk_id: string
  document_id: string
  source: string
  content: string
  page_start?: number | null
  page_end?: number | null
  score?: number
}

export interface ChatMessageItem {
  id: string
  role: 'user' | 'assistant' | 'system' | 'tool'
  content: string
  citations?: Citation[]
  tool_calls?: unknown
  created_at?: string | null
}

export function fetchSessions() {
  return request<{ sessions: SessionItem[] }>({ url: '/sessions', method: 'GET' })
}

export function fetchSessionMessages(sessionId: string) {
  return request<{ session_id: string; messages: ChatMessageItem[] }>({
    url: `/sessions/${sessionId}/messages`,
    method: 'GET',
  })
}

export function fetchDeleteSession(sessionId: string) {
  return request<{ deleted: number }>({
    url: `/sessions/${sessionId}`,
    method: 'DELETE',
  })
}

export interface ChatStreamRequest {
  message: string
  sessionId: string
  images?: string[]
  signal?: AbortSignal
}

export interface ChatStreamEvent {
  type: 'token' | 'tool_start' | 'tool_end' | 'citations' | 'error'
  content?: string
  tool?: string
  input?: Record<string, unknown>
  citations?: Citation[]
  message?: string
}

export async function fetchSendMessageStream(payload: ChatStreamRequest) {
  const response = await fetchWithAuth(`${API_BASE_URL}/chat/completions/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      message: payload.message,
      session_id: payload.sessionId,
      ...(payload.images?.length ? { images: payload.images } : {}),
    }),
    signal: payload.signal,
    credentials: 'include',
  })
  if (!response.ok || !response.body) {
    const text = await response.text()
    let message = text || response.statusText
    try {
      const parsed: unknown = JSON.parse(text)
      if (typeof parsed === 'object' && parsed !== null && 'detail' in parsed) {
        message = String(parsed.detail)
      }
    } catch (error: unknown) {
      if (!(error instanceof SyntaxError)) throw error
    }
    throw new ApiError(message, response.status)
  }
  return response.body
}
