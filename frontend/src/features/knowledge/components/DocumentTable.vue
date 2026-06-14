<script setup lang="ts">
import { computed, inject } from 'vue'
import { useRouter } from 'vue-router'
import { useKnowledgeStore, type Document } from '@/features/knowledge/store'

const props = defineProps<{
  kbId: string
  showKbColumn?: boolean
}>()

const store = useKnowledgeStore()
const router = useRouter()
const modalRef = inject<any>('modal')
const toastRef = inject<any>('toast')

const docs = computed(() => store.filteredDocuments)
const allDocs = computed(() => store.documents)

const statusLabelMap: Record<string, string> = {
  uploading: '上传中',
  queued: '排队中',
  parsing: '解析中',
  chunking: '分块中',
  embedding: '向量化中',
  ready: '就绪',
  failed: '失败',
  deleted: '已删除',
}

function fileIcon(type: string): string {
  const t = (type || '').toLowerCase()
  if (t.includes('pdf')) return '📕'
  if (t.includes('word') || t.includes('document')) return '📘'
  if (t.includes('sheet') || t.includes('excel')) return '📗'
  if (t.includes('presentation') || t.includes('powerpoint')) return '📙'
  if (t.includes('markdown')) return '📝'
  if (t.includes('html')) return '🌐'
  return '📄'
}

function humanSize(bytes?: number): string {
  if (!bytes) return '-'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

function openDoc(doc: Document) {
  router.push(`/knowledge/${props.kbId}/documents/${doc.id}`)
}

async function confirmAndDelete(doc: Document) {
  const ok = await modalRef?.value?.confirm(`确定删除「${doc.filename}」吗?该操作不可撤销。`, '删除文档')
  if (!ok) return
  try {
    await store.deleteDocument(doc.id)
    toastRef?.value?.success('文档已删除')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '删除失败')
  }
}

async function reindex(doc: Document) {
  try {
    await store.reindexDocument(doc.id)
    toastRef?.value?.info('已加入重新索引队列')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '重试失败')
  }
}
</script>

<template>
  <div class="doc-table-wrap">
    <!-- Status tabs (B1) -->
    <div class="status-tabs">
      <button
        v-for="key in (['all','pending','ready','failed'] as const)"
        :key="key"
        class="status-tab"
        :class="{ active: store.documentsStatusFilter === key }"
        @click="store.documentsStatusFilter = key"
      >
        <span>{{ { all: '全部', pending: '处理中', ready: '就绪', failed: '失败' }[key] }}</span>
        <span class="status-badge">{{ store.statusCounts[key] }}</span>
      </button>
    </div>

    <!-- Empty state -->
    <div v-if="allDocs.length === 0" class="empty">
      <div class="empty-icon">📂</div>
      <p>暂无文档,使用上方上传区添加文件</p>
    </div>
    <div v-else-if="docs.length === 0" class="empty">
      <p>当前筛选下没有文档</p>
    </div>

    <!-- Table -->
    <table v-else class="doc-table">
      <thead>
        <tr>
          <th class="col-name">文件名</th>
          <th class="col-status">状态</th>
          <th class="col-size">大小</th>
          <th class="col-time">上传时间</th>
          <th class="col-actions">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="d in docs" :key="d.id" @click="openDoc(d)" class="doc-row">
          <td class="col-name">
            <span class="file-icon">{{ fileIcon(d.file_type || d.filename) }}</span>
            <span class="filename" :title="d.filename">{{ d.filename }}</span>
          </td>
          <td class="col-status">
            <span class="status-pill" :class="`status-${d.status}`">
              <span class="status-dot" />
              {{ statusLabelMap[d.status] || d.status }}
              <span
                v-if="(d.status === 'parsing' || d.status === 'chunking' || d.status === 'embedding') && d.job_progress"
                class="status-pct"
              >
                {{ d.job_progress }}%
              </span>
            </span>
            <div v-if="d.status === 'failed' && d.error_message" class="status-err">
              {{ d.error_message }}
            </div>
          </td>
          <td class="col-size">{{ humanSize(d.file_size) }}</td>
          <td class="col-time">{{ new Date(d.created_at).toLocaleString() }}</td>
          <td class="col-actions" @click.stop>
            <button class="row-btn" @click="openDoc(d)">查看</button>
            <button v-if="d.status === 'failed'" class="row-btn warn" @click="reindex(d)">重试</button>
            <button class="row-btn danger" @click="confirmAndDelete(d)">删除</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style lang="scss" scoped>
