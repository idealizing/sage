<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useKnowledgeStore } from '@/features/knowledge/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import UploadDropzone from '@/features/knowledge/components/UploadDropzone.vue'
import DocumentTable from '@/features/knowledge/components/DocumentTable.vue'

const route = useRoute()
const router = useRouter()
const store = useKnowledgeStore()
const workspaceStore = useWorkspaceStore()

const kbId = computed(() => route.params.kbId as string)

const currentKB = computed(() =>
  store.knowledgeBases.find(kb => kb.id === kbId.value) || store.currentKB
)

onMounted(async () => {
  // 确保 KB 列表已加载(可能从主页跳来)
  if (store.knowledgeBases.length === 0 && workspaceStore.currentWorkspace) {
    await store.fetchKBs(workspaceStore.currentWorkspace.id)
  }
  // 进入详情:加载 KB 的文档
  const kb = store.knowledgeBases.find(k => k.id === kbId.value)
  if (kb) await store.selectKB(kb)
})

onUnmounted(() => {
  store.resetKBDetail()
})

function goRagChat() {
  router.push({
    path: `/knowledge/${kbId.value}/chat`,
    query: { kbIds: kbId.value }
  })
}

function goSearch() {
  router.push(`/knowledge/${kbId.value}/search`)
}

function goBack() {
  router.push('/knowledge')
}
</script>

<template>
  <div class="kb-detail">
    <!-- Breadcrumb -->
    <div class="breadcrumb">
      <button class="bc-link" @click="goBack">← 知识库</button>
      <span class="bc-sep">/</span>
      <span class="bc-current">{{ currentKB?.name || '知识库详情' }}</span>
    </div>

    <!-- KB info card -->
    <div class="kb-info-card">
      <div class="kb-avatar-lg">
        {{ currentKB?.name?.slice(0, 2).toUpperCase() || 'KB' }}
      </div>
      <div class="kb-info-body">
        <h2>{{ currentKB?.name || '加载中…' }}</h2>
        <p v-if="currentKB?.description" class="kb-desc">{{ currentKB.description }}</p>
        <p v-else class="kb-desc muted">暂无描述</p>
        <div class="kb-stats">
          <span class="stat-pill">{{ store.documents.length }} 文档</span>
          <span v-if="store.statusCounts.ready" class="stat-pill ok">
            ✓ {{ store.statusCounts.ready }} 就绪
          </span>
          <span v-if="store.statusCounts.pending" class="stat-pill pending">
            ⟳ {{ store.statusCounts.pending }} 处理中
          </span>
          <span v-if="store.statusCounts.failed" class="stat-pill err">
            ⚠ {{ store.statusCounts.failed }} 失败
          </span>
        </div>
      </div>
    </div>

    <!-- Toolbar -->
    <div class="toolbar">
      <UploadDropzone :kb-id="kbId" />
    </div>

    <!-- Actions row -->
    <div class="action-row">
      <button class="action-link primary" @click="goRagChat">
        💬 在 RAG Chat 中试用
        <span class="action-hint">用此 KB 的内容回答问题</span>
      </button>
      <button class="action-link secondary" @click="goSearch">
        🔍 纯检索(不调用 LLM)
        <span class="action-hint">查看检索质量</span>
      </button>
    </div>

    <!-- Documents table -->
    <section class="docs-section">
      <h3 class="section-title">文档列表</h3>
      <DocumentTable :kb-id="kbId" />
    </section>
  </div>
</template>

<style lang="scss" scoped>
.kb-detail { max-width: 1100px; margin: 0 auto; }

.breadcrumb {
  display: flex; align-items: center; gap: var(--space-sm);
  margin-bottom: var(--space-md);
  font-size: var(--text-sm);
}
.bc-link {
  background: transparent; border: none; cursor: pointer;
  color: var(--sage-accent-light); padding: 0;
  &:hover { text-decoration: underline; }
}
.bc-sep { color: var(--sage-text-muted); }
.bc-current { color: var(--sage-text-primary); font-weight: var(--font-medium); }

.kb-info-card {
  display: flex; align-items: center; gap: var(--space-lg);
  padding: var(--space-lg);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-lg);
  margin-bottom: var(--space-xl);
}
.kb-avatar-lg {
  width: 72px; height: 72px; flex-shrink: 0;
  background: linear-gradient(135deg, var(--sage-accent), var(--sage-accent-light));
  color: white;
  border-radius: var(--radius-lg);
  display: flex; align-items: center; justify-content: center;
  font-weight: var(--font-bold); font-size: var(--text-2xl);
}
.kb-info-body { flex: 1; min-width: 0; }
.kb-info-body h2 { margin: 0 0 4px; font-size: var(--text-xl); }
.kb-desc {
  margin: 0 0 var(--space-sm);
  font-size: var(--text-sm); color: var(--sage-text-secondary);
  &.muted { color: var(--sage-text-muted); font-style: italic; }
}
.kb-stats { display: flex; gap: var(--space-sm); flex-wrap: wrap; }
.stat-pill {
  font-size: var(--text-xs);
  padding: 2px 8px;
  border-radius: var(--radius-full);
  background: var(--sage-surface-hover);
  color: var(--sage-text-secondary);
  &.ok { background: rgba(34, 197, 94, 0.15); color: #22c55e; }
  &.pending { background: rgba(245, 158, 11, 0.15); color: #f59e0b; }
  &.err { background: rgba(239, 68, 68, 0.15); color: #ef4444; }
}

.toolbar { margin-bottom: var(--space-xl); }

.action-row {
  display: grid; grid-template-columns: 1fr 1fr;
  gap: var(--space-md); margin-bottom: var(--space-xl);
}
.action-link {
  display: flex; flex-direction: column; gap: 4px;
  padding: var(--space-md) var(--space-lg);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  text-align: left;
  cursor: pointer; font-size: var(--text-base);
  transition: all var(--transition-fast);
  &:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
  }
  &.primary { border-color: var(--sage-accent); color: var(--sage-text-primary); }
  &.secondary { color: var(--sage-text-primary); }
}
.action-hint {
  font-size: var(--text-xs); color: var(--sage-text-tertiary); font-weight: normal;
}

.docs-section { margin-top: var(--space-md); }
.section-title {
  font-size: var(--text-lg); font-weight: var(--font-semibold);
  margin: 0 0 var(--space-md); color: var(--sage-text-primary);
}

@media (max-width: 640px) {
  .action-row { grid-template-columns: 1fr; }
  .kb-info-card { flex-direction: column; align-items: flex-start; }
}
</style>