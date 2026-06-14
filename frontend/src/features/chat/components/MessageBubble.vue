<script setup lang="ts">
import { computed, ref, nextTick, watch } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import hljs from 'highlight.js'
import type { Message } from '@/features/chat/store'

const props = defineProps<{
  message: Message
}>()

const emit = defineEmits<{
  delete: [id: string]
  retry: [id: string]
  'image-click': [url: string]
}>()

const contentRef = ref<HTMLElement>()

const renderer = new marked.Renderer()
renderer.code = ({ text, lang }) => {
  const highlighted = lang && hljs.getLanguage(lang)
    ? hljs.highlight(text, { language: lang }).value
    : hljs.highlightAuto(text).value
  return `<pre><code class="hljs${lang ? ` language-${lang}` : ''}">${highlighted}</code></pre>`
}
marked.setOptions({ renderer, breaks: true })

const renderedContent = computed(() => {
  if (props.message.role === 'user') return ''
  const html = marked.parse(props.message.content) as string
  return DOMPurify.sanitize(html, {
    ALLOWED_TAGS: ['p', 'br', 'strong', 'em', 'u', 'code', 'pre', 'a', 'img', 'ul', 'ol', 'li', 'blockquote', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'hr', 'div', 'span'],
    ALLOWED_ATTR: ['href', 'src', 'alt', 'title', 'class', 'target']
  })
})

const isUser = computed(() => props.message.role === 'user')
const isError = computed(() => props.message.content.startsWith('[错误]') || props.message.content.startsWith('Error:'))

// Add copy buttons after render
watch(renderedContent, async () => {
  await nextTick()
  addCopyButtons()
})

function addCopyButtons() {
  if (!contentRef.value) return
  contentRef.value.querySelectorAll('pre').forEach(pre => {
    if (pre.querySelector('.sage-copy-btn')) return
    const btn = document.createElement('button')
    btn.className = 'sage-copy-btn'
    btn.textContent = '复制'
    btn.addEventListener('click', async () => {
      const code = pre.querySelector('code')?.textContent || pre.textContent
      try {
        await navigator.clipboard.writeText(code || '')
        btn.textContent = '已复制!'
        btn.classList.add('sage-copy-btn--copied')
        setTimeout(() => { btn.textContent = '复制'; btn.classList.remove('sage-copy-btn--copied') }, 2000)
      } catch { btn.textContent = '失败'; setTimeout(() => btn.textContent = '复制', 2000) }
    })
    pre.style.position = 'relative'
    pre.appendChild(btn)
  })
}

function toggleCitation(index: number) {
  const el = document.querySelector(`.citation-content[data-index="${index}"]`)
  if (!el) return
  const isExpanded = el.getAttribute('data-expanded') === 'true'
  if (isExpanded) {
    el.textContent = (el.getAttribute('data-original') || '').substring(0, 200) + '...'
    el.setAttribute('data-expanded', 'false')
  } else {
    el.setAttribute('data-original', el.getAttribute('data-original') || el.textContent || '')
    el.textContent = el.getAttribute('data-original')
    el.setAttribute('data-expanded', 'true')
  }
}

function formatTime(t?: string) {
  if (!t) return ''
  const d = new Date(t)
  if (isNaN(d.getTime())) return ''
  return d.toLocaleTimeString()
}
</script>

<template>
  <div class="message-row" :class="[`message-${message.role}`, { 'message-error': isError }]">
    <div v-if="!isUser" class="message-avatar">
      <span class="avatar-emoji">🧙‍♂️</span>
    </div>
    <div class="message-body">
      <div v-if="isUser" class="message-content user-content">{{ message.content }}</div>
      <div v-else ref="contentRef" class="message-content assistant-content" v-html="renderedContent" />

      <!-- Image attachments -->
      <div v-if="message.images?.length" class="message-images">
        <img v-for="(img, idx) in message.images" :key="idx" :src="img" class="message-image" @click="emit('image-click', img)" />
      </div>

      <!-- Citations -->
      <div v-if="message.citations?.length" class="message-citations">
        <div class="citations-header">
          <span class="citations-title">检索来源</span>
          <span class="citations-count">{{ message.citations.length }} 条</span>
        </div>
        <div class="citations-list">
          <div v-for="(c, idx) in message.citations" :key="idx" class="citation-item">
            <div class="citation-header">
              <span class="citation-number">{{ idx + 1 }}</span>
              <span class="citation-source">{{ c.source || '未知文件' }}</span>
              <span v-if="c.page_start" class="citation-page">第 {{ c.page_start }}{{ c.page_end && c.page_end !== c.page_start ? `–${c.page_end}` : '' }} 页</span>
              <span v-if="c.score != null" class="citation-score">{{ (c.score * 100).toFixed(1) }}%</span>
            </div>
            <div
              class="citation-content"
              :data-index="idx"
              data-expanded="false"
              :data-original="c.content"
            >{{ (c.content || '').substring(0, 200) }}{{ c.content?.length > 200 ? '...' : '' }}</div>
            <button v-if="c.content?.length > 200" class="citation-expand" @click="toggleCitation(idx)">展开更多</button>
          </div>
        </div>
      </div>

      <!-- Message actions -->
      <div class="message-actions">
        <span class="message-time">{{ formatTime(message.createdAt) }}</span>
        <button class="message-action-btn" @click="emit('delete', message.id)">删除</button>
        <button v-if="isError" class="message-action-btn retry-btn" @click="emit('retry', message.id)">重试</button>
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.message-row {
  display: flex; gap: var(--space-md);
  padding: var(--space-sm) var(--space-lg);
  margin-bottom: var(--space-xs);

  // 用户消息靠右
  &.message-user {
    flex-direction: row-reverse;
    .message-content { background: var(--sage-accent); color: #fff; }
  }
  // 助手消息靠左
  &.message-assistant {
    .message-content { background: var(--sage-assistant-msg); border: 1px solid var(--sage-assistant-msg-border); }
  }
  &.message-error {
    .message-content { border-color: var(--sage-error); }
  }
}

.message-avatar {
  flex-shrink: 0;
  width: 32px; height: 32px;
  display: flex; align-items: center; justify-content: center;
  font-size: 18px;
  margin-top: 2px;
}

.message-body {
  display: flex; flex-direction: column;
  max-width: 72%; min-width: 0;
}

.message-content {
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-lg);
  font-size: var(--text-base);
  line-height: 1.6;
  word-wrap: break-word;
  overflow-wrap: break-word;
}

