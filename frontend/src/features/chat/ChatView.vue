<script setup lang="ts">
import { ref, nextTick, watch, computed, inject } from 'vue'
import { useChatStore } from '@/features/chat/store'
import MessageBubble from '@/features/chat/components/MessageBubble.vue'
import ChatInput from '@/features/chat/components/ChatInput.vue'
import Lightbox from '@/features/chat/components/Lightbox.vue'

const chatStore = useChatStore()
const messagesContainer = ref<HTMLElement>()
const lightboxRef = ref<InstanceType<typeof Lightbox>>()
const toastRef = inject<any>('toast')

const messages = computed(() => chatStore.messages)
const isEmpty = computed(() => messages.value.length === 0 && !chatStore.isStreaming)

watch(messages, async () => {
  await nextTick()
  scrollToBottom()
}, { deep: true })

function scrollToBottom() {
  if (messagesContainer.value) {
    messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
  }
}

async function handleSend(content: string, images?: string[], ragKbId?: string) {
  await chatStore.sendMessage(content, images, ragKbId)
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
  toastRef?.value?.info('重新发送中...')
  try {
    await chatStore.retryLastMessage()
  } catch (e: any) {
    toastRef?.value?.error(e.message || '重试失败')
  }
}

const suggestions = [
  { text: '你好，请介绍一下自己' },
  { text: '帮我写一段Python代码' },
  { text: '解释一下什么是机器学习' },
  { text: '总结这篇文章' }
]

function applySuggestion(text: string) {
  handleSend(text)
}
</script>

<template>
  <div class="chat-view">
    <div ref="messagesContainer" class="chat-messages">
      <div v-if="isEmpty" class="chat-empty">
        <div class="chat-empty-icon">🧙‍♂️</div>
        <h2>Sage 智能助手</h2>
        <p>你的智能助手，随时为你解答问题、编写代码、分析数据</p>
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
      :disabled="chatStore.isStreaming"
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