import { onSessionChange } from '@/shared/request/shared'
import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { consumeEventStream } from '@/shared/request/stream'
import {
  fetchDeleteSession,
  fetchSendMessageStream,
  fetchSessionMessages,
  fetchSessions,
  type ChatMessageItem,
  type ChatStreamEvent,
  type Citation,
} from './api'

export type { Citation }

export interface ToolCall {
  tool: string
  input?: Record<string, unknown>
  status: 'running' | 'complete'
}

export interface Message {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  toolCalls?: ToolCall[]
  citations?: Citation[]
  images?: string[]
  createdAt: string
}

export interface Session {
  id: string
  title: string
  messageCount: number
  updatedAt: string
  messages: Message[]
}

function normalizeMessages(items: ChatMessageItem[]): Message[] {
  return items
    .filter((item): item is ChatMessageItem & { role: 'user' | 'assistant' } =>
      item.role === 'user' || item.role === 'assistant'
    )
    .map((item) => {
      let images: string[] | undefined
      if (item.role === 'user' && typeof item.tool_calls === 'object' && item.tool_calls !== null) {
        const rawImages = (item.tool_calls as Record<string, unknown>).images
        if (Array.isArray(rawImages)) {
          images = rawImages.filter((image): image is string => typeof image === 'string')
        }
      }
      return {
        id: item.id,
        role: item.role,
        content: item.content,
        citations: item.citations,
        images,
        createdAt: item.created_at ?? new Date().toISOString(),
      }
    })
}

function isStreamEvent(value: unknown): value is ChatStreamEvent {
  return typeof value === 'object' && value !== null && 'type' in value &&
    typeof value.type === 'string'
}

