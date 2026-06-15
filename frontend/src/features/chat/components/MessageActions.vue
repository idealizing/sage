<script setup lang="ts">
/**
 * MessageActions — 消息底部的"时间 + 删除 / 重试"操作行。
 *
 * Phase 3 改造:
 *  - 跟 MarkdownRenderer / CitationBlock 解耦,MessageBubble 壳里只组合
 *  - delete / retry 按钮是文本按钮(无需 aria-label,文本本身就是 accessible name)
 *  - 重试按钮仅在消息以 `[错误]` / `Error:` / `[已停止]` 开头时显示
 *    —— 这是 chat store 里"生成失败"的标签约定
 *  - 颜色 / 间距 走 token
 */
import { computed } from 'vue'
import type { Message } from '@/features/chat/store'

const props = defineProps<{
  message: Message
}>()

defineEmits<{
  delete: [id: string]
  retry: [id: string]
}>()

const isError = computed(() =>
  props.message.content.startsWith('[错误]') ||
  props.message.content.startsWith('Error:') ||
  props.message.content.startsWith('[已停止]')
)

function formatTime(t?: string): string {
  if (!t) return ''
  const d = new Date(t)
  if (isNaN(d.getTime())) return ''
  return d.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
  })
}
</script>

<template>
  <div class="sage-msg-actions">
    <time
      v-if="message.createdAt"
      class="sage-msg-actions__time numeric"
      :datetime="message.createdAt"
    >{{ formatTime(message.createdAt) }}</time>
    <button
      type="button"
      class="sage-msg-actions__btn"
      @click="$emit('delete', message.id)"
    >
      删除
    </button>
    <button
      v-if="isError"
      type="button"
      class="sage-msg-actions__btn sage-msg-actions__btn--retry"
      @click="$emit('retry', message.id)"
    >
      重试
    </button>
  </div>
</template>

<style lang="scss" scoped>
.sage-msg-actions {
  display: flex;
  gap: var(--space-sm);
  align-items: center;
  margin-top: var(--space-xs);
  font-size: var(--text-xs);
}

.sage-msg-actions__time {
  color: var(--color-text-muted);
}

.sage-msg-actions__btn {
  padding: 0;
  background: none;
  border: none;
  font-family: inherit;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  cursor: pointer;
  transition: color var(--transition-fast);

  &:hover { color: var(--color-status-error-fg); }
}

.sage-msg-actions__btn--retry {
  color: var(--color-accent);

  &:hover { color: var(--color-accent-hover); }
}
</style>
