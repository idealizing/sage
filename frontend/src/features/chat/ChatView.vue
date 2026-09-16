<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowDown } from 'lucide-vue-next'
import { useChatScroll } from '@/shared/composables/useChatScroll'
import { useChatStore } from './store'
import ChatInput from './components/ChatInput.vue'
import MessageBubble from './components/MessageBubble.vue'
import { useToast } from '@/shared/composables/useToast'
import { getApiErrorMessage } from '@/shared/utils/error'

const chat = useChatStore()
const route = useRoute()
const router = useRouter()
const toast = useToast()

const threadElement = ref<HTMLElement | null>(null)
const messagesElement = ref<HTMLElement | null>(null)
const { following, onScroll, scrollToLatest } = useChatScroll(
  messagesElement,
  () => `${chat.messages.length}:${chat.messages.at(-1)?.content ?? ''}`,
  () => chat.currentSessionId,
  threadElement,
)
const isEmpty = computed(() => chat.messages.length === 0)

watch(
  () => route.query.sessionId,
  async (sessionId) => {
    if (typeof sessionId !== 'string' || sessionId === chat.currentSessionId) return
    try {
      await chat.selectSession(sessionId)
    } catch (error: unknown) {
      if (route.query.sessionId !== sessionId) return
      toast.error(getApiErrorMessage(error, '会话加载失败'))
      await router.replace('/')
    }
  },
  { immediate: true },
)

watch(
  () => chat.currentSessionId,
  (sessionId) => {
    if (sessionId && route.query.sessionId !== sessionId) {
      void router.replace({ path: '/', query: { sessionId } })
    }
  },
)

async function send(content: string, images?: string[]) {
  try {
    scrollToLatest()
    await chat.sendMessage(content, { images })
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '发送失败'))
  }
}
</script>

<template>
  <div
    class="chat-page"
    :class="{ 'chat-page--empty': isEmpty }"
  >
    <div
      ref="messagesElement"
      class="chat-page__messages"
      aria-live="polite"
      @scroll="onScroll"
    >
      <section
        v-if="isEmpty"
        class="chat-page__empty"
      >
        <p v-if="chat.isLoadingMessages">
          加载中…
        </p>
        <h1 v-else>
          有什么可以帮你？
        </h1>
      </section>
      <div
        v-else
        ref="threadElement"
        class="chat-page__thread"
      >
        <MessageBubble
          v-for="message in chat.messages"
          :key="message.id"
          :message="message"
        />
      </div>
    </div>
    <div class="chat-page__composer">
      <button
        v-if="!following && !isEmpty"
        class="chat-page__latest"
        type="button"
        aria-label="回到最新消息"
        @click="scrollToLatest"
      >
        <ArrowDown
          :size="18"
          aria-hidden="true"
        />
      </button>
      <ChatInput
        :streaming="chat.isStreaming"
        :disabled="chat.isLoadingMessages"
        @send="send"
        @abort="chat.stop"
      />
    </div>
  </div>
</template>

<style scoped>
.chat-page { position: relative; height: 100%; display: flex; flex-direction: column; }
.chat-page__messages { min-height: 0; flex: 1; overflow-y: auto; }
.chat-page__latest { position: absolute; left: calc(50% - 18px); top: -40px; width: 36px; height: 36px; display: grid; place-items: center; border: 1px solid var(--color-border-default); border-radius: 50%; background: var(--color-bg-app); cursor: pointer; }
.chat-page__thread { width: min(calc(100% - var(--page-inline-offset)), var(--input-max-width)); margin: 0 auto; padding: 32px 0 24px; }
.chat-page__empty { width: min(100%, var(--input-max-width)); margin: 0 auto; padding: 24px var(--page-gutter) 28px; text-align: center; }
.chat-page__empty h1 { margin: 0; color: var(--color-text-heading); font-size: clamp(25px, 3vw, 32px); font-weight: 500; letter-spacing: -.035em; line-height: 1.4; }
.chat-page__intro { margin: 12px 0 0; color: var(--color-text-tertiary); font-size: 16px; }
.chat-page__composer { position: relative; flex-shrink: 0; padding: 18px var(--page-gutter) 12px; background: linear-gradient(transparent, var(--color-bg-app) 18%); }
.chat-page__hint { margin: 10px 0 0; color: var(--color-text-muted); text-align: center; font-size: 13px; }
.chat-page--empty { justify-content: center; overflow-y: auto; padding: 24px 0 100px; }
.chat-page--empty .chat-page__messages { flex: 0 0 auto; overflow: visible; }
.chat-page--empty .chat-page__composer { position: static; flex-shrink: 0; padding-top: 0; background: transparent; }
.chat-page--empty .chat-page__hint { display: none; }
.chat-page__shortcuts { display: flex; justify-content: center; flex-wrap: wrap; gap: 12px; margin: 8px var(--page-gutter) 0; }
.chat-page__shortcuts a { display: inline-flex; align-items: center; gap: 8px; padding: 7px 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-secondary); background: var(--color-bg-app); text-decoration: none; transition: background var(--transition-fast); }
.chat-page__shortcuts a:hover { background: var(--color-bg-hover); }
.chat-page__shortcuts svg { color: var(--color-text-tertiary); }
.chat-page__shortcuts strong { font-size: 14px; font-weight: 400; }
@media (max-width: 767px) {
  .chat-page--empty { justify-content: safe center; padding: 16px 0 60px; }
  .chat-page__empty { padding-bottom: 24px; }
  .chat-page__shortcuts { gap: 8px; }
  .chat-page__shortcuts a { padding: 7px 9px; }
}
</style>
