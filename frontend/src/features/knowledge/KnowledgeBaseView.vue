<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed, inject } from 'vue'
import { useRouter } from 'vue-router'
import { useKnowledgeStore, type KnowledgeBase } from '@/features/knowledge/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import KBCard from '@/features/knowledge/components/KBCard.vue'
import KBTable from '@/features/knowledge/components/KBTable.vue'

const knowledgeStore = useKnowledgeStore()
const workspaceStore = useWorkspaceStore()
const modalRef = inject<any>('modal')
const toastRef = inject<any>('toast')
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

async function openCreateModal() {
  const result = await modalRef?.value?.form({
    title: '创建知识库',
    fields: [
      { name: 'name', label: '名称', type: 'text', placeholder: '如:产品手册', required: true },
      { name: 'description', label: '描述', type: 'textarea', placeholder: '可选,简要说明这个 KB 用途' }
    ]
  })
  if (!result || !result.name?.trim()) return
  if (!workspaceStore.currentWorkspace) return
  try {
    const kb = await knowledgeStore.createKnowledgeBase(
      workspaceStore.currentWorkspace.id,
      result.name.trim(),
      result.description?.trim() || ''
    )
    toastRef?.value?.success('知识库已创建')
    if (kb?.id) router.push(`/knowledge/${kb.id}`)
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '创建失败')
  }
}

function newWorkspace() {
  workspaceStore.createWorkspace('新工作空间', `ws-${Date.now()}`)
    .then(() => toastRef?.value?.success('已创建'))
    .catch((e: any) => toastRef?.value?.error(e?.message))
}

// Phase 1 #1: KB action menu 共享 — 卡片和表格都触发同一组 handler
async function onEdit(kb: KnowledgeBase) {
  const result = await modalRef?.value?.form({
    title: '编辑知识库',
    fields: [
      { name: 'name', label: '名称', type: 'text', required: true, value: kb.name },
      { name: 'description', label: '描述', type: 'textarea', value: kb.description || '' }
    ]
  })
  if (!result || !result.name?.trim()) return
  try {
    await knowledgeStore.updateKnowledgeBase(kb.id, {
      name: result.name.trim(),
      description: result.description?.trim() || ''
    })
    toastRef?.value?.success('已更新')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '更新失败')
  }
}

async function onArchive(kb: KnowledgeBase) {
  const ok = await modalRef?.value?.confirm(
    `确定归档「${kb.name}」吗?归档后默认列表不显示,但可从「归档」筛选恢复。`,
    '归档知识库'
  )
  if (!ok) return
  try {
    await knowledgeStore.archiveKnowledgeBase(kb.id)
    toastRef?.value?.success('已归档')
    // 当前若还是 'active' 视图,该 KB 应当从视图消失 — 重拉一次
    if (knowledgeStore.kbArchivedFilter === 'active' && workspaceStore.currentWorkspace) {
      await knowledgeStore.fetchKBs(workspaceStore.currentWorkspace.id)
    }
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '归档失败')
  }
}

async function onUnarchive(kb: KnowledgeBase) {
  try {
    await knowledgeStore.unarchiveKnowledgeBase(kb.id)
    toastRef?.value?.success('已恢复')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '恢复失败')
  }
}

async function onDelete(kb: KnowledgeBase) {
  // 二次确认:输入名称(轻量) + 模态确认
  const ok = await modalRef?.value?.confirm(
    `确定删除「${kb.name}」吗?该操作会一并删除其所有文档与分块,且不可撤销。`,
    '删除知识库',
    { okLabel: '我已了解,删除', danger: true }
  )
  if (!ok) return
  try {
    await knowledgeStore.deleteKnowledgeBase(kb.id)
    toastRef?.value?.success('已删除')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '删除失败')
  }
}

