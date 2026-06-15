<script setup lang="ts">
/**
 * DocumentTable — 知识库文档列表(按状态 tab 过滤)。
 *
 * Phase 5 改造:
 *  - inject<any> → useModal / useToast
 *  - 8 色 status-pill → StatusPill { kind: 'kb-doc' } + 进度百分比 inline
 *  - statusLabelMap → StatusPill 内置,删除本地图
 *  - row-btn warn/danger → Button variant=ghost / danger-ghost
 *  - humanSize 走 shared/utils/format
 *  - fileIcon 抽到 shared/utils(后续 Phase 6/7 复用)— 暂留本地,等 Phase 6 时集中
 *  - EmptyState 替换 .empty
 *  - getApiErrorMessage 统一错误归一
 *  - fmtDate 走 shared/utils/format
 */
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useKnowledgeStore, type Document } from '@/features/knowledge/store'
import { humanBytes, fmtDateTime } from '@/shared/utils/format'
import { Button, StatusPill, EmptyState } from '@/shared/components'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const props = defineProps<{
  kbId: string
  showKbColumn?: boolean
}>()

const store = useKnowledgeStore()
const router = useRouter()
const modal = useModal()
const toast = useToast()

const docs = computed(() => store.filteredDocuments)
const allDocs = computed(() => store.documents)

const STATUS_TABS: { key: 'all' | 'pending' | 'ready' | 'failed'; label: string }[] = [
  { key: 'all', label: '全部' },
  { key: 'pending', label: '处理中' },
  { key: 'ready', label: '就绪' },
  { key: 'failed', label: '失败' },
]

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

/** Document.status 是 DocumentStatus 联合,但后端可能塞未知值(forward-compat),所以 type guard 一次 */
function asKbDocStatus(s: string): { kind: 'kb-doc'; status: 'uploading' | 'queued' | 'parsing' | 'chunking' | 'embedding' | 'ready' | 'failed' | 'deleted' } | null {
  const allowed = ['uploading', 'queued', 'parsing', 'chunking', 'embedding', 'ready', 'failed', 'deleted'] as const
  return (allowed as readonly string[]).includes(s)
    ? { kind: 'kb-doc', status: s as typeof allowed[number] }
    : null
}

function openDoc(doc: Document) {
  router.push(`/knowledge/${props.kbId}/documents/${doc.id}`)
}

async function confirmAndDelete(doc: Document) {
  const ok = await modal.confirm(`确定删除「${doc.filename}」吗?该操作不可撤销。`, '删除文档')
  if (!ok) return
  try {
    await store.deleteDocument(doc.id)
    toast.success('文档已删除')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '删除失败'))
  }
}

async function reindex(doc: Document) {
  try {
    await store.reindexDocument(doc.id)
    toast.info('已加入重新索引队列')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '重试失败'))
  }
}
</script>

