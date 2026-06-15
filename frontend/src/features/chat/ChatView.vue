<script setup lang="ts">
/**
 * ChatView — Chat 主路由页(空态 / 消息流 / 输入区 / KB 范围 header)。
 *
 * Phase 3 改造:
 *  - `inject<any>('toast')` → `useToast()`(类型化 facade)
 *  - workspace-warning 区块改 Alert variant="warning",修 #f59e0b 硬编码
 *  - 空态用 EmptyState 原语,emoji 包 aria-hidden
 *  - 流式指示器改 LoadingDots 原语(role="status" aria-live="polite" 内置)
 *  - 顶部 breadcrumb 用 Breadcrumb 原语
 *  - "退出范围"用 Button 变体 secondary
 *  - `handleSend` 加 try/catch + toast.error 走 `getApiErrorMessage` 归一化
 *  - user-msg #fff 文字 → token(MessageBubble 内部已修,这里确保不重复)
 */
import { ref, nextTick, watch, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useChatStore, SessionNotFoundError } from '@/features/chat/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import { useKnowledgeStore } from '@/features/knowledge/store'
import MessageBubble from '@/features/chat/components/MessageBubble.vue'
import ChatInput from '@/features/chat/components/ChatInput.vue'
import Lightbox from '@/features/chat/components/Lightbox.vue'
import { useToast } from '@/shared/composables/useToast'
import { getApiErrorMessage } from '@/shared/utils/error'
import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import EmptyState from '@/shared/components/EmptyState.vue'
import LoadingDots from '@/shared/components/LoadingDots.vue'

const chatStore = useChatStore()
const knowledgeStore = useKnowledgeStore()
const workspaceStore = useWorkspaceStore()
const route = useRoute()
const router = useRouter()
const toast = useToast()

const messagesContainer = ref<HTMLElement>()
const lightboxRef = ref<InstanceType<typeof Lightbox>>()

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

// URL ?sessionId 同步到 store。immediate 覆盖初始挂载（刷新 / 登录后跳转），
// watch 覆盖浏览器前进/后退。登录后 currentWorkspace 已由
// authStore.login() 预加载，不再与 AppSidebar 竞态。

watch(
  () => chatStore.currentSessionId,
  (id) => {
    if (route.query.sessionId === id) return
    const query = { ...route.query }
    if (id) {
      query.sessionId = id
    } else {
      delete query.sessionId
    }
    router.replace({ query })
  }
)

watch(
  () => route.query.sessionId,
  async (newId) => {
    if (typeof newId !== 'string' || !newId) return
    if (newId === chatStore.currentSessionId) return
    if (!workspaceStore.currentWorkspace) return
    try {
      await chatStore.selectSession(newId, workspaceStore.currentWorkspace.id)
    } catch (e) {
      if (e instanceof SessionNotFoundError) {
        router.replace({ query: {} })
        toast.error('会话不存在或已删除')
      } else {
        toast.error(getApiErrorMessage(e, '加载会话失败'))
      }
    }
  },
  { immediate: true }
)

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
    toast.error('请先选择工作空间')
    return
  }
  try {
    await chatStore.sendMessage(content, {
      images,
      workspaceId: workspaceStore.currentWorkspace.id,
      knowledgeBaseIds: kbIdsFromUrl.value,
    })
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '发送失败'))
  }
}

function handleAbort() {
  chatStore.abort()
}

function handleImageClick(url: string) {
  lightboxRef.value?.show(url)
}

async function handleDeleteMessage(id: string) {
  chatStore.removeMessage(id)
  toast.success('消息已删除')
}

