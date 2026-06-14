<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, inject } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useKnowledgeStore } from '@/features/knowledge/store'

const route = useRoute()
const router = useRouter()
const store = useKnowledgeStore()
const modalRef = inject<any>('modal')
const toastRef = inject<any>('toast')

const kbId = computed(() => route.params.kbId as string)
const docId = computed(() => route.params.docId as string)

const detail = computed(() => store.currentDocumentDetail)
const chunks = computed(() => store.currentDocumentChunks)

const previewText = ref<string | null>(null)
const previewLoading = ref(false)

onMounted(async () => {
  await store.loadDocumentDetail(docId.value)
  // 基础预览:对 .txt / .md / .json 显示
  if (detail.value) {
    const ext = (detail.value.filename.split('.').pop() || '').toLowerCase()
    if (['txt', 'md', 'markdown', 'json', 'csv', 'html', 'htm'].includes(ext)) {
      previewLoading.value = true
      // 暂时没有 download endpoint,显示提示用户去 KB 详情
      previewText.value = null
      previewLoading.value = false
    }
  }
})

onUnmounted(() => {
  store.clearDocumentDetail()
})

function goBack() {
  router.push(`/knowledge/${kbId.value}`)
}

async function askWithChunk(chunkId: string) {
  // 跳到 RAG Chat,带上 chunk hint (将来可以扩展成 chunk 过滤)
  router.push({
    path: `/knowledge/${kbId.value}/chat`,
    query: { chunk: chunkId }
  })
}

async function reindex() {
  if (!detail.value) return
  try {
    await store.reindexDocument(detail.value.id)
    toastRef?.value?.info('已加入重新索引队列')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '重试失败')
  }
}

async function deleteDoc() {
  if (!detail.value) return
  const ok = await modalRef?.value?.confirm(
    `确定删除「${detail.value.filename}」吗?该操作不可撤销。`,
    '删除文档'
  )
  if (!ok) return
  try {
    await store.deleteDocument(detail.value.id)
    toastRef?.value?.success('文档已删除')
    goBack()
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '删除失败')
  }
}

function fileIcon(name: string): string {
  const ext = (name.split('.').pop() || '').toLowerCase()
  if (ext === 'pdf') return '📕'
  if (['doc', 'docx'].includes(ext)) return '📘'
  if (['xls', 'xlsx', 'csv'].includes(ext)) return '📗'
  if (['ppt', 'pptx'].includes(ext)) return '📙'
  if (['md', 'markdown'].includes(ext)) return '📝'
  if (['html', 'htm'].includes(ext)) return '🌐'
  if (['json'].includes(ext)) return '🔧'
  return '📄'
}

function statusLabel(status: string): string {
  const m: Record<string, string> = {
    uploading: '上传中', queued: '排队中', processing: '处理中',
    ready: '就绪', failed: '失败'
  }
  return m[status] || status
}

function snippet(text: string, len = 240): string {
  return text.length <= len ? text : text.slice(0, len) + '…'
}
</script>

<template>
  <div class="doc-detail">
    <!-- Breadcrumb -->
    <div class="breadcrumb">
      <button class="bc-link" @click="goBack">← 知识库详情</button>
      <span class="bc-sep">/</span>
      <span class="bc-current">{{ detail?.filename || '文档详情' }}</span>
    </div>

    <!-- Loading / not found -->
    <div v-if="!detail" class="loading">
      <span v-if="store.chunksLoading">加载中…</span>
      <span v-else>未找到该文档,可能已被删除</span>
    </div>

    <template v-else>
      <!-- Header -->
      <div class="doc-header">
        <div class="doc-icon">{{ fileIcon(detail.filename) }}</div>
        <div class="doc-info">
          <h2 :title="detail.filename">{{ detail.filename }}</h2>
          <div class="doc-meta">
            <span class="status-pill" :class="`status-${detail.status}`">
              <span class="status-dot" />
              {{ statusLabel(detail.status) }}
              <span v-if="detail.status === 'processing' && detail.job_progress" class="status-pct">
                {{ detail.job_progress }}%
              </span>
            </span>
            <span>上传于 {{ new Date(detail.created_at).toLocaleString() }}</span>
          </div>
          <div v-if="detail.status === 'failed' && detail.error_message" class="error-detail">
            ⚠ {{ detail.error_message }}
          </div>
        </div>
        <div class="doc-actions">
          <button v-if="detail.status === 'failed'" class="doc-btn warn" @click="reindex">重新索引</button>
          <button class="doc-btn danger" @click="deleteDoc">删除</button>
        </div>
      </div>

      <!-- Stats -->
      <div class="stats-row">
        <div class="stat-card">
          <div class="stat-num">{{ chunks.length }}</div>
          <div class="stat-label">分块数</div>
        </div>
        <div class="stat-card">
          <div class="stat-num">{{ chunks.reduce((s, c) => s + (c.content?.length || 0), 0) }}</div>
          <div class="stat-label">总字符</div>
        </div>
        <div class="stat-card">
          <div class="stat-num">{{ chunks.filter(c => c.page_start).length }}</div>
          <div class="stat-label">带页码块</div>
        </div>
      </div>

      <!-- Chunks -->
      <section class="chunks-section">
        <div class="section-header">
          <h3>分块列表</h3>
          <span class="chunk-count">共 {{ chunks.length }} 个分块</span>
        </div>
        <div v-if="chunks.length === 0" class="empty">
          <p>该文档暂无分块(可能尚未完成向量化,或文档为空)</p>
        </div>
        <ol v-else class="chunk-list">
          <li v-for="(chunk, idx) in chunks" :key="chunk.chunk_id" class="chunk-item">
            <div class="chunk-header">
              <span class="chunk-idx">#{{ idx + 1 }}</span>
              <span v-if="chunk.page_start" class="chunk-page">第 {{ chunk.page_start }} 页</span>
              <span class="chunk-score">score: <strong>{{ chunk.score.toFixed(3) }}</strong></span>
              <button class="chunk-ask-btn" @click="askWithChunk(chunk.chunk_id)" title="用此分块提问">
                💬 用此分块提问
              </button>
            </div>
            <div v-if="chunk.section_path && chunk.section_path.length" class="chunk-section">
              {{ chunk.section_path.join(' › ') }}
            </div>
            <div class="chunk-content">{{ snippet(chunk.content, 400) }}</div>
          </li>
        </ol>
      </section>
    </template>
  </div>
