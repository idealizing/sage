<script setup lang="ts">
import { ref, nextTick, watch, computed, inject } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useChatStore } from '@/features/chat/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import { useKnowledgeStore } from '@/features/knowledge/store'
import MessageBubble from '@/features/chat/components/MessageBubble.vue'
import ChatInput from '@/features/chat/components/ChatInput.vue'
import Lightbox from '@/features/chat/components/Lightbox.vue'

const chatStore = useChatStore()
const knowledgeStore = useKnowledgeStore()
const workspaceStore = useWorkspaceStore()
const route = useRoute()
const router = useRouter()
const messagesContainer = ref<HTMLElement>()
const lightboxRef = ref<InstanceType<typeof Lightbox>>()
const toastRef = inject<any>('toast')

const messages = computed(() => chatStore.messages)
const isEmpty = computed(() => messages.value.length === 0 && !chatStore.isStreaming)

// KB 范围从 URL ?kbIds=id1,id2 传入。空表示用 workspace 默认(全部可访问 KB)
const kbIdsFromUrl = computed<string[] | undefined>(() => {
  const v = route.query.kbIds
  if (!v) return undefined
  if (Array.isArray(v)) return v.map(String).filter(Boolean)
  return String(v).split(',').map(s => s.trim()).filter(Boolean)
})

// 顶部 KB 范围提示文案
const scopeLabel = computed<string | null>(() => {
  const ids = kbIdsFromUrl.value
  if (!ids?.length) return null
  const kbs = knowledgeStore.knowledgeBases.filter(kb => ids.includes(kb.id))
  if (kbs.length === 0) return null
  return kbs.map(k => k.name).join(', ')
})

// 工作空间未选择时禁用输入
const noWorkspace = computed(() => !workspaceStore.currentWorkspace)

watch(messages, async () => {
  await nextTick()
  scrollToBottom()
}, { deep: true })

function scrollToBottom() {
  if (messagesContainer.value) {
    messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
  }
}

async function handleSend(content: string, images?: string[]) {
  if (!workspaceStore.currentWorkspace) {
    toastRef?.value?.error('请先选择工作空间')
    return
  }
  await chatStore.sendMessage(content, {
    images,
    workspaceId: workspaceStore.currentWorkspace.id,
    knowledgeBaseIds: kbIdsFromUrl.value,
  })
}

function handleAbort() {
  chatStore.abort()
}

function handleImageClick(url: string) {
  lightboxRef.value?.show(url)
}

async function handleDeleteMessage(id: string) {
  chatStore.removeMessage(id)
  toastRef?.value?.success('消息已删除')
}

async function handleRetryMessage(_id: string) {
  if (chatStore.isStreaming) {
    toastRef?.value?.warning('请先停止当前生成')
    return
  }
  // Note: full retry needs the original workspace/kb context, which is
  // captured at send-time. For simplicity, surface a message.
  toastRef?.value?.info('请重新发送消息')
}

function exitScope() {
  router.push({ path: '/', query: {} })
}

function goHome() {
  router.push('/')
}

const suggestions = computed(() => {
  if (scopeLabel.value) {
    return [
      { text: `总结「${scopeLabel.value}」的主要观点` },
      { text: '基于文档回答:这个产品的核心功能是什么?' },
      { text: '从文档中找:常见问题 FAQ' },
      { text: '用知识库内容帮我起草一份周报' }
    ]
  }
  return [
    { text: '你好,请介绍一下自己' },
    { text: '帮我写一段Python代码' },
    { text: '解释一下什么是机器学习' },
    { text: '总结这篇文章' }
  ]
})

function applySuggestion(text: string) {
  handleSend(text)
}
</script>

