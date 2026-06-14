<script setup lang="ts">
import { computed } from 'vue'
import { useMemoryStore } from '@/features/memory/store'
import type { MemoryType } from '@/features/memory/api'

const emit = defineEmits<{
  openDetail: [key: string]
}>()

const memoryStore = useMemoryStore()

const TYPE_OPTIONS: { value: '' | MemoryType; label: string }[] = [
  { value: '', label: '全部类型' },
  { value: 'preference', label: '偏好' },
  { value: 'fact', label: '事实' },
  { value: 'entity', label: '实体' },
  { value: 'event', label: '事件' },
]

const SOURCE_OPTIONS: { value: '' | string; label: string }[] = [
  { value: '', label: '全部来源' },
  { value: 'chat', label: 'Chat' },
  { value: 'mcp', label: 'MCP' },
  { value: 'web', label: 'Web (管理面)' },
]

const TYPE_LABEL: Record<string, string> = {
  preference: '偏好', fact: '事实', entity: '实体', event: '事件',
}

const SOURCE_LABEL: Record<string, string> = {
  chat: 'Chat', mcp: 'MCP', web: 'Web',
}

function onTypeChange(e: Event) {
  const v = (e.target as HTMLSelectElement).value as '' | MemoryType
  memoryStore.setFilter('type', v)
  void memoryStore.loadList()
}
function onSourceChange(e: Event) {
  const v = (e.target as HTMLSelectElement).value
  memoryStore.setFilter('source', v)
  void memoryStore.loadList()
}
function onMinConfChange(e: Event) {
  const v = Number((e.target as HTMLInputElement).value)
  memoryStore.setFilter('min_confidence', v)
  void memoryStore.loadList()
}
function onQueryInput(e: Event) {
  const v = (e.target as HTMLInputElement).value
  // Phase 2.2: search is debounced-less for now (server is fast enough); the
  // semantic query goes straight to ``?query=`` and triggers a re-fetch.
  memoryStore.setFilter('query', v)
  void memoryStore.loadList()
}
function onReset() {
  memoryStore.resetFilters()
  void memoryStore.loadList()
}

function onPageClick(p: number) {
  if (p === memoryStore.page) return
  memoryStore.setPage(p)
  void memoryStore.loadList()
}

const totalPages = computed(() =>
  Math.max(1, Math.ceil(memoryStore.total / memoryStore.pageSize))
)

function fmtDate(iso: string) {
  if (!iso) return '—'
  // ISO may include TZ; just slice the readable part.
  return iso.length >= 16 ? iso.replace('T', ' ').slice(0, 16) : iso
}

function confidencePct(c: number) {
  return `${Math.round((c || 0) * 100)}%`
}

function typeLabel(t: string) {
  return TYPE_LABEL[t] || t
}
function sourceLabel(s: string | null) {
  if (!s) return '—'
  return SOURCE_LABEL[s] || s
}
</script>

<template>
  <div class="memory-list-pane">
    <!-- Filter row -->
    <div class="filter-row">
      <input
        class="filter-input"
        type="text"
        placeholder="🔍 语义搜索记忆内容..."
        :value="memoryStore.filters.query"
        @input="onQueryInput"
      />
      <select :value="memoryStore.filters.type" @change="onTypeChange" class="filter-select">
        <option v-for="o in TYPE_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
      </select>
      <select :value="memoryStore.filters.source" @change="onSourceChange" class="filter-select">
        <option v-for="o in SOURCE_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
      </select>
      <label class="filter-conf">
        <span>置信度 ≥ {{ Math.round(memoryStore.filters.min_confidence * 100) }}%</span>
        <input
          type="range" min="0" max="1" step="0.05"
          :value="memoryStore.filters.min_confidence"
          @input="onMinConfChange"
        />
      </label>
      <button class="reset-btn" @click="onReset">重置</button>
    </div>

    <!-- Table -->
    <div class="table-wrap">
      <table class="memory-table" v-if="!memoryStore.isLoadingList && memoryStore.memories.length > 0">
        <thead>
          <tr>
            <th style="width: 56%">内容</th>
            <th style="width: 8%">类型</th>
            <th style="width: 8%">关键词</th>
            <th style="width: 8%">置信度</th>
            <th style="width: 8%">来源</th>
            <th style="width: 12%">创建时间</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="m in memoryStore.memories"
            :key="m.key"
            class="row"
            @click="emit('openDetail', m.key)"
          >
            <td class="cell-content">
              <span class="content-text">{{ m.content }}</span>
              <span v-if="m.score != null" class="score-badge">{{ m.score.toFixed(2) }}</span>
            </td>
            <td><span class="type-pill" :data-type="m.type">{{ typeLabel(m.type) }}</span></td>
            <td class="cell-kw">{{ m.keyword || '—' }}</td>
            <td class="cell-conf">{{ confidencePct(m.confidence) }}</td>
            <td>{{ sourceLabel(m.source) }}</td>
            <td class="cell-date">{{ fmtDate(m.created_at) }}</td>
          </tr>
        </tbody>
      </table>

      <!-- Loading / empty / error -->
      <div v-else-if="memoryStore.isLoadingList" class="empty-state">
        <p>加载中…</p>
      </div>
      <div v-else-if="memoryStore.listError" class="empty-state err">
        <p>加载失败:{{ memoryStore.listError }}</p>
        <button class="sage-btn-primary" @click="memoryStore.loadList()">重试</button>
      </div>
      <div v-else class="empty-state">
        <p>暂无符合条件的记忆。</p>
        <p class="muted">在 Chat 中说出你的偏好/事实,系统会自动写入这里。</p>
      </div>
    </div>

    <!-- Pagination -->
    <div class="pager" v-if="memoryStore.total > 0">
      <span class="pager-info">
        共 {{ memoryStore.total }} 条 · 第 {{ memoryStore.page }} / {{ totalPages }} 页
      </span>
      <div class="pager-buttons">
        <button
          v-for="p in totalPages" :key="p"
          :class="['page-btn', { active: p === memoryStore.page }]"
          @click="onPageClick(p)"
        >{{ p }}</button>
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.memory-list-pane { display: flex; flex-direction: column; gap: var(--space-md); }