function humanBytes(b: number): string {
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  if (b < 1024 * 1024 * 1024) return `${(b / 1024 / 1024).toFixed(1)} MB`
  return `${(b / 1024 / 1024 / 1024).toFixed(2)} GB`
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

// 已归档视图上,新建按钮要弱化(避免误建)。toolbar 仍然显示但 toast 提示。
const canCreateHere = computed(() => knowledgeStore.kbArchivedFilter !== 'archived')
</script>

<template>
  <div class="kb-view">
    <!-- Top bar -->
    <div class="kb-header">
      <div class="title-area">
        <h2>知识库</h2>
        <p class="subtitle">
          {{ knowledgeStore.knowledgeBases.length }} 个知识库 ·
          {{ knowledgeStore.kbStats.docCount }} 个文档
        </p>
      </div>
      <div class="header-actions">
        <button class="sage-btn-primary" :disabled="!canCreateHere"
                :title="canCreateHere ? '' : '归档视图下不可新建'"
                @click="openCreateModal">+ 新建知识库</button>
      </div>
    </div>

    <!-- Workspace selector -->
    <div v-if="workspaceStore.workspaces.length > 0" class="workspace-bar">
      <label class="ws-label">工作空间</label>
      <select
        class="ws-select"
        :value="workspaceStore.currentWorkspace?.id || ''"
        @change="(e: any) => switchWorkspace(e.target.value)"
      >
        <option v-for="ws in workspaceStore.workspaces" :key="ws.id" :value="ws.id">
          {{ ws.name }} ({{ ws.role }})
        </option>
      </select>
      <button class="ws-add" @click="newWorkspace" title="新建工作空间">+</button>
    </div>

    <!-- StatsStrip — Phase 1 #1 新增,基于 kbStats 聚合 -->
    <div class="stats-strip">
      <div class="stat-cell">
        <div class="stat-num">{{ knowledgeStore.kbStats.kbCount }}</div>
        <div class="stat-label">知识库</div>
      </div>
      <div class="stat-cell">
        <div class="stat-num">{{ knowledgeStore.kbStats.docCount }}</div>
        <div class="stat-label">文档</div>
      </div>
      <div class="stat-cell" :class="{ warn: knowledgeStore.kbStats.processingCount > 0 }">
        <div class="stat-num">{{ knowledgeStore.kbStats.processingCount }}</div>
        <div class="stat-label">处理中</div>
      </div>
      <div class="stat-cell" :class="{ err: knowledgeStore.kbStats.failedCount > 0 }">
        <div class="stat-num">{{ knowledgeStore.kbStats.failedCount }}</div>
        <div class="stat-label">失败</div>
      </div>
      <div class="stat-cell">
        <div class="stat-num">{{ humanBytes(knowledgeStore.kbStats.totalSizeBytes) }}</div>
        <div class="stat-label">总大小</div>
      </div>
    </div>

    <!-- FilterRow:搜索 + 归档 + 视图切换 + 排序 -->
    <div class="filter-row">
      <div class="search-bar">
        <span class="search-icon">🔍</span>
        <input
          ref="searchInput"
          v-model="knowledgeStore.kbSearchQuery"
          type="search"
          placeholder="搜索知识库名称…"
          class="search-input"
        />
        <span v-if="knowledgeStore.kbSearchQuery" class="search-clear"
              @click="knowledgeStore.kbSearchQuery = ''">×</span>
      </div>

      <div class="filter-group">
        <label class="filter-label">归档</label>
        <select
          :value="knowledgeStore.kbArchivedFilter"
          @change="(e: any) => knowledgeStore.setArchivedFilter(e.target.value, workspaceStore.currentWorkspace?.id ?? null)"
          class="filter-select"
        >
          <option value="active">活跃</option>
          <option value="archived">已归档</option>
          <option value="all">全部</option>
        </select>
      </div>

      <div class="filter-group">
        <label class="filter-label">排序</label>
        <select v-model="knowledgeStore.kbSortBy" class="filter-select">
          <option value="updated">最近更新</option>
          <option value="name">名称</option>
          <option value="docs">文档数</option>
        </select>
      </div>

      <div class="view-toggle" role="group" aria-label="视图切换">
        <button
          class="vt-btn"
          :class="{ active: knowledgeStore.kbViewMode === 'cards' }"
          :aria-pressed="knowledgeStore.kbViewMode === 'cards'"
          @click="knowledgeStore.setViewMode('cards')"
          title="卡片视图"
        >▦</button>
        <button
          class="vt-btn"
          :class="{ active: knowledgeStore.kbViewMode === 'table' }"
          :aria-pressed="knowledgeStore.kbViewMode === 'table'"
          @click="knowledgeStore.setViewMode('table')"
          title="表格视图"
        >☰</button>
      </div>
    </div>

    <!-- Empty state -->
    <div v-if="knowledgeStore.knowledgeBases.length === 0 && !knowledgeStore.isLoading" class="empty">
      <div class="empty-icon">📚</div>
      <h3>还没有知识库</h3>
      <p>创建第一个知识库,开始向量化你的文档</p>
      <button class="sage-btn-primary" @click="openCreateModal">+ 新建知识库</button>
    </div>

    <div v-else-if="knowledgeStore.filteredKnowledgeBases.length === 0" class="empty">
      <div class="empty-icon">🔍</div>
      <p v-if="knowledgeStore.kbSearchQuery">
        没有匹配「{{ knowledgeStore.kbSearchQuery }}」的知识库
      </p>
      <p v-else-if="knowledgeStore.kbArchivedFilter === 'archived'">
        当前工作空间没有已归档的知识库
      </p>
      <p v-else>当前筛选下没有知识库</p>
    </div>

    <!-- Cards / Table 切换 -->
    <div v-else-if="knowledgeStore.kbViewMode === 'cards'" class="kb-grid">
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
.title-area h2 { margin: 0; font-size: var(--text-2xl); }
.subtitle { margin: 4px 0 0; font-size: var(--text-sm); color: var(--sage-text-tertiary); }
.header-actions { display: flex; gap: var(--space-sm); }

.sage-btn-primary {
  padding: var(--space-sm) var(--space-lg);
  background: var(--sage-accent); color: white;
  border: none; border-radius: var(--radius-md);
  font-size: var(--text-sm); cursor: pointer;
  &:hover:not(:disabled) { background: var(--sage-accent-light); }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}

.workspace-bar {
  display: flex; align-items: center; gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-md);
}
.ws-label { font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.ws-select {
  flex: 1; background: transparent;
  border: none; color: var(--sage-text-primary);
  font-size: var(--text-sm); outline: none; cursor: pointer;
}
.ws-add {
  width: 24px; height: 24px; border-radius: var(--radius-sm);
  background: var(--sage-surface-active); color: var(--sage-text-secondary);
  border: none; cursor: pointer;
  &:hover { background: var(--sage-accent); color: white; }
}

/* StatsStrip */
.stats-strip {
  display: grid; grid-template-columns: repeat(5, 1fr);
  gap: var(--space-md);
  padding: var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-md);
}
.stat-cell { text-align: center; padding: var(--space-sm) 0; }
.stat-num {
  font-size: var(--text-2xl); font-weight: var(--font-bold);
  color: var(--sage-accent-light);
  font-variant-numeric: tabular-nums; line-height: 1.1;
}
.stat-label { font-size: var(--text-xs); color: var(--sage-text-tertiary); margin-top: 4px; }
.stat-cell.warn .stat-num { color: #f59e0b; }
.stat-cell.err .stat-num { color: var(--sage-error); }

/* FilterRow */
.filter-row {
  display: flex; align-items: center; gap: var(--space-sm);
  margin-bottom: var(--space-lg);
  flex-wrap: wrap;
}
.search-bar {
  display: flex; align-items: center; gap: var(--space-sm);
  flex: 1; min-width: 200px;
  padding: var(--space-sm) var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  &:focus-within { border-color: var(--sage-accent); }
}
.search-icon { color: var(--sage-text-tertiary); }
.search-input {
  flex: 1; background: transparent; border: none; outline: none;
  color: var(--sage-text-primary); font-size: var(--text-sm);
  &::placeholder { color: var(--sage-text-muted); }
}
.search-clear {
  color: var(--sage-text-tertiary); cursor: pointer;
  padding: 0 6px; font-size: 18px;
  &:hover { color: var(--sage-error); }
}
.filter-group { display: flex; align-items: center; gap: 6px; }
.filter-label { font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.filter-select {
  background: var(--sage-surface-hover);
  border: 1px solid var(--sage-surface-active);
  color: var(--sage-text-primary);
  font-size: var(--text-xs);
  padding: 4px 8px; border-radius: var(--radius-sm); outline: none; cursor: pointer;
}

.view-toggle {
  display: inline-flex; gap: 2px;
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  padding: 2px;
}
.vt-btn {
  background: transparent; border: none;
  padding: 4px 10px; border-radius: var(--radius-sm);
  color: var(--sage-text-tertiary); cursor: pointer; font-size: 14px;
  &:hover { color: var(--sage-text-primary); }
  &.active { background: var(--sage-accent); color: white; }
}

.empty {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  padding: var(--space-3xl);
  color: var(--sage-text-tertiary);
  text-align: center;
  h3 { color: var(--sage-text-secondary); margin: var(--space-md) 0 var(--space-xs); font-weight: var(--font-medium); }
  p { margin-bottom: var(--space-md); font-size: var(--text-sm); }
  button { margin-top: var(--space-sm); }
}
.empty-icon { font-size: 48px; opacity: 0.7; }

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