</template>

<style lang="scss" scoped>
.doc-detail { max-width: 1100px; margin: 0 auto; }

.breadcrumb {
  display: flex; align-items: center; gap: var(--space-sm);
  margin-bottom: var(--space-md); font-size: var(--text-sm);
}
.bc-link { background: transparent; border: none; cursor: pointer; color: var(--sage-accent-light); &:hover { text-decoration: underline; } }
.bc-sep { color: var(--sage-text-muted); }
.bc-current { color: var(--sage-text-primary); font-weight: var(--font-medium); }

.loading {
  padding: var(--space-3xl); text-align: center; color: var(--sage-text-tertiary);
}

.doc-header {
  display: flex; align-items: flex-start; gap: var(--space-md);
  padding: var(--space-lg);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-lg);
  margin-bottom: var(--space-xl);
}
.doc-icon { font-size: 40px; line-height: 1; }
.doc-info { flex: 1; min-width: 0; }
.doc-info h2 {
  margin: 0 0 var(--space-xs);
  font-size: var(--text-xl);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.doc-meta {
  display: flex; align-items: center; gap: var(--space-md);
  font-size: var(--text-xs); color: var(--sage-text-tertiary);
}
.status-pill {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 2px 8px; border-radius: var(--radius-full);
  font-size: var(--text-xs); font-weight: var(--font-medium);
}
.status-dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.status-pill.status-uploading,
.status-pill.status-queued { background: rgba(59, 130, 246, 0.15); color: #3b82f6; }
.status-pill.status-processing { background: rgba(245, 158, 11, 0.15); color: #f59e0b; }
.status-pill.status-ready { background: rgba(34, 197, 94, 0.15); color: #22c55e; }
.status-pill.status-failed { background: rgba(239, 68, 68, 0.15); color: #ef4444; }
.status-pct { margin-left: 4px; font-variant-numeric: tabular-nums; font-weight: var(--font-semibold); }
.error-detail {
  margin-top: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  background: rgba(239, 68, 68, 0.1); color: var(--sage-error);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
}
.doc-actions { display: flex; gap: var(--space-sm); }
.doc-btn {
  padding: 4px 12px; font-size: var(--text-xs);
  background: var(--sage-surface-active);
  color: var(--sage-text-primary);
  border: none; border-radius: var(--radius-sm); cursor: pointer;
  &:hover { background: var(--sage-surface-hover); }
  &.warn { color: #f59e0b; &:hover { background: rgba(245, 158, 11, 0.15); } }
  &.danger { color: var(--sage-error); &:hover { background: rgba(239, 68, 68, 0.12); } }
}

.stats-row {
  display: grid; grid-template-columns: repeat(3, 1fr);
  gap: var(--space-md); margin-bottom: var(--space-xl);
}
.stat-card {
  padding: var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  text-align: center;
}
.stat-num {
  font-size: var(--text-2xl); font-weight: var(--font-bold);
  color: var(--sage-accent-light);
  font-variant-numeric: tabular-nums;
}
.stat-label {
  font-size: var(--text-xs); color: var(--sage-text-tertiary); margin-top: 4px;
}

.chunks-section { margin-top: var(--space-md); }
.section-header {
  display: flex; justify-content: space-between; align-items: baseline;
  margin-bottom: var(--space-md);
}
.section-header h3 { margin: 0; font-size: var(--text-lg); }
.chunk-count { font-size: var(--text-xs); color: var(--sage-text-tertiary); }

.empty {
  padding: var(--space-3xl); text-align: center;
  color: var(--sage-text-tertiary); font-size: var(--text-sm);
  background: var(--sage-surface); border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
}

.chunk-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: var(--space-sm); }
.chunk-item {
  padding: var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  transition: border-color var(--transition-fast);
  &:hover { border-color: var(--sage-accent); }
}
.chunk-header {
  display: flex; align-items: center; gap: var(--space-md);
  margin-bottom: var(--space-sm);
  font-size: var(--text-xs); color: var(--sage-text-tertiary);
}
.chunk-idx {
  font-family: var(--font-mono);
  color: var(--sage-accent-light); font-weight: var(--font-semibold);
}
.chunk-page { color: var(--sage-text-secondary); }
.chunk-score strong { color: var(--sage-text-primary); font-variant-numeric: tabular-nums; }
.chunk-ask-btn {
  margin-left: auto;
  padding: 2px 8px;
  background: var(--sage-surface-hover);
  color: var(--sage-accent-light);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs); cursor: pointer;
  &:hover { background: var(--sage-accent); color: white; }
}
.chunk-section {
  font-size: var(--text-xs);
  color: var(--sage-text-muted);
  margin-bottom: 4px;
}
.chunk-content {
  font-size: var(--text-sm); color: var(--sage-text-primary);
  line-height: 1.6; white-space: pre-wrap;
  word-break: break-word;
}

@media (max-width: 640px) {
  .stats-row { grid-template-columns: 1fr; }
}
</style>