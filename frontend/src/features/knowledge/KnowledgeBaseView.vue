<script setup lang="ts">
/**
 * KnowledgeBaseView — 知识库列表页(KB 卡 / 表格切换 + 统计 + 过滤 + 检索)。
 *
 * Phase 5 改造:
 *  - inject<any>('modal'|'toast') → useModal / useToast 类型化 facade
 *  - sage-btn-primary → Button
 *  - 工作空间 / 归档 / 排序 select → Select 原语
 *  - humanBytes 抽到 shared/utils/format(沿用 P4 建的)
 *  - "全部 / 处理中 / 就绪 / 失败" 状态 stats 用语义色 token(去 #f59e0b 硬编码)
 *  - view-toggle(卡片/表格)用 Button variant=secondary + aria-pressed
 *  - (e: any) → 真实 Event
 *  - 8+ 处空态 → EmptyState
 *  - getApiErrorMessage 统一错误归一
 *  - 720px 媒体查询 → SCSS @media query(token-friendly)
 */
import { ref, onMounted, onUnmounted, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useKnowledgeStore, type KnowledgeBase } from '@/features/knowledge/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import { Button, Select, EmptyState } from '@/shared/components'
import type { SelectOption } from '@/shared/components'
import { humanBytes } from '@/shared/utils/format'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'
import KBCard from '@/features/knowledge/components/KBCard.vue'
import KBTable from '@/features/knowledge/components/KBTable.vue'

const knowledgeStore = useKnowledgeStore()
const workspaceStore = useWorkspaceStore()
const modal = useModal()
const toast = useToast()
const router = useRouter()

const searchInput = ref<HTMLInputElement>()

onMounted(async () => {
  await workspaceStore.fetchWorkspaces()
  if (workspaceStore.currentWorkspace) {
    await knowledgeStore.fetchKBs(workspaceStore.currentWorkspace.id)
  }
})

onUnmounted(() => {
  knowledgeStore.stopStatusPolling()
})

async function switchWorkspace(id: string) {
  workspaceStore.setCurrentWorkspace(id)
  await knowledgeStore.fetchKBs(id)
}

const WS_OPTIONS = computed<SelectOption[]>(() =>
  workspaceStore.workspaces.map(ws => ({
    value: ws.id,
    label: `${ws.name} (${ws.role})`,
  }))
)

const ARCHIVE_OPTIONS: SelectOption[] = [
  { value: 'active', label: '活跃' },
  { value: 'archived', label: '已归档' },
  { value: 'all', label: '全部' },
]

const SORT_OPTIONS: SelectOption[] = [
  { value: 'updated', label: '最近更新' },
  { value: 'name', label: '名称' },
  { value: 'docs', label: '文档数' },
]

async function openCreateModal() {
  const result = await modal.form({
    title: '创建知识库',
    fields: [
      { name: 'name', label: '名称', type: 'text', placeholder: '如:产品手册', required: true },
      { name: 'description', label: '描述', type: 'textarea', placeholder: '可选,简要说明这个 KB 用途' },
    ],
  })
  if (!result || !result.name?.trim()) return
  if (!workspaceStore.currentWorkspace) return
  try {
    const kb = await knowledgeStore.createKnowledgeBase(
      workspaceStore.currentWorkspace.id,
      result.name.trim(),
      result.description?.trim() || ''
    )
    toast.success('知识库已创建')
    if (kb?.id) router.push(`/knowledge/${kb.id}`)
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '创建失败'))
  }
}

async function newWorkspace() {
  try {
    await workspaceStore.createWorkspace('新工作空间', `ws-${Date.now()}`)
    toast.success('已创建')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e))
  }
}