.filter-row {
  display: flex; gap: var(--space-sm); align-items: center; flex-wrap: wrap;
  background: var(--sage-surface); border: 1px solid var(--sage-surface-active);
  padding: var(--space-sm) var(--space-md); border-radius: var(--radius-md);
}
.filter-input {
  flex: 1; min-width: 220px;
  padding: 6px 10px; background: var(--sage-bg);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
  color: var(--sage-text-primary); font-size: var(--text-sm);
}
.filter-select {
  padding: 6px 10px; background: var(--sage-bg);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
  color: var(--sage-text-primary); font-size: var(--text-sm);
}
.filter-conf {
  display: flex; align-items: center; gap: var(--space-xs);
  font-size: var(--text-xs); color: var(--sage-text-tertiary);
  input[type="range"] { width: 110px; }
}
.reset-btn {
  font-size: var(--text-xs); padding: 6px 10px;
  background: transparent; border: 1px solid var(--sage-surface-active);
  color: var(--sage-text-secondary); border-radius: var(--radius-sm); cursor: pointer;
  &:hover { color: var(--sage-text-primary); border-color: var(--sage-accent); }
}

.table-wrap {
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  overflow: hidden;
}
.memory-table { width: 100%; border-collapse: collapse; font-size: var(--text-sm); }
.memory-table th, .memory-table td {
  text-align: left; padding: 10px 12px;
  border-bottom: 1px solid var(--sage-surface-active);
}
.memory-table th {
  background: var(--sage-surface-hover);
  color: var(--sage-text-tertiary); font-weight: var(--font-medium);
  font-size: var(--text-xs); text-transform: uppercase; letter-spacing: 0.5px;
}
.memory-table tbody tr:last-child td { border-bottom: none; }
.row { cursor: pointer; transition: background 0.1s;
  &:hover { background: var(--sage-surface-hover); }
}
.cell-content { display: flex; align-items: center; gap: var(--space-sm); }
.content-text {
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  overflow: hidden; line-height: 1.4; color: var(--sage-text-primary);
}
.score-badge {
  font-size: var(--text-xs); padding: 1px 6px; border-radius: var(--radius-full);
  background: var(--sage-accent); color: white; flex-shrink: 0;
}
.cell-kw { color: var(--sage-accent-light); }
.cell-conf { font-variant-numeric: tabular-nums; }
.cell-date { color: var(--sage-text-tertiary); font-variant-numeric: tabular-nums; font-size: var(--text-xs); }

.type-pill {
  font-size: var(--text-xs); padding: 2px 8px; border-radius: var(--radius-full);
  background: var(--sage-surface-active); color: var(--sage-text-secondary);
  &[data-type="preference"] { background: rgba(139, 92, 246, 0.18); color: #8b5cf6; }
  &[data-type="fact"] { background: rgba(59, 130, 246, 0.18); color: #3b82f6; }
  &[data-type="entity"] { background: rgba(34, 197, 94, 0.18); color: #22c55e; }
  &[data-type="event"] { background: rgba(245, 158, 11, 0.18); color: #f59e0b; }
}

.empty-state {
  padding: var(--space-3xl) var(--space-xl);
  text-align: center; color: var(--sage-text-tertiary);
  p { margin: 0 0 var(--space-xs); }
  p.muted { font-size: var(--text-xs); color: var(--sage-text-muted); }
  &.err { color: var(--sage-error); }
}

.pager {
  display: flex; align-items: center; justify-content: space-between;
  padding: var(--space-sm) 0; font-size: var(--text-xs); color: var(--sage-text-tertiary);
}
.pager-info { font-variant-numeric: tabular-nums; }
.pager-buttons { display: flex; gap: 4px; }
.page-btn {
  min-width: 28px; padding: 4px 8px; font-size: var(--text-xs);
  background: var(--sage-surface); color: var(--sage-text-secondary);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
  cursor: pointer;
  &:hover { color: var(--sage-text-primary); }
  &.active { background: var(--sage-accent); color: white; border-color: var(--sage-accent); }
}
</style>