async function handleRetryMessage(_id: string) {
  if (chatStore.isStreaming) {
    toast.warning('请先停止当前生成')
    return
  }
  // Note: full retry needs the original workspace/kb context, which is
  // captured at send-time. For simplicity, surface a message.
  toast.info('请重新发送消息')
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
    <div
      v-if="scopeLabel"
      class="chat-view__scope-header"
    >
      <div class="chat-view__scope-crumbs">
        <button
          type="button"
          class="chat-view__scope-back"
          @click="goHome"
        >
          ← 返回普通 Chat
        </button>
        <span
          class="chat-view__scope-sep"
          aria-hidden="true"
        >/</span>
        <span class="chat-view__scope-current">检索范围:{{ scopeLabel }}</span>
      </div>
      <Button
        variant="ghost"
        size="sm"
        @click="exitScope"
      >
        退出范围
      </Button>
    </div>

    <!-- 无工作空间时提示 -->
    <div
      v-if="noWorkspace"
      class="chat-view__ws-warning"
    >
      <Alert
        variant="warning"
        title="未选择工作空间"
      >
        请先在
        <router-link to="/knowledge">
          知识库
        </router-link>
        页面选择工作空间后再开始对话。
      </Alert>
    </div>

    <div
      ref="messagesContainer"
      class="chat-messages"
    >
      <EmptyState
        v-if="isEmpty && !noWorkspace"
        class="chat-empty"
        :title="scopeLabel ? `Chat · ${scopeLabel}` : 'Sage 智能助手'"
        :description="scopeLabel ? '回答将基于检索到的知识库内容,引用会显示在消息末尾' : '你的智能助手,随时为你解答问题、编写代码、分析数据'"
      >
        <template #icon>
          <span
            class="chat-empty__icon"
            aria-hidden="true"
          >{{ scopeLabel ? '🧠' : '🧙‍♂️' }}</span>
        </template>
        <div class="chat-suggestions">
          <button
            v-for="s in suggestions"
            :key="s.text"
            type="button"
            class="chat-suggestion-btn"
            @click="applySuggestion(s.text)"
          >
            {{ s.text }}
          </button>
        </div>
      </EmptyState>

      <MessageBubble
        v-for="msg in messages"
        :key="msg.id"
        :message="msg"
        @delete="handleDeleteMessage"
        @retry="handleRetryMessage"
        @image-click="handleImageClick"
      />

      <div
        v-if="chatStore.isStreaming"
        class="chat-loading"
      >
        <LoadingDots label="Sage 正在生成回答" />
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
  display: flex;
  flex-direction: column;
  height: 100%;
  max-width: var(--input-max-width);
  margin: 0 auto;
  width: 100%;
}

.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-lg) 0;
}

.chat-view__scope-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-sm) var(--space-md);
  background: var(--color-accent-subtle);
  border-bottom: 1px solid var(--color-border-subtle);
  margin-bottom: var(--space-sm);
}

.chat-view__scope-crumbs {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  font-size: var(--text-sm);
  min-width: 0;
}

.chat-view__scope-back {
  background: transparent;
  border: none;
  cursor: pointer;
  color: var(--color-accent);
  padding: 0;
  font-size: var(--text-sm);
  font-family: inherit;
  text-decoration: underline;
  text-underline-offset: 3px;
  text-decoration-color: transparent;
  transition: text-decoration-color var(--transition-fast);

  &:hover { text-decoration-color: var(--color-accent); }
}

.chat-view__scope-sep {
  color: var(--color-text-muted);
  font-family: var(--font-mono);
}

.chat-view__scope-current {
  color: var(--color-text-primary);
  font-weight: var(--font-medium);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.chat-view__ws-warning {
  margin: var(--space-md) auto;
  max-width: 600px;
  width: calc(100% - var(--space-lg) * 2);

  a {
    color: var(--color-accent);
    text-decoration: underline;
  }
}

.chat-empty {
  height: 100%;
  justify-content: center;

  :deep(.sage-empty__title) {
    font-size: var(--text-2xl);
  }
}

.chat-empty__icon {
  font-size: 48px;
  display: inline-flex;
  line-height: 1;
}

.chat-suggestions {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-sm);
  max-width: 500px;
  width: 100%;
  margin-top: var(--space-md);
}

.chat-suggestion-btn {
  padding: var(--space-md);
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-family: inherit;
  font-size: var(--text-sm);
  text-align: center;
  cursor: pointer;
  transition: border-color var(--transition-fast), color var(--transition-fast);

  &:hover {
    border-color: var(--color-accent);
    color: var(--color-text-primary);
  }
}

.chat-loading {
  display: flex;
  align-items: center;
  padding: var(--space-md) var(--space-lg);
}

@media (max-width: 768px) {
  .chat-suggestions { grid-template-columns: 1fr; }
}
</style>