async function onEdit(kb: KnowledgeBase) {
  const result = await modal.form({
    title: '编辑知识库',
    fields: [
      { name: 'name', label: '名称', type: 'text', required: true, value: kb.name },
      { name: 'description', label: '描述', type: 'textarea', value: kb.description || '' },
    ],
  })
  if (!result || !result.name?.trim()) return
  try {
    await knowledgeStore.updateKnowledgeBase(kb.id, {
      name: result.name.trim(),
      description: result.description?.trim() || '',
    })
    toast.success('已更新')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '更新失败'))
  }
}

async function onArchive(kb: KnowledgeBase) {
  const ok = await modal.confirm(
    `确定归档「${kb.name}」吗?归档后默认列表不显示,但可从「归档」筛选恢复。`,
    '归档知识库'
  )
  if (!ok) return
  try {
    await knowledgeStore.archiveKnowledgeBase(kb.id)
    toast.success('已归档')
    if (knowledgeStore.kbArchivedFilter === 'active' && workspaceStore.currentWorkspace) {
      await knowledgeStore.fetchKBs(workspaceStore.currentWorkspace.id)
    }
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '归档失败'))
  }
}

async function onUnarchive(kb: KnowledgeBase) {
  try {
    await knowledgeStore.unarchiveKnowledgeBase(kb.id)
    toast.success('已恢复')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '恢复失败'))
  }
}

async function onDelete(kb: KnowledgeBase) {
  const ok = await modal.confirm(
    `确定删除「${kb.name}」吗?该操作会一并删除其所有文档与分块,且不可撤销。`,
    '删除知识库',
    { okLabel: '我已了解,删除', danger: true }
  )
  if (!ok) return
  try {
    await knowledgeStore.deleteKnowledgeBase(kb.id)
    toast.success('已删除')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '删除失败'))
  }
}

function handleGlobalKey(e: KeyboardEvent) {
  const meta = e.metaKey || e.ctrlKey
  if (meta && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    searchInput.value?.focus()
  }
}
onMounted(() => window.addEventListener('keydown', handleGlobalKey))
onUnmounted(() => window.removeEventListener('keydown', handleGlobalKey))

const canCreateHere = computed(() => knowledgeStore.kbArchivedFilter !== 'archived')

function onArchiveFilterChange(v: string | number) {
  void knowledgeStore.setArchivedFilter(
    v as 'active' | 'archived' | 'all',
    workspaceStore.currentWorkspace?.id ?? null
  )
}
</script>