export const useChatStore = defineStore('chat', () => {
  const sessions = ref<Session[]>([])
  const currentSessionId = ref<string | null>(null)
  const isLoading = ref(false)
  const isStreaming = ref(false)
  const abortController = ref<AbortController | null>(null)
  const loadingSessions = ref(new Set<string>())
  const isLoadingMessages = computed(() => loadingSessions.value.has(currentSessionId.value ?? ''))
  let sessionsVersion = 0
  const messageLoads = new Map<string, Promise<void>>()

  const currentSession = computed(() =>
    sessions.value.find((session) => session.id === currentSessionId.value) ?? null
  )
  const messages = computed(() => currentSession.value?.messages ?? [])

  async function loadSessions() {
    const version = ++sessionsVersion
    isLoading.value = true
    try {
      const response = await fetchSessions()
      if (version !== sessionsVersion) return
      const existing = new Map(sessions.value.map((session) => [session.id, session]))
      const remoteIds = new Set(response.sessions.map(item => item.session_id))
      const local = sessions.value.filter(session => !remoteIds.has(session.id))
      const remote = response.sessions.map((item) => {
        const cached = existing.get(item.session_id)
        if (cached) {
          if (!cached.messages.length) {
            cached.title = item.title || '新对话'
            cached.messageCount = item.message_count
            cached.updatedAt = item.last_time ?? cached.updatedAt
          }
          return cached
        }
        return {
          id: item.session_id, title: item.title || '新对话', messageCount: item.message_count,
          updatedAt: item.last_time ?? new Date().toISOString(), messages: [],
        }
      })
      sessions.value = [...local, ...remote]

    } finally {
      if (version === sessionsVersion) isLoading.value = false
    }
  }

  function newSession() {
    stop()
    if (currentSession.value && !currentSession.value.messages.length && !isLoadingMessages.value) return currentSession.value.id
    const id = crypto.randomUUID()
    sessions.value.unshift({
      id,
      title: '新对话',
      messageCount: 0,
      updatedAt: new Date().toISOString(),
      messages: [],
    })
    currentSessionId.value = id
    return id
  }

  function ensureSession() {
    return currentSessionId.value ?? newSession()
  }

  async function selectSession(sessionId: string) {
    if (sessionId !== currentSessionId.value) stop()
    let session = sessions.value.find((item) => item.id === sessionId)
    if (!session) {
      session = {
        id: sessionId,
        title: '新对话',
        messageCount: 0,
        updatedAt: new Date().toISOString(),
        messages: [],
      }
      sessions.value.unshift(session)
    }
    currentSessionId.value = sessionId
    if (session.messages.length === 0) await loadSessionMessages(sessionId)
  }

  async function loadSessionMessages(sessionId: string) {
    const pending = messageLoads.get(sessionId)
    if (pending) return pending
    loadingSessions.value.add(sessionId)
    const request = (async () => {
      const response = await fetchSessionMessages(sessionId)
      const target = sessions.value.find(item => item.id === sessionId)
      if (target && target.messages.length === 0) {
        target.messages = normalizeMessages(response.messages)
        target.messageCount = target.messages.length
      }
    })().finally(() => {
      messageLoads.delete(sessionId)
      loadingSessions.value.delete(sessionId)
    })
    messageLoads.set(sessionId, request)
    return request
  }

  async function deleteSession(sessionId: string) {
    const session = sessions.value.find((item) => item.id === sessionId)
    if (sessionId === currentSessionId.value && isStreaming.value) {
      throw new Error('请先停止生成，再删除会话')
    }
    if (session?.messageCount) await fetchDeleteSession(sessionId)
    sessions.value = sessions.value.filter((session) => session.id !== sessionId)
    if (currentSessionId.value === sessionId) currentSessionId.value = null
  }

  async function sendMessage(content: string, options: { images?: string[] } = {}) {
    if (isStreaming.value) throw new Error('请等待当前回复完成')
    const sessionId = ensureSession()
    if (messageLoads.has(sessionId)) throw new Error('会话正在加载')
    const session = sessions.value.find((item) => item.id === sessionId)
    if (!session) throw new Error('会话初始化失败')
    const now = new Date().toISOString()
    session.messages.push({
      id: crypto.randomUUID(),
      role: 'user',
      content,
      images: options.images,
      createdAt: now,
    })
    if (session.title === '新对话') session.title = content.slice(0, 30) || '新对话'

    const assistantMessage: Message = {
      id: crypto.randomUUID(),
      role: 'assistant',
      content: '',
      toolCalls: [],
      createdAt: now,
    }
    session.messages.push(assistantMessage)
    const assistant = session.messages[session.messages.length - 1]
    if (!assistant) throw new Error('助手消息初始化失败')
    isStreaming.value = true
    const controller = new AbortController()
    abortController.value = controller
    try {
      const stream = await fetchSendMessageStream({
        message: content,
        sessionId,
        images: options.images,
        signal: controller.signal,
      })
      await consumeEventStream(stream, (data) => {
        const parsed: unknown = JSON.parse(data)
        if (!isStreamEvent(parsed)) return
        if (parsed.type === 'token' && parsed.content) assistant.content += parsed.content
        if (parsed.type === 'tool_start' && parsed.tool) {
          assistant.toolCalls?.push({
            tool: parsed.tool,
            input: parsed.input,
            status: 'running',
          })
        }
        if (parsed.type === 'tool_end' && parsed.tool) {
          const call = [...(assistant.toolCalls ?? [])]
            .reverse()
            .find((item) => item.tool === parsed.tool && item.status === 'running')
          if (call) call.status = 'complete'
        }
        if (parsed.type === 'citations') assistant.citations = parsed.citations ?? []
        if (parsed.type === 'error') throw new Error(parsed.message || '生成失败')
      })
      session.messageCount = session.messages.length
      session.updatedAt = new Date().toISOString()
      return assistant
    } catch (error: unknown) {
      if (error instanceof Error && error.name === 'AbortError') {
        assistant.content ||= '已停止生成。'
        return assistant
      }
      assistant.content ||= error instanceof Error ? `生成失败：${error.message}` : '生成失败'
      throw error
    } finally {
      session.messageCount = session.messages.length
      session.updatedAt = new Date().toISOString()
      for (const call of assistant.toolCalls ?? []) call.status = 'complete'
      if (abortController.value === controller) {
        isStreaming.value = false
        abortController.value = null
      }
    }
  }

  function stop() {
    abortController.value?.abort()
  }

  function reset() {
    stop()
    sessionsVersion += 1
    isLoading.value = false
    messageLoads.clear()
    loadingSessions.value.clear()
    sessions.value = []
    currentSessionId.value = null
  }

  onSessionChange(reset)

  return {
    sessions,
    currentSessionId,
    currentSession,
    messages,
    isLoading,
    isStreaming,
    isLoadingMessages,
    loadSessions,
    fetchSessions: loadSessions,
    newSession,
    ensureSession,
    selectSession,
    deleteSession,
    sendMessage,
    stop,
    abort: stop,
    reset,
  }
})