<template>
  <div class="chat-view">
    <!-- KB 范围模式:顶部提示 + 退出按钮 -->
    <div v-if="scopeLabel" class="rag-context-header">
      <div class="bc">
        <button class="bc-link" @click="goHome">← 返回普通 Chat</button>
        <span class="bc-sep">/</span>
        <span class="bc-current">检索范围:{{ scopeLabel }}</span>
      </div>
      <button class="exit-btn" @click="exitScope" title="退出 KB 范围检索">
        退出范围
      </button>
    </div>

    <!-- 无工作空间时提示 -->
    <div v-if="noWorkspace" class="workspace-warning">
      请先在 <a href="/knowledge">知识库</a> 页面选择工作空间后再开始对话。
    </div>

    <div ref="messagesContainer" class="chat-messages">
      <div v-if="isEmpty && !noWorkspace" class="chat-empty">
        <div class="chat-empty-icon">{{ scopeLabel ? '🧠' : '🧙‍♂️' }}</div>
        <h2>{{ scopeLabel ? `Chat · ${scopeLabel}` : 'Sage 智能助手' }}</h2>
        <p>{{ scopeLabel ? '回答将基于检索到的知识库内容,引用会显示在消息末尾' : '你的智能助手,随时为你解答问题、编写代码、分析数据' }}</p>
        <div class="chat-suggestions">
          <button v-for="s in suggestions" :key="s.text" class="suggestion-btn" @click="applySuggestion(s.text)">
            {{ s.text }}
          </button>
        </div>
      </div>

      <MessageBubble
        v-for="msg in messages"
        :key="msg.id"
        :message="msg"
        @delete="handleDeleteMessage"
        @retry="handleRetryMessage"
        @image-click="handleImageClick"
      />

      <div v-if="chatStore.isStreaming" class="chat-loading">
        <span class="loading-dot" /><span class="loading-dot" /><span class="loading-dot" />
      </div>
    </div>

    <ChatInput
      :disabled="chatStore.isStreaming || noWorkspace"
      :scope-label="scopeLabel"
      @send="handleSend"
      @abort="handleAbort"
    />

    <Lightbox ref="lightboxRef" />
  </div>
</template>

<style lang="scss" scoped>
.chat-view {
  display: flex; flex-direction: column; height: 100%;
  max-width: var(--input-max-width); margin: 0 auto; width: 100%;
}
.chat-messages { flex: 1; overflow-y: auto; padding: var(--space-lg) 0; }

.rag-context-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: var(--space-sm) var(--space-md);
  background: rgba(var(--sage-accent-rgb), 0.06);
  border-bottom: 1px solid var(--sage-surface-active);
  margin-bottom: var(--space-sm);
}
.bc { display: flex; align-items: center; gap: var(--space-sm); font-size: var(--text-sm); }
.bc-link { background: transparent; border: none; cursor: pointer; color: var(--sage-accent-light); padding: 0; font-size: var(--text-sm); &:hover { text-decoration: underline; } }
.bc-sep { color: var(--sage-text-muted); }
.bc-current { color: var(--sage-text-primary); font-weight: var(--font-medium); }
.exit-btn {
  padding: 4px 10px; font-size: var(--text-xs);
  background: transparent; color: var(--sage-text-secondary);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
  cursor: pointer;
  &:hover { color: var(--sage-error); border-color: var(--sage-error); }
}

.workspace-warning {
  margin: var(--space-md) auto;
  padding: var(--space-md);
  max-width: 500px;
  background: rgba(245, 158, 11, 0.1);
  color: #f59e0b;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  a { color: var(--sage-accent-light); text-decoration: underline; }
}

.chat-empty {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  height: 100%; color: var(--sage-text-tertiary);
  .chat-empty-icon { font-size: 48px; margin-bottom: var(--space-lg); }
  h2 { font-size: var(--text-2xl); font-weight: var(--font-semibold); color: var(--sage-text-primary); margin: 0 0 var(--space-sm); }
  p { font-size: var(--text-base); margin: 0 0 var(--space-xl); }
}

.chat-suggestions {
  display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-sm); max-width: 500px; width: 100%;
}
.suggestion-btn {
  display: flex; align-items: center; justify-content: center;
  padding: var(--space-md); background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-md);
  color: var(--sage-text-secondary); font-size: var(--text-sm);
  text-align: center; cursor: pointer; transition: all var(--transition-fast);
  &:hover { border-color: var(--sage-accent); color: var(--sage-text-primary); background: var(--sage-surface-hover); }
}

.chat-loading {
  display: flex; align-items: center; gap: 4px; padding: var(--space-md) var(--space-lg);
}
.loading-dot {
  width: 6px; height: 6px; border-radius: 50%; background: var(--sage-accent);
  animation: bounce 1.4s infinite both;
  &:nth-child(2) { animation-delay: 0.16s; }
  &:nth-child(3) { animation-delay: 0.32s; }
}
@keyframes bounce { 0%, 80%, 100% { transform: scale(0); } 40% { transform: scale(1); } }

@media (max-width: 768px) {
  .chat-suggestions { grid-template-columns: 1fr; }
}
</style>