<template>
  <div class="kb-view">
    <!-- Top bar -->
    <div class="kb-header">
      <div class="title-area">
        <h2 class="kb-title">
          知识库
        </h2>
        <p class="subtitle">
          {{ knowledgeStore.knowledgeBases.length }} 个知识库 ·
          {{ knowledgeStore.kbStats.docCount }} 个文档
        </p>
      </div>
      <div class="header-actions">
        <Button
          variant="primary"
          size="md"
          :disabled="!canCreateHere"
          :title="canCreateHere ? '' : '归档视图下不可新建'"
          @click="openCreateModal"
        >
          + 新建知识库
        </Button>
      </div>
    </div>

    <!-- Workspace selector -->
    <div
      v-if="workspaceStore.workspaces.length > 0"
      class="workspace-bar"
    >
      <label class="ws-label">工作空间</label>
      <Select
        :model-value="workspaceStore.currentWorkspace?.id || ''"
        :options="WS_OPTIONS"
        @update:model-value="(v) => switchWorkspace(String(v))"
      />
      <Button
        variant="ghost"
        size="sm"
        title="新建工作空间"
        aria-label="新建工作空间"
        @click="newWorkspace"
      >
        +
      </Button>
    </div>

    <!-- Stats strip -->
    <div class="stats-strip">
      <div class="stat-cell">
        <div class="stat-num numeric">
          {{ knowledgeStore.kbStats.kbCount }}
        </div>
        <div class="stat-label">
          知识库
        </div>
      </div>
      <div class="stat-cell">
        <div class="stat-num numeric">
          {{ knowledgeStore.kbStats.docCount }}
        </div>
        <div class="stat-label">
          文档
        </div>
      </div>
      <div
        class="stat-cell"
        :class="{ warn: knowledgeStore.kbStats.processingCount > 0 }"
      >
        <div class="stat-num numeric">
          {{ knowledgeStore.kbStats.processingCount }}
        </div>
        <div class="stat-label">
          处理中
        </div>
      </div>
      <div
        class="stat-cell"
        :class="{ err: knowledgeStore.kbStats.failedCount > 0 }"
      >
        <div class="stat-num numeric">
          {{ knowledgeStore.kbStats.failedCount }}
        </div>
        <div class="stat-label">
          失败
        </div>
      </div>
      <div class="stat-cell">
        <div class="stat-num numeric">
          {{ humanBytes(knowledgeStore.kbStats.totalSizeBytes) }}
        </div>
        <div class="stat-label">
          总大小
        </div>
      </div>
    </div>

    <!-- Filter row -->
    <div class="filter-row">
      <div class="search-bar">
        <span
          class="search-icon"
          aria-hidden="true"
        >🔍</span>
        <input
          ref="searchInput"
          v-model="knowledgeStore.kbSearchQuery"
          type="search"
          placeholder="搜索知识库名称…"
          class="search-input"
          aria-label="搜索知识库"
        >
        <button
          v-if="knowledgeStore.kbSearchQuery"
          type="button"
          class="search-clear"
          aria-label="清空搜索"
          @click="knowledgeStore.kbSearchQuery = ''"
        >
          ×
        </button>
      </div>

      <div class="filter-group">
        <label class="filter-label">归档</label>
        <Select
          :model-value="knowledgeStore.kbArchivedFilter"
          :options="ARCHIVE_OPTIONS"
          size="sm"
          @update:model-value="onArchiveFilterChange"
        />
      </div>

      <div class="filter-group">
        <label class="filter-label">排序</label>
        <Select
          v-model="knowledgeStore.kbSortBy"
          :options="SORT_OPTIONS"
          size="sm"
        />
      </div>

      <div
        class="view-toggle"
        role="group"
        aria-label="视图切换"
      >
        <Button
          variant="secondary"
          size="sm"
          :aria-pressed="knowledgeStore.kbViewMode === 'cards'"
          :class="{ 'is-active': knowledgeStore.kbViewMode === 'cards' }"
          title="卡片视图"
          aria-label="卡片视图"
          @click="knowledgeStore.setViewMode('cards')"
        >
          ▦
        </Button>
        <Button
          variant="secondary"
          size="sm"
          :aria-pressed="knowledgeStore.kbViewMode === 'table'"
          :class="{ 'is-active': knowledgeStore.kbViewMode === 'table' }"
          title="表格视图"
          aria-label="表格视图"
          @click="knowledgeStore.setViewMode('table')"
        >
          ☰
        </Button>
      </div>
    </div>

    <!-- Empty states -->
    <EmptyState
      v-if="knowledgeStore.knowledgeBases.length === 0 && !knowledgeStore.isLoading"
      title="还没有知识库"
      description="创建第一个知识库,开始向量化你的文档"
    >
      <template #icon>
        <span
          class="kb-view__empty-icon"
          aria-hidden="true"
        >📚</span>
      </template>
      <Button
        variant="primary"
        size="md"
        @click="openCreateModal"
      >
        + 新建知识库
      </Button>
    </EmptyState>

    <EmptyState
      v-else-if="knowledgeStore.filteredKnowledgeBases.length === 0"
      :title="
        knowledgeStore.kbSearchQuery
          ? `没有匹配「${knowledgeStore.kbSearchQuery}」的知识库`
          : knowledgeStore.kbArchivedFilter === 'archived'
            ? '当前工作空间没有已归档的知识库'
            : '当前筛选下没有知识库'
      "
    >
      <template #icon>
        <span
          class="kb-view__empty-icon"
          aria-hidden="true"
        >🔍</span>
      </template>
    </EmptyState>

    <!-- Cards / Table toggle -->
    <div
      v-else-if="knowledgeStore.kbViewMode === 'cards'"
      class="kb-grid"
    >
      <KBCard
        v-for="kb in knowledgeStore.filteredKnowledgeBases"
        :key="kb.id"
        :kb="kb"
        @edit="onEdit"
        @archive="onArchive"
        @unarchive="onUnarchive"
        @delete="onDelete"
      />
    </div>

    <KBTable
      v-else
      :kbs="knowledgeStore.filteredKnowledgeBases"
      @edit="onEdit"
      @archive="onArchive"
      @unarchive="onUnarchive"
      @delete="onDelete"
    />
  </div>
