import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import {
  fetchSessions,
  fetchSessionMessages,
  fetchDeleteSession,
  fetchSendMessageStream,
  type Citation as ApiCitation,
} from '@/features/chat/api'

export type Citation = ApiCitation

export interface ToolCall {
  tool: string
  input?: any
  output?: string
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
  message_count?: number
  latest_time?: string
  createdAt: string
  updatedAt: string
  messages: Message[]
}

function genId(): string {
  return crypto.randomUUID
    ? crypto.randomUUID()
    : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
        const r = (Math.random() * 16) | 0
        const v = c === 'x' ? r : (r & 0x3) | 0x8
        return v.toString(16)
      })
}

export const useChatStore = defineStore('chat', () => {
  const sessions = ref<Session[]>([])
  const currentSessionId = ref<string | null>(null)
  const isLoading = ref(false)
  const isStreaming = ref(false)
  const abortController = ref<AbortController | null>(null)

  const currentSession = computed(() =>
    sessions.value.find(s => s.id === currentSessionId.value)
  )
  const messages = computed(() => currentSession.value?.messages || [])

  async function fetchSessionsList(workspaceId: string) {
    isLoading.value = true
    try {
      const res = await fetchSessions(workspaceId)
      const list = res.sessions || []
      sessions.value = list.map(s => ({
        id: s.id,
        title: s.title || `会话 ${s.id.slice(0, 8)}`,
        message_count: s.message_count,
        latest_time: s.latest_time,
        createdAt: s.latest_time || new Date().toISOString(),
        updatedAt: s.latest_time || new Date().toISOString(),
        messages: []
      }))
    } finally {
      isLoading.value = false
    }
  }

  function ensureSession(): string {
    if (currentSessionId.value) return currentSessionId.value
    return newSession()
  }

  function newSession(): string {
    const id = genId()
    const newSession: Session = {
      id,
      title: '新会话',
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      messages: []
    }
    sessions.value.unshift(newSession)
    currentSessionId.value = id
    return id
  }

  async function selectSession(id: string, workspaceId: string) {
    currentSessionId.value = id
    const idx = sessions.value.findIndex(s => s.id === id)
    if (idx === -1) return
    if (sessions.value[idx].messages.length > 0) return
    try {
      const res = await fetchSessionMessages(id, workspaceId)
      const list = res.messages || []
      sessions.value[idx].messages = list
        .filter((m: any) => m.role === 'user' || m.role === 'assistant')
        .map((m: any) => {
          const imgRegex = /\[图片\d+\]:\s*(https?:\/\S+)/g
          const images: string[] = []
          let match: RegExpExecArray | null
          while ((match = imgRegex.exec(m.content || '')) !== null) {
            images.push(match[1])
          }
          return {
            id: m.id || `msg-${Math.random()}`,
            role: m.role,
            content: m.content,
            images: images.length > 0 ? images : undefined,
            createdAt: m.time || new Date().toISOString()
          }
        })
    } catch {}
  }

  async function deleteSession(id: string, workspaceId: string) {
    await fetchDeleteSession(id, workspaceId)
    sessions.value = sessions.value.filter(s => s.id !== id)
    if (currentSessionId.value === id) {
      currentSessionId.value = sessions.value[0]?.id || null
    }
  }

  async function sendMessage(
    content: string,
    opts: { images?: string[]; workspaceId: string; knowledgeBaseIds?: string[] }
  ) {
    const sessionId = ensureSession()
    const session = sessions.value.find(s => s.id === sessionId)!

    const userMessage: Message = {
      id: `user-${Date.now()}`,
      role: 'user',
      content,
      images: opts.images,
      createdAt: new Date().toISOString()
    }
    session.messages.push(userMessage)

    if (session.title === '新会话') {
      session.title = content.length > 25 ? content.slice(0, 25) + '...' : content
    }

    isStreaming.value = true
    abortController.value = new AbortController()

    const assistantMessage: Message = {
      id: `assistant-${Date.now()}`,
      role: 'assistant',
      content: '',
      toolCalls: [],
      createdAt: new Date().toISOString()
    }
    session.messages.push(assistantMessage)
    const msgIdx = session.messages.length - 1

    let textPayload = content
    if (opts.images?.length) {
      textPayload += '\n' + opts.images.map((url, i) => `[图片${i + 1}]: ${url}`).join('\n')
    }

    try {
      const stream = await fetchSendMessageStream({
        message: textPayload,
        session_id: sessionId,
        workspace_id: opts.workspaceId,
        knowledge_base_ids: opts.knowledgeBaseIds,
        signal: abortController.value.signal,
      })

      const reader = stream.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const raw of lines) {
          const line = raw.trim()
          if (!line.startsWith('data:')) continue
          const data = line.slice(5).trim()
          if (!data || data === '[DONE]') continue

          try {
            const parsed = JSON.parse(data)
            if (parsed.type === 'token' && parsed.content) {
              assistantMessage.content += parsed.content
              session.messages[msgIdx] = { ...assistantMessage }
            } else if (parsed.type === 'tool_start') {
              assistantMessage.toolCalls!.push({ tool: parsed.tool, input: parsed.input })
              session.messages[msgIdx] = { ...assistantMessage }
            } else if (parsed.type === 'tool_end') {
              const tc = assistantMessage.toolCalls!.find(
                t => t.tool === parsed.tool && t.output === undefined
              )
              if (tc) tc.output = parsed.output
              session.messages[msgIdx] = { ...assistantMessage }
            } else if (parsed.type === 'citations') {
              // Server-sourced citations from per-request CitationCollector.
              // ONLY trusted source — do NOT parse from tool_end.
              assistantMessage.citations = parsed.citations || []
              session.messages[msgIdx] = { ...assistantMessage }
            } else if (parsed.type === 'error') {
              assistantMessage.content += '\n\n[错误] ' + (parsed.message || '生成中断')
              session.messages[msgIdx] = { ...assistantMessage }
            }
          } catch {}
        }
      }

      session.updatedAt = new Date().toISOString()
      return assistantMessage
    } catch (error: any) {
      if (error.name === 'AbortError' || error.name === 'CanceledError') {
        assistantMessage.content += '\n\n[已停止]'
        session.messages[msgIdx] = { ...assistantMessage }
        return null
      }
      const errMsg = error.message || '请求失败'
      assistantMessage.content = `[错误] ${errMsg}`
      session.messages[msgIdx] = { ...assistantMessage }
      throw error
    } finally {
      isStreaming.value = false
      abortController.value = null
    }
  }

  function abort() {
    abortController.value?.abort()
  }

  function reset() {
    sessions.value = []
    currentSessionId.value = null
    isStreaming.value = false
    abortController.value?.abort()
    abortController.value = null
  }

  function removeMessage(messageId: string) {
    const session = currentSession.value
    if (!session) return
    const idx = session.messages.findIndex(m => m.id === messageId)
    if (idx === -1) return
    session.messages.splice(idx, 1)
  }

  async function retryLastMessage() {
    const session = currentSession.value
    if (!session || session.messages.length === 0) return null
    const lastUser = [...session.messages].reverse().find(m => m.role === 'user')
    if (!lastUser) return null
    const lastUserIdx = session.messages.findIndex(m => m.id === lastUser.id)
    session.messages.splice(lastUserIdx)
    // retryLastMessage doesn't have workspace/kb context — caller must
    // explicitly re-invoke sendMessage with proper context.
    return null
  }

  return {
    sessions,
    currentSessionId,
    currentSession,
    messages,
    isLoading,
    isStreaming,
    fetchSessions: fetchSessionsList,
    ensureSession,
    newSession,
    selectSession,
    deleteSession,
    sendMessage,
    abort,
    reset,
    removeMessage,
    retryLastMessage
  }
})