.doc-table-wrap { width: 100%; }

/* Status tabs */
.status-tabs {
  display: flex; gap: var(--space-xs);
  margin-bottom: var(--space-md);
  border-bottom: 1px solid var(--sage-surface-active);
}
.status-tab {
  display: flex; align-items: center; gap: 6px;
  padding: var(--space-sm) var(--space-md);
  background: transparent; border: none; cursor: pointer;
  font-size: var(--text-sm); color: var(--sage-text-tertiary);
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  transition: all var(--transition-fast);
  &:hover { color: var(--sage-text-primary); }
  &.active {
    color: var(--sage-accent-light);
    border-bottom-color: var(--sage-accent);
  }
}
.status-badge {
  font-size: var(--text-xs);
  padding: 1px 6px; border-radius: var(--radius-full);
  background: var(--sage-surface-active); color: var(--sage-text-secondary);
  font-variant-numeric: tabular-nums;
}

/* Empty state */
.empty {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  padding: var(--space-3xl);
  color: var(--sage-text-tertiary);
  font-size: var(--text-sm);
}
.empty-icon { font-size: 40px; margin-bottom: var(--space-md); }

/* Table */
.doc-table {
  width: 100%; border-collapse: collapse;
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  overflow: hidden;
  th, td {
    padding: var(--space-sm) var(--space-md);
    text-align: left;
    font-size: var(--text-sm);
  }
  th {
    background: var(--sage-surface-hover);
    color: var(--sage-text-tertiary);
    font-weight: var(--font-medium);
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  tbody tr {
    border-top: 1px solid var(--sage-surface-active);
    transition: background var(--transition-fast);
    &:hover { background: var(--sage-surface-hover); }
    cursor: pointer;
  }
}
.col-name { width: 35%; }
.col-status { width: 22%; }
.col-size { width: 10%; color: var(--sage-text-tertiary); }
.col-time { width: 18%; color: var(--sage-text-tertiary); font-size: var(--text-xs); }
.col-actions { width: 15%; }

.file-icon { margin-right: 6px; }
.filename {
  color: var(--sage-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%;
  display: inline-block; vertical-align: middle;
}

/* Status pill (B3 统一色板) */
.status-pill {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 2px 8px; border-radius: var(--radius-full);
  font-size: var(--text-xs); font-weight: var(--font-medium);
}
.status-dot {
  width: 6px; height: 6px; border-radius: 50%; background: currentColor;
}
.status-pill.status-uploading,
.status-pill.status-queued {
  background: rgba(59, 130, 246, 0.15); color: #3b82f6;
}
.status-pill.status-parsing,
.status-pill.status-chunking,
.status-pill.status-embedding {
  background: rgba(245, 158, 11, 0.15); color: #f59e0b;
}
.status-pill.status-ready {
  background: rgba(34, 197, 94, 0.15); color: #22c55e;
}
.status-pill.status-failed {
  background: rgba(239, 68, 68, 0.15); color: #ef4444;
}
.status-pct {
  margin-left: 4px;
  font-variant-numeric: tabular-nums;
  font-weight: var(--font-semibold);
}
.status-err {
  font-size: var(--text-xs);
  color: var(--sage-error);
  margin-top: 2px;
  max-width: 240px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Row actions */
.row-btn {
  padding: 2px 8px;
  background: var(--sage-surface-active);
  color: var(--sage-text-secondary);
  border: none; border-radius: var(--radius-sm);
  font-size: var(--text-xs); cursor: pointer;
  margin-right: 4px;
  &:hover { background: var(--sage-surface-hover); color: var(--sage-text-primary); }
  &.warn { color: #f59e0b; &:hover { background: rgba(245, 158, 11, 0.15); } }
  &.danger { color: var(--sage-error); &:hover { background: rgba(239, 68, 68, 0.12); } }
}
</style>