</template>

<style lang="scss" scoped>
.kb-view { max-width: 1100px; margin: 0 auto; }

.kb-header {
  display: flex; justify-content: space-between; align-items: flex-end;
  margin-bottom: var(--space-xl);
}
.title-area { }
.kb-title { margin: 0; font-family: var(--font-display); font-size: var(--text-2xl); color: var(--color-text-heading); }
.subtitle { margin: 4px 0 0; font-size: var(--text-sm); color: var(--color-text-tertiary); }
.header-actions { display: flex; gap: var(--space-sm); }

.workspace-bar {
  display: flex; align-items: center; gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-md);
}
.ws-label { font-size: var(--text-xs); color: var(--color-text-tertiary); white-space: nowrap; }

/* StatsStrip */
.stats-strip {
  display: grid; grid-template-columns: repeat(5, 1fr);
  gap: var(--space-md);
  padding: var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-md);
}
.stat-cell { text-align: center; padding: var(--space-sm) 0; }
.stat-num {
  font-family: var(--font-display);
  font-size: var(--text-2xl);
  font-weight: var(--font-bold);
  color: var(--color-accent);
  line-height: var(--lh-tight);
}
.stat-cell.warn .stat-num { color: var(--color-status-warning-fg); }
.stat-cell.err .stat-num { color: var(--color-status-error-fg); }
.stat-label { font-size: var(--text-xs); color: var(--color-text-tertiary); margin-top: 4px; }

/* FilterRow */
.filter-row {
  display: flex; align-items: center; gap: var(--space-sm);
  margin-bottom: var(--space-lg);
  flex-wrap: wrap;
}
.search-bar {
  display: flex; align-items: center; gap: var(--space-sm);
  flex: 1; min-width: 200px;
  padding: 0 var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  height: 36px;
  &:focus-within { border-color: var(--color-border-focus); }
}
.search-icon { color: var(--color-text-tertiary); }
.search-input {
  flex: 1; background: transparent; border: none; outline: none;
  color: var(--color-text-primary); font-size: var(--text-sm);
  font-family: inherit;
  &::placeholder { color: var(--color-text-muted); }
}
.search-clear {
  appearance: none; background: transparent; border: none;
  color: var(--color-text-tertiary); cursor: pointer;
  font-size: 18px; padding: 0 4px; line-height: 1;
  &:hover { color: var(--color-status-error-fg); }
}
.filter-group { display: flex; align-items: center; gap: 6px; }
.filter-label { font-size: var(--text-xs); color: var(--color-text-tertiary); white-space: nowrap; }

.view-toggle {
  display: inline-flex; gap: 2px;
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  padding: 2px;
  :deep(.sage-button.is-active) {
    background: var(--color-accent-subtle);
    color: var(--color-accent);
    border-color: var(--color-accent-200);
  }
}

.kb-view__empty-icon {
  font-size: 48px;
  opacity: 0.7;
  display: inline-block;
}

.kb-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: var(--space-md);
}

@media (max-width: 720px) {
  .stats-strip { grid-template-columns: repeat(2, 1fr); }
  .filter-row { gap: var(--space-xs); }
  .search-bar { flex: 1 1 100%; }
}
</style>