<template>
  <div class="doc-table-wrap">
    <!-- Status tabs -->
    <div
      class="status-tabs"
      role="tablist"
      aria-label="文档状态筛选"
    >
      <button
        v-for="t in STATUS_TABS"
        :key="t.key"
        type="button"
        role="tab"
        class="status-tab"
        :class="{ active: store.documentsStatusFilter === t.key }"
        :aria-selected="store.documentsStatusFilter === t.key"
        @click="store.documentsStatusFilter = t.key"
      >
        <span>{{ t.label }}</span>
        <span class="status-badge numeric">{{ store.statusCounts[t.key] }}</span>
      </button>
    </div>

    <!-- Empty states -->
    <EmptyState
      v-if="allDocs.length === 0"
      title="暂无文档"
      description="使用上方上传区添加文件"
    >
      <template #icon>
        <span
          class="doc-table-wrap__empty-icon"
          aria-hidden="true"
        >📂</span>
      </template>
    </EmptyState>
    <EmptyState
      v-else-if="docs.length === 0"
      title="当前筛选下没有文档"
    />

    <!-- Table -->
    <table
      v-else
      class="doc-table"
    >
      <thead>
        <tr>
          <th class="col-name">
            文件名
          </th>
          <th class="col-status">
            状态
          </th>
          <th class="col-size">
            大小
          </th>
          <th class="col-time">
            上传时间
          </th>
          <th class="col-actions">
            操作
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="d in docs"
          :key="d.id"
          class="doc-row"
          @click="openDoc(d)"
        >
          <td class="col-name">
            <span
              class="file-icon"
              aria-hidden="true"
            >{{ fileIcon(d.file_type || d.filename) }}</span>
            <span
              class="filename"
              :title="d.filename"
            >{{ d.filename }}</span>
          </td>
          <td class="col-status">
            <template v-if="asKbDocStatus(d.status)">
              <StatusPill
                :status="asKbDocStatus(d.status)!"
                :label="undefined"
              />
              <span
                v-if="(d.status === 'parsing' || d.status === 'chunking' || d.status === 'embedding') && d.job_progress"
                class="status-pct numeric"
              >{{ d.job_progress }}%</span>
            </template>
            <span
              v-else
              class="status-unknown"
            >{{ d.status }}</span>
            <div
              v-if="d.status === 'failed' && d.error_message"
              class="status-err"
            >
              {{ d.error_message }}
            </div>
          </td>
          <td class="col-size numeric">
            {{ humanBytes(d.file_size) }}
          </td>
          <td class="col-time numeric">
            {{ fmtDateTime(d.created_at) }}
          </td>
          <td
            class="col-actions"
            @click.stop
          >
            <Button
              variant="ghost"
              size="sm"
              @click="openDoc(d)"
            >
              查看
            </Button>
            <Button
              v-if="d.status === 'failed'"
              variant="secondary"
              size="sm"
              @click="reindex(d)"
            >
              重试
            </Button>
            <Button
              variant="danger-ghost"
              size="sm"
              @click="confirmAndDelete(d)"
            >
              删除
            </Button>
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
  border-bottom: 1px solid var(--color-hairline);
}
.status-tab {
  display: flex; align-items: center; gap: 6px;
  padding: var(--space-sm) var(--space-md);
  background: transparent; border: none; cursor: pointer;
  font-family: var(--font-body);
  font-size: var(--text-sm); color: var(--color-text-tertiary);
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  transition: color var(--transition-fast), border-color var(--transition-fast);
  &:hover { color: var(--color-text-primary); }
  &.active {
    color: var(--color-accent);
    border-bottom-color: var(--color-accent);
  }
}
.status-badge {
  font-size: var(--text-xs);
  padding: 1px 6px; border-radius: var(--radius-full);
  background: var(--color-bg-active);
  color: var(--color-text-secondary);
}

.doc-table-wrap__empty-icon {
  font-size: 40px;
  opacity: 0.7;
  display: inline-block;
}

/* Table */
.doc-table {
  width: 100%; border-collapse: collapse;
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  overflow: hidden;
  th, td {
    padding: var(--space-sm) var(--space-md);
    text-align: left;
    font-size: var(--text-sm);
  }
  th {
    background: var(--color-bg-hover);
    color: var(--color-text-tertiary);
    font-weight: var(--font-medium);
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
  tbody tr {
    border-top: 1px solid var(--color-hairline);
    transition: background var(--transition-fast);
    &:hover { background: var(--color-bg-hover); }
    cursor: pointer;
  }
}
.col-name { width: 35%; }
.col-status { width: 22%; }
.col-size { width: 12%; color: var(--color-text-tertiary); }
.col-time { width: 18%; color: var(--color-text-tertiary); font-size: var(--text-xs); }
.col-actions { width: 18%; }

.file-icon { margin-right: 6px; }
.filename {
  color: var(--color-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%;
  display: inline-block; vertical-align: middle;
}

.status-pct {
  margin-left: var(--space-xs);
  font-family: var(--font-mono);
  font-weight: var(--font-semibold);
  color: var(--color-text-primary);
}
.status-unknown {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}
.status-err {
  font-size: var(--text-xs);
  color: var(--color-status-error-fg);
  margin-top: 2px;
  max-width: 240px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
