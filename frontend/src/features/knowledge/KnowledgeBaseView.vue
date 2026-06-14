<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed, inject } from 'vue'
import { useRouter } from 'vue-router'
import { useKnowledgeStore } from '@/features/knowledge/store'
import { useWorkspaceStore } from '@/features/workspace/store'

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

function kbInitials(name: string): string {
  return name.slice(0, 2).toUpperCase()
}

async function openKB(kbId: string) {
  router.push(`/knowledge/${kbId}`)
}

async function switchWorkspace(id: string) {
  workspaceStore.setCurrentWorkspace(id)
  await knowledgeStore.fetchKBs(id)
}

// ----- Create KB via Modal (A5 + A4 复用) -----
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

// ----- Global shortcut (B2) -----
function handleGlobalKey(e: KeyboardEvent) {
  const meta = e.metaKey || e.ctrlKey
  if (meta && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    searchInput.value?.focus()
  }
}
onMounted(() => window.addEventListener('keydown', handleGlobalKey))
onUnmounted(() => window.removeEventListener('keydown', handleGlobalKey))

const totalDocs = computed(() =>
  knowledgeStore.knowledgeBases.reduce((sum, kb) => sum + (kb.document_count || 0), 0)
)
</script>

<template>
  <div class="kb-view">
    <!-- Top bar -->
    <div class="kb-header">
      <div class="title-area">
        <h2>知识库</h2>
        <p class="subtitle">
          {{ knowledgeStore.knowledgeBases.length }} 个知识库 ·
          {{ totalDocs }} 个文档
        </p>
      </div>
      <div class="header-actions">
        <button class="sage-btn-primary" @click="openCreateModal">+ 新建知识库</button>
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

    <!-- Search + sort bar -->
    <div class="search-bar">
      <span class="search-icon">🔍</span>
      <input
        ref="searchInput"
        v-model="knowledgeStore.kbSearchQuery"
        type="search"
        placeholder="搜索知识库名称…"
        class="search-input"
      />
      <span v-if="knowledgeStore.kbSearchQuery" class="search-clear" @click="knowledgeStore.kbSearchQuery = ''">×</span>
      <div class="sort-group">
        <label class="sort-label">排序</label>
        <select v-model="knowledgeStore.kbSortBy" class="sort-select">
          <option value="updated">最近更新</option>
          <option value="name">名称</option>
          <option value="docs">文档数</option>
        </select>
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
      <p>没有匹配「{{ knowledgeStore.kbSearchQuery }}」的知识库</p>
    </div>

    <!-- KB grid -->
    <div v-else class="kb-grid">
      <article
        v-for="kb in knowledgeStore.filteredKnowledgeBases"
        :key="kb.id"
        class="kb-card"
        @click="openKB(kb.id)"
        role="button"
        tabindex="0"
        @keydown.enter="openKB(kb.id)"
      >
        <div class="kb-avatar">{{ kbInitials(kb.name) }}</div>
        <div class="kb-body">
          <h3 class="kb-name" :title="kb.name">{{ kb.name }}</h3>
          <p v-if="kb.description" class="kb-desc" :title="kb.description">{{ kb.description }}</p>
          <p v-else class="kb-desc muted">暂无描述</p>
          <div class="kb-stats">
            <span class="stat">📄 {{ kb.document_count ?? 0 }} 文档</span>
            <span class="stat-divider">·</span>
            <span class="stat">{{ new Date((kb as any).updated_at || kb.created_at).toLocaleDateString() }}</span>
          </div>
        </div>
        <div class="kb-arrow">›</div>
      </article>
    </div>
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
  &:hover { background: var(--sage-accent-light); }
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

.search-bar {
  display: flex; align-items: center; gap: var(--space-md);
  padding: var(--space-sm) var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-lg);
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
.sort-group { display: flex; align-items: center; gap: 6px; }
.sort-label { font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.sort-select {
  background: var(--sage-surface-hover);
  border: 1px solid var(--sage-surface-active);
  color: var(--sage-text-primary);
  font-size: var(--text-xs);
  padding: 2px 6px; border-radius: var(--radius-sm); outline: none; cursor: pointer;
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
.kb-card {
  display: flex; align-items: center; gap: var(--space-md);
  padding: var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  cursor: pointer;
  transition: all var(--transition-fast);
  &:hover {
    border-color: var(--sage-accent);
    background: var(--sage-surface-hover);
    transform: translateY(-1px);
  }
  &:focus-visible { outline: 2px solid var(--sage-accent); outline-offset: 2px; }
}
.kb-avatar {
  width: 48px; height: 48px; flex-shrink: 0;
  background: linear-gradient(135deg, var(--sage-accent), var(--sage-accent-light));
  color: white;
  border-radius: var(--radius-md);
  display: flex; align-items: center; justify-content: center;
  font-weight: var(--font-bold); font-size: var(--text-base);
}
.kb-body { flex: 1; min-width: 0; }
.kb-name {
  margin: 0 0 4px; font-size: var(--text-base);
  font-weight: var(--font-semibold); color: var(--sage-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.kb-desc {
  margin: 0 0 6px; font-size: var(--text-xs); color: var(--sage-text-tertiary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  max-width: 220px;
  &.muted { color: var(--sage-text-muted); font-style: italic; }
}
.kb-stats { display: flex; align-items: center; gap: 6px; font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.stat { white-space: nowrap; }
.stat-divider { color: var(--sage-text-muted); }
.kb-arrow {
  font-size: 24px; color: var(--sage-text-muted);
  transition: transform var(--transition-fast);
}
.kb-card:hover .kb-arrow { transform: translateX(2px); color: var(--sage-accent-light); }

@media (max-width: 640px) {
  .kb-header { flex-direction: column; align-items: flex-start; gap: var(--space-md); }
  .kb-grid { grid-template-columns: 1fr; }
}
</style>