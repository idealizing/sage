<script setup lang="ts">
/**
 * CitationBlock — 助手消息的"检索来源"列表。
 *
 * Phase 3 改造:
 *  - 展开/收起状态改 reactive `Set<number>`,不再 document.querySelector
 *  - 展开按钮加 `aria-expanded`(屏阅读器能读出"已展开/已折叠")
 *  - 默认每条展示前 200 字 + "展开更多",展开后显示全文 + "收起"
 *  - 颜色 / 间距 / 圆角 走 token
 */
import { ref } from 'vue'
import type { Citation } from '@/features/chat/api'

defineProps<{
  citations: Citation[]
}>()

const expanded = ref<Set<number>>(new Set())

function isExpanded(idx: number): boolean {
  return expanded.value.has(idx)
}

function toggle(idx: number) {
  const next = new Set(expanded.value)
  if (next.has(idx)) {
    next.delete(idx)
  } else {
    next.add(idx)
  }
  expanded.value = next
}

const SNIPPET_PREVIEW = 200

function snippet(content?: string): string {
  if (!content) return ''
  if (content.length <= SNIPPET_PREVIEW) return content
  return content.slice(0, SNIPPET_PREVIEW) + '…'
}
</script>

<template>
  <section
    class="sage-citations"
    :aria-label="`检索来源 ${citations.length} 条`"
  >
    <header class="sage-citations__head">
      <span class="sage-citations__title">检索来源</span>
      <span class="sage-citations__count">{{ citations.length }} 条</span>
    </header>
    <ol class="sage-citations__list">
      <li
        v-for="(c, idx) in citations"
        :key="`${c.chunk_id || c.document_id || idx}`"
        class="sage-citation"
      >
        <div class="sage-citation__head">
          <span
            class="sage-citation__num"
            aria-hidden="true"
          >{{ idx + 1 }}</span>
          <span class="sage-citation__source">{{ c.source || '未知文件' }}</span>
          <span
            v-if="c.page_start"
            class="sage-citation__page"
          >
            第 {{ c.page_start }}{{ c.page_end && c.page_end !== c.page_start ? `–${c.page_end}` : '' }} 页
          </span>
          <span
            v-if="c.score != null"
            class="sage-citation__score numeric"
          >{{ (c.score * 100).toFixed(1) }}%</span>
        </div>
        <p class="sage-citation__content">
          {{ isExpanded(idx) ? (c.content || '') : snippet(c.content) }}
        </p>
        <button
          v-if="(c.content?.length || 0) > SNIPPET_PREVIEW"
          type="button"
          class="sage-citation__toggle"
          :aria-expanded="isExpanded(idx)"
          @click="toggle(idx)"
        >
          {{ isExpanded(idx) ? '收起' : '展开更多' }}
        </button>
      </li>
    </ol>
  </section>
</template>

<style lang="scss" scoped>
.sage-citations {
  margin-top: var(--space-sm);
  border: 1px solid var(--color-border-subtle);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--color-bg-elevated);
}

.sage-citations__head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-sm) var(--space-md);
  background: var(--color-bg-hover);
  font-size: var(--text-sm);
  border-bottom: 1px solid var(--color-hairline);
}

.sage-citations__title {
  font-weight: var(--font-medium);
  color: var(--color-text-primary);
}

.sage-citations__count {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  font-family: var(--font-mono);
}

.sage-citations__list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.sage-citation {
  padding: var(--space-sm) var(--space-md);
  border-bottom: 1px solid var(--color-hairline);

  &:last-child { border-bottom: none; }
}

.sage-citation__head {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  margin-bottom: 4px;
  flex-wrap: wrap;
}

.sage-citation__num {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: var(--radius-full);
  background: var(--color-accent);
  color: var(--color-text-on-accent);
  font-size: 11px;
  font-weight: var(--font-semibold);
  font-family: var(--font-mono);
  flex-shrink: 0;
}

.sage-citation__source {
  font-size: var(--text-sm);
  font-weight: var(--font-medium);
  color: var(--color-text-primary);
}

.sage-citation__page {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}

.sage-citation__score {
  font-size: var(--text-xs);
  color: var(--color-accent);
  margin-left: auto;
}

.sage-citation__content {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  line-height: var(--lh-base);
  white-space: pre-wrap;
}

.sage-citation__toggle {
  margin-top: var(--space-xs);
  padding: 0;
  background: none;
  border: none;
  font-size: var(--text-xs);
  font-family: inherit;
  color: var(--color-accent);
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
  text-decoration-color: transparent;
  transition: text-decoration-color var(--transition-fast);

  &:hover { text-decoration-color: var(--color-accent); }
}
</style>
