<script setup lang="ts">
/**
 * KBSearchPanel — KB 内混合检索的查询 UI。
 *
 * Phase 5 改造:
 *  - 自实现 escape + 高亮 → useMarkdown().highlightText(集中转义 + DOMPurify)
 *  - v-html 警告消除
 *  - 8 色 result-type → Tag variant
 *  - <mark> 高亮色走 status-warning-{bg,fg} 语义 token
 *  - 300ms 防抖保留
 *  - result-section 颜色 token
 */
import { ref, watch } from 'vue'
import { useKnowledgeStore } from '@/features/knowledge/store'
import { useMarkdown } from '@/shared/composables/useMarkdown'
import { snippet as makeSnippet } from '@/shared/utils/format'
import { Tag, Input, EmptyState } from '@/shared/components'

const props = defineProps<{
  kbId: string
}>()

const store = useKnowledgeStore()
const { highlightText } = useMarkdown()
const query = ref('')

let debounceTimer: ReturnType<typeof setTimeout> | null = null
watch(query, (val) => {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    void store.searchInKB(props.kbId, val, 10)
  }, 300)
})

function resultTypeVariant(t: string): 'info' | 'success' | 'accent' | 'neutral' {
  switch (t) {
    case 'vector': return 'info'
    case 'fulltext': return 'success'
    case 'hybrid': return 'accent'
    case 'historical': return 'neutral'
    default: return 'neutral'
  }
}

function resultTypeLabel(t: string): string {
  return ({ vector: '向量', fulltext: '全文', hybrid: '混合', historical: '历史' } as Record<string, string>)[t] ?? t
}
</script>

<template>
  <div class="kb-search">
    <div class="search-bar">
      <span
        class="search-icon"
        aria-hidden="true"
      >🔍</span>
      <Input
        v-model="query"
        type="search"
        inputmode="search"
        placeholder="输入关键词,跨文档检索(支持中英文混合)"
        class="search-input"
        autofocus
      />
      <span
        v-if="store.kbSearching"
        class="search-spinner"
        aria-label="搜索中"
      >⟳</span>
    </div>

    <div
      v-if="store.lastKbSearchQuery"
      class="search-meta"
    >
      <span v-if="store.kbSearching">搜索中...</span>
      <span v-else>共 {{ store.kbSearchResults.length }} 条结果 · query: <code>{{ store.lastKbSearchQuery }}</code></span>
    </div>

    <EmptyState
      v-if="store.kbSearchResults.length === 0 && !store.kbSearching && store.lastKbSearchQuery"
      title="没有匹配的文档块"
    />

    <ul
      v-else
      class="result-list"
    >
      <li
        v-for="hit in store.kbSearchResults"
        :key="hit.chunk_id"
        class="result-item"
      >
        <div class="result-header">
          <Tag
            :variant="resultTypeVariant(hit.search_type)"
            size="sm"
          >
            {{ resultTypeLabel(hit.search_type) }}
          </Tag>
          <span class="result-score">score: <strong class="numeric">{{ hit.score.toFixed(3) }}</strong></span>
          <span
            v-if="hit.page_start"
            class="result-page"
          >第 {{ hit.page_start }} 页</span>
        </div>
        <div
          class="result-content"
          v-html="highlightText(makeSnippet(hit.content, 300), query)"
        />
        <div
          v-if="hit.section_path && hit.section_path.length"
          class="result-section"
        >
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
  padding: 0 var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  height: 36px;
  &:focus-within { border-color: var(--color-border-focus); }
}
.search-icon { color: var(--color-text-tertiary); font-size: 18px; }
.search-input {
  flex: 1; background: transparent; border: none; outline: none;
  color: var(--color-text-primary);
  font-family: inherit;
  &::placeholder { color: var(--color-text-muted); }
}
.search-spinner {
  color: var(--color-accent);
  animation: spin 1s linear infinite;
  display: inline-block;
}
@keyframes spin { to { transform: rotate(360deg); } }

.search-meta {
  font-size: var(--text-xs); color: var(--color-text-tertiary);
  code {
    color: var(--color-accent);
    background: var(--color-bg-hover);
    padding: 1px 4px; border-radius: 3px;
    font-family: var(--font-mono);
  }
}

.result-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: var(--space-sm); }
.result-item {
  padding: var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  transition: border-color var(--transition-fast);
  &:hover { border-color: var(--color-accent); }
}
.result-header {
  display: flex; align-items: center; gap: var(--space-md);
  margin-bottom: var(--space-sm);
  font-size: var(--text-xs); color: var(--color-text-tertiary);
}
.result-score strong { color: var(--color-text-primary); }
.result-page { color: var(--color-text-secondary); }

.result-content {
  font-size: var(--text-sm); color: var(--color-text-primary);
  line-height: var(--lh-base);
  :deep(mark) {
    background: var(--color-status-warning-bg);
    color: var(--color-status-warning-fg);
    padding: 0 2px;
    border-radius: 2px;
  }
}
.result-section {
  margin-top: var(--space-xs);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}
</style>
