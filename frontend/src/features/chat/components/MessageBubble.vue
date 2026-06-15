<script setup lang="ts">
/**
 * MessageBubble — 单条消息壳(用户 / 助手 / 错误 / 含图片 / 含引用 都走这条)。
 *
 * Phase 3 改造:
 *  - 拆出 3 个子组件(MarkdownRenderer / CitationBlock / MessageActions),
 *    MessageBubble 只负责"行布局 + 头像 + 内容分发 + 图片附件"
 *  - 用户气泡的 #fff 硬编码 → `var(--color-text-on-accent)`(light 主题下
 *    "白底 + 白文字"会糊)
 *  - 整体从 `<div>` 改 `<article>`,语义更准(消息是独立条目)
 *  - 引用编号的背景色之前是 `color: white` 硬编码,这里没动(citation-number
 *    改在 CitationBlock 里用 --color-text-on-accent)
 *  - emoji avatar(🧙‍♂️)换 Avatar 原语,Sage 名
 */
import { computed } from 'vue'
import type { Message } from '@/features/chat/store'
import Avatar from '@/shared/components/Avatar.vue'
import MarkdownRenderer from './MarkdownRenderer.vue'
import CitationBlock from './CitationBlock.vue'
import MessageActions from './MessageActions.vue'

const props = defineProps<{
  message: Message
}>()

defineEmits<{
  delete: [id: string]
  retry: [id: string]
  'image-click': [url: string]
}>()

const isUser = computed(() => props.message.role === 'user')
const isError = computed(() =>
  props.message.content.startsWith('[错误]') ||
  props.message.content.startsWith('Error:') ||
  props.message.content.startsWith('[已停止]')
)
</script>

<template>
  <article
    :class="['sage-msg', `sage-msg--${message.role}`, { 'sage-msg--error': isError }]"
    :aria-label="`${message.role === 'user' ? '你' : 'Sage'}的${isError ? '错误消息' : '消息'}`"
  >
    <Avatar
      v-if="!isUser"
      name="Sage"
      size="sm"
      class="sage-msg__avatar"
    />
    <div class="sage-msg__body">
      <div
        v-if="isUser"
        class="sage-msg__content sage-msg__content--user"
      >
        {{ message.content }}
      </div>
      <MarkdownRenderer
        v-else
        :source="message.content"
        class="sage-msg__content sage-msg__content--assistant"
      />

      <div
        v-if="message.images?.length"
        class="sage-msg__images"
      >
        <button
          v-for="(img, idx) in message.images"
          :key="idx"
          type="button"
          class="sage-msg__image-btn"
          :aria-label="`放大图片 ${idx + 1}`"
          @click="$emit('image-click', img)"
        >
          <img
            :src="img"
            class="sage-msg__image"
            :alt="`附件图片 ${idx + 1}`"
          >
        </button>
      </div>

      <CitationBlock
        v-if="message.citations?.length"
        :citations="message.citations"
      />

      <MessageActions
        :message="message"
        @delete="$emit('delete', $event)"
        @retry="$emit('retry', $event)"
      />
    </div>
  </article>
</template>

<style lang="scss" scoped>
.sage-msg {
  display: flex;
  gap: var(--space-md);
  padding: var(--space-sm) var(--space-lg);
  margin-bottom: var(--space-xs);
}

.sage-msg--user {
  flex-direction: row-reverse;

  .sage-msg__content--user {
    background: var(--sage-user-msg-bg);
    color: var(--sage-user-msg-fg);
    border: 1px solid var(--sage-user-msg-border);
  }
}

.sage-msg--assistant {
  .sage-msg__content--assistant {
    background: var(--sage-assistant-msg-bg);
    border: 1px solid var(--sage-assistant-msg-border);
  }
}

.sage-msg--error {
  .sage-msg__content--assistant {
    border-color: var(--color-status-error-border);
  }
}

.sage-msg__avatar {
  margin-top: 2px;
  flex-shrink: 0;
}

.sage-msg__body {
  display: flex;
  flex-direction: column;
  max-width: 72%;
  min-width: 0;
}

.sage-msg__content {
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-lg);
  font-size: var(--text-base);
  line-height: var(--lh-loose);
  word-wrap: break-word;
  overflow-wrap: break-word;
}

.sage-msg__images {
  display: flex;
  gap: var(--space-sm);
  flex-wrap: wrap;
  margin-top: var(--space-sm);
}

.sage-msg__image-btn {
  padding: 0;
  background: none;
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  cursor: zoom-in;
  overflow: hidden;
  transition: border-color var(--transition-fast);

  &:hover { border-color: var(--color-accent); }
}

.sage-msg__image {
  display: block;
  max-width: 200px;
  transition: opacity var(--transition-fast);
  &:hover { opacity: 0.92; }
}
</style>