.assistant-content {
  :deep(pre) {
    margin: var(--space-sm) 0;
    border-radius: var(--radius-md);
    overflow-x: auto;
    position: relative;
    code {
      display: block;
      padding: var(--space-md);
      background: var(--sage-code-bg);
      border-radius: var(--radius-md);
      font-family: var(--font-mono);
      font-size: var(--text-sm);
    }
  }
  :deep(code:not(pre code)) {
    padding: 2px 6px;
    background: var(--sage-code-bg);
    border-radius: 4px;
    font-family: var(--font-mono);
    font-size: 0.9em;
  }
  :deep(p) { margin: var(--space-sm) 0; &:first-child { margin-top: 0; } &:last-child { margin-bottom: 0; } }
  :deep(ul), :deep(ol) { padding-left: var(--space-xl); margin: var(--space-sm) 0; }
  :deep(a) { color: var(--sage-accent-light); }
}

// Copy button
:deep(.sage-copy-btn) {
  position: absolute;
  top: 8px; right: 8px;
  padding: 4px 10px;
  font-size: 12px;
  background: var(--sage-surface-active);
  color: var(--sage-text-secondary);
  border-radius: 4px;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.2s;
}
:deep(.sage-copy-btn:hover) { background: var(--sage-surface-hover); }
:deep(.sage-copy-btn--copied) { color: var(--sage-success); }
:deep(pre:hover .sage-copy-btn) { opacity: 1; }

.message-images {
  display: flex; gap: var(--space-sm); flex-wrap: wrap;
  margin-top: var(--space-sm);
}
.message-image {
  max-width: 200px; border-radius: var(--radius-md); cursor: pointer;
  &:hover { opacity: 0.9; }
}

// Citations
.message-citations {
  margin-top: var(--space-sm);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  overflow: hidden;
}
.citations-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: var(--space-sm) var(--space-md);
  background: var(--sage-surface-hover);
  font-size: var(--text-sm);
}
.citations-title { font-weight: var(--font-medium); }
.citations-count { color: var(--sage-text-tertiary); font-size: var(--text-xs); }
.citations-list { padding: var(--space-sm); }
.citation-item {
  padding: var(--space-sm);
  border-bottom: 1px solid var(--sage-surface-active);
  &:last-child { border-bottom: none; }
}
.citation-header {
  display: flex; align-items: center; gap: var(--space-sm);
  margin-bottom: 4px;
}
.citation-number {
  background: var(--sage-accent);
  color: white;
  width: 20px; height: 20px;
  border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  font-size: 11px; font-weight: var(--font-semibold);
}
.citation-source { font-size: var(--text-sm); font-weight: var(--font-medium); }
.citation-page { font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.citation-score { font-size: var(--text-xs); color: var(--sage-accent-light); margin-left: auto; }
.citation-content { font-size: var(--text-xs); color: var(--sage-text-secondary); line-height: 1.5; }
.citation-expand {
  font-size: var(--text-xs); color: var(--sage-accent-light); cursor: pointer;
  padding: 2px 0; margin-top: 2px;
  &:hover { text-decoration: underline; }
}

// Message actions
.message-actions {
  display: flex; gap: var(--space-sm); align-items: center;
  margin-top: var(--space-xs);
  font-size: var(--text-xs);
}
.message-time { color: var(--sage-text-muted); }
.message-action-btn {
  color: var(--sage-text-muted); cursor: pointer;
  &:hover { color: var(--sage-error); }
}
.retry-btn { color: var(--sage-accent-light); &:hover { color: var(--sage-accent); } }
</style>