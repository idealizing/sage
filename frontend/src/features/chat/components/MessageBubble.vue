<script setup lang="ts">
import { ChevronRight, Wrench } from 'lucide-vue-next'
import type { Message } from '@/features/chat/store'
import CitationBlock from './CitationBlock.vue'
import MarkdownRenderer from './MarkdownRenderer.vue'
import SageMark from '@/shared/components/SageMark.vue'

defineProps<{ message: Message }>()
</script>

<template>
  <article
    class="message"
    :class="`message--${message.role}`"
  >
    <div
      v-if="message.role === 'assistant'"
      class="message__assistant"
    >
      <span
        class="message__icon"
        aria-hidden="true"
      ><SageMark /></span>
      <div class="message__body">
        <details
          v-if="message.toolCalls?.length"
          class="message__tools"
        >
          <summary>
            <Wrench
              :size="15"
              aria-hidden="true"
            />
            工具 · {{ message.toolCalls.length }}
            <ChevronRight
              :size="15"
              aria-hidden="true"
            />
          </summary>
          <ul>
            <li
              v-for="(call, index) in message.toolCalls"
              :key="`${call.tool}-${index}`"
            >
              {{ call.tool }} · {{ call.status === 'complete' ? '已完成' : '执行中' }}
            </li>
          </ul>
        </details>
        <MarkdownRenderer :source="message.content" />
        <CitationBlock
          v-if="message.citations?.length"
          :citations="message.citations"
        />
      </div>
    </div>
    <div
      v-else
      class="message__user"
    >
      <div
        v-if="message.images?.length"
        class="message__images"
      >
        <img
          v-for="image in message.images"
          :key="image"
          :src="image"
          alt="用户附件"
        >
      </div>
      {{ message.content }}
    </div>
  </article>
</template>

<style scoped>
.message { margin-bottom: 28px; }
.message__assistant { display: flex; align-items: flex-start; gap: var(--space-md); }
.message__icon { width: 30px; height: 30px; flex: 0 0 30px; display: inline-flex; align-items: center; justify-content: center; color: var(--color-accent); }
.message__body { min-width: 0; flex: 1; padding-top: 1px; }
.message__user { width: fit-content; max-width: 85%; margin-left: auto; padding: 12px 18px; border: 1px solid var(--color-border-default); border-radius: 16px 16px 4px 16px; background: var(--sage-user-msg-bg); white-space: pre-wrap; overflow-wrap: anywhere; }
.message__images { display: flex; gap: var(--space-sm); margin-bottom: var(--space-sm); }
.message__images img { max-width: 180px; max-height: 180px; object-fit: cover; border-radius: var(--radius-md); }
.message__tools { margin-bottom: var(--space-md); color: var(--color-text-secondary); font-size: var(--text-sm); }
.message__tools summary { display: inline-flex; align-items: center; gap: 6px; cursor: pointer; list-style: none; }
.message__tools summary::-webkit-details-marker { display: none; }
.message__tools[open] summary svg:last-child { transform: rotate(90deg); }
.message__tools ul { margin: var(--space-sm) 0 0; padding: var(--space-sm) var(--space-xl); border-radius: var(--radius-sm); background: var(--color-bg-surface); }
</style>
