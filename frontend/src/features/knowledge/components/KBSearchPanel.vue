<script setup lang="ts">
import { ref, watch } from 'vue'
import { useKnowledgeStore } from '@/features/knowledge/store'

const props = defineProps<{
  kbId: string
}>()

const store = useKnowledgeStore()
const query = ref('')

let debounceTimer: ReturnType<typeof setTimeout> | null = null
watch(query, (val) => {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    store.searchInKB(props.kbId, val, 10)
  }, 300)
})

function highlight(text: string, q: string): string {
  if (!q.trim()) return escapeHtml(text)
  const escaped = escapeHtml(text)
  const re = new RegExp(escapeRegex(q), 'gi')
  return escaped.replace(re, m => `<mark>${m}</mark>`)
}
function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]!))
}
function escapeRegex(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function snippet(text: string, len = 200): string {
  if (text.length <= len) return text
  return text.slice(0, len) + '…'
}
</script>

<template>
  <div class="kb-search">
    <div class="search-bar">
      <span class="search-icon">🔍</span>
      <input
        v-model="query"
        type="search"
        placeholder="输入关键词,跨文档检索(支持中英文混合)"
        class="search-input"
        autofocus
      />
      <span v-if="store.kbSearching" class="search-spinner">⟳</span>
    </div>

    <div class="search-meta" v-if="store.lastKbSearchQuery">
      <span v-if="store.kbSearching">搜索中...</span>
      <span v-else>共 {{ store.kbSearchResults.length }} 条结果 · query: <code>{{ store.lastKbSearchQuery }}</code></span>
    </div>

    <div v-if="store.kbSearchResults.length === 0 && !store.kbSearching && store.lastKbSearchQuery" class="empty">
      没有匹配的文档块
    </div>

    <ul v-else class="result-list">
      <li v-for="hit in store.kbSearchResults" :key="hit.chunk_id" class="result-item">
        <div class="result-header">
          <span class="result-type" :class="`type-${hit.search_type}`">{{ hit.search_type }}</span>
          <span class="result-score">score: <strong>{{ hit.score.toFixed(3) }}</strong></span>
          <span v-if="hit.page_start" class="result-page">第 {{ hit.page_start }} 页</span>
        </div>
        <div class="result-content" v-html="highlight(snippet(hit.content, 300), query)" />
        <div v-if="hit.section_path && hit.section_path.length" class="result-section">
          {{ hit.section_path.join(' › ') }}
        </div>
      </li>
    </ul>
  </div>
</template>

<style lang="scss" scoped>
.kb-search { display: flex; flex-direction: column; gap: var(--space-md); }

.search-bar {
  display: flex; align-items: center; gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  &:focus-within { border-color: var(--sage-accent); }
}
.search-icon { color: var(--sage-text-tertiary); font-size: 18px; }
.search-input {
  flex: 1; background: transparent; border: none; outline: none;
  color: var(--sage-text-primary); font-size: var(--text-base);
  &::placeholder { color: var(--sage-text-muted); }
}
.search-spinner {
  color: var(--sage-accent-light);
  animation: spin 1s linear infinite;
  display: inline-block;
}
@keyframes spin { to { transform: rotate(360deg); } }

.search-meta {
  font-size: var(--text-xs); color: var(--sage-text-tertiary);
  code { color: var(--sage-accent-light); background: var(--sage-surface-hover); padding: 1px 4px; border-radius: 3px; }
}

.empty {
  padding: var(--space-xl);
  text-align: center;
  color: var(--sage-text-tertiary);
  font-size: var(--text-sm);
}

.result-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: var(--space-sm); }
.result-item {
  padding: var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  transition: border-color var(--transition-fast);
  &:hover { border-color: var(--sage-accent); }
}
.result-header {
  display: flex; align-items: center; gap: var(--space-md);
  margin-bottom: var(--space-sm);
  font-size: var(--text-xs); color: var(--sage-text-tertiary);
}
.result-type {
  padding: 1px 6px; border-radius: var(--radius-sm);
  background: var(--sage-surface-hover);
  &.type-vector { color: #3b82f6; }
  &.type-fulltext { color: #22c55e; }
  &.type-hybrid { color: var(--sage-accent-light); }
  &.type-historical { color: var(--sage-text-tertiary); }
}
.result-score strong { color: var(--sage-text-primary); font-variant-numeric: tabular-nums; }
.result-page { color: var(--sage-text-secondary); }

.result-content {
  font-size: var(--text-sm); color: var(--sage-text-primary);
  line-height: 1.6;
  :deep(mark) {
    background: rgba(245, 158, 11, 0.25);
    color: #f59e0b;
    padding: 0 2px;
    border-radius: 2px;
  }
}
.result-section {
  margin-top: var(--space-xs);
  font-size: var(--text-xs);
  color: var(--sage-text-muted);
}
</style>