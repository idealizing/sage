<script setup lang="ts">
/**
 * MarkdownRenderer — 渲染助手消息的 markdown 内容。
 *
 * Phase 3 改造:
 *  - 使用 shared/composables/useMarkdown 模块级单例(marked + hljs + DOMPurify
 *    集中配置,不再每条消息 `marked.setOptions`)
 *  - 代码块复制按钮改 Vue 渲染(event delegation + 浮动按钮),不再
 *    imperative `pre.appendChild(btn)`
 *  - 接受 DOMPurify 净化后的 HTML 是 Phase 3 plan 明确允许的 v-html 集中点
 *    (其他 v-html 已收敛:KBSearchPanel 在 Phase 5 重写)
 */
import { computed, ref } from 'vue'
import { useMarkdown } from '@/shared/composables/useMarkdown'
import { useClipboard } from '@/shared/composables/useClipboard'

const props = defineProps<{
  source: string
}>()

const { render } = useMarkdown()
const { copy, copied } = useClipboard(2000)

const renderedHtml = computed(() => render(props.source))

// Code block 复制按钮:在容器上做 mouse 委托,找到 hovered <pre> 时显示
// 一个绝对定位的按钮。Vue 渲染,零 imperative DOM。
const contentRef = ref<HTMLElement | null>(null)
const hoveredPre = ref<HTMLElement | null>(null)
const btnPos = ref<{ top: number; right: number } | null>(null)
const btnLabel = computed(() => (copied.value ? '已复制' : '复制'))

function onMouseMove(e: MouseEvent) {
  const container = contentRef.value
  if (!container) return
  const target = e.target as Element | null
  if (!target) {
    hoveredPre.value = null
    return
  }
  const pre = target.closest('pre') as HTMLElement | null
  if (!pre || !container.contains(pre)) {
    hoveredPre.value = null
    return
  }
  if (hoveredPre.value === pre) return
  hoveredPre.value = pre
  const preRect = pre.getBoundingClientRect()
  const containerRect = container.getBoundingClientRect()
  btnPos.value = {
    top: preRect.top - containerRect.top + 8,
    right: containerRect.right - preRect.right + 8,
  }
}

function onMouseLeave() {
  hoveredPre.value = null
}

async function onCopy() {
  const pre = hoveredPre.value
  if (!pre) return
  const code = pre.querySelector('code')?.textContent ?? pre.textContent ?? ''
  await copy(code)
}
</script>

<template>
  <div
    class="sage-markdown"
    @mousemove="onMouseMove"
    @mouseleave="onMouseLeave"
  >
    <div
      ref="contentRef"
      class="sage-markdown__content"
      v-html="renderedHtml"
    />
    <button
      v-if="hoveredPre && btnPos"
      type="button"
      class="sage-markdown__copy"
      :class="{ 'sage-markdown__copy--ok': copied }"
      :style="{ top: `${btnPos.top}px`, right: `${btnPos.right}px` }"
      :aria-label="btnLabel + '代码'"
      @click="onCopy"
    >
      {{ btnLabel }}
    </button>
  </div>
</template>

<style lang="scss" scoped>
.sage-markdown {
  position: relative;
}

.sage-markdown__content {
  :deep(pre) {
    position: relative;
    margin: var(--space-sm) 0;
    border-radius: var(--radius-md);
    overflow-x: auto;
    background: var(--sage-code-bg);
    border: 1px solid var(--color-hairline);

    code {
      display: block;
      padding: var(--space-md);
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      color: var(--sage-code-fg);
      background: transparent;
      border-radius: 0;
    }
  }

  :deep(code:not(pre code)) {
    padding: 2px 6px;
    background: var(--sage-code-bg);
    border-radius: var(--radius-xs);
    font-family: var(--font-mono);
    font-size: 0.9em;
  }

  :deep(p) {
    margin: var(--space-sm) 0;
    &:first-child { margin-top: 0; }
    &:last-child { margin-bottom: 0; }
  }

  :deep(ul), :deep(ol) {
    padding-left: var(--space-xl);
    margin: var(--space-sm) 0;
  }

  :deep(a) {
    color: var(--color-accent);
    text-decoration: underline;
    text-underline-offset: 2px;
    text-decoration-color: transparent;
    transition: text-decoration-color var(--transition-fast);
    &:hover { text-decoration-color: var(--color-accent); }
  }

  :deep(blockquote) {
    margin: var(--space-sm) 0;
    padding: var(--space-xs) var(--space-md);
    border-left: 2px solid var(--color-accent);
    color: var(--color-text-secondary);
    background: var(--color-accent-subtle);
  }

  :deep(h1), :deep(h2), :deep(h3), :deep(h4) {
    font-family: var(--font-display);
    font-weight: var(--font-semibold);
    line-height: var(--lh-snug);
    margin: var(--space-md) 0 var(--space-sm);
  }
  :deep(h1) { font-size: var(--text-xl); }
  :deep(h2) { font-size: var(--text-lg); }
  :deep(h3) { font-size: var(--text-md); }
  :deep(h4) { font-size: var(--text-base); }

  :deep(table) {
    border-collapse: collapse;
    margin: var(--space-sm) 0;
    th, td {
      border: 1px solid var(--color-border-subtle);
      padding: var(--space-xs) var(--space-sm);
      text-align: left;
    }
    th {
      background: var(--color-bg-hover);
      font-weight: var(--font-semibold);
    }
  }

  :deep(hr) {
    border: 0;
    height: 1px;
    background: var(--color-hairline);
    margin: var(--space-md) 0;
  }
}

.sage-markdown__copy {
  position: absolute;
  padding: 2px 8px;
  font-size: var(--text-xs);
  font-family: var(--font-mono);
  background: var(--color-bg-elevated);
  color: var(--color-text-secondary);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-xs);
  cursor: pointer;
  opacity: 0;
  transition:
    opacity var(--transition-fast),
    color var(--transition-fast);
  z-index: 1;
}

.sage-markdown__content:hover ~ .sage-markdown__copy,
.sage-markdown__copy:hover,
.sage-markdown__copy:focus-visible {
  opacity: 1;
}

/* hover pre 时高亮按钮:用 container :has 选择器 */
.sage-markdown:has(:deep(pre:hover)) .sage-markdown__copy {
  opacity: 1;
}

.sage-markdown__copy--ok {
  color: var(--color-status-success-fg);
  border-color: var(--color-status-success-border);
}
</style>
