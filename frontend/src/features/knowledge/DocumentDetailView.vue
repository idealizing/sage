<script setup lang="ts">
/**
 * DocumentDetailView — KB 文档详情页(头部 + 状态 + 分块列表)。
 *
 * Phase 5 改造:
 *  - inject<any>('modal'|'toast') → useModal / useToast
 *  - 自实现 breadcrumb → Breadcrumb 原语
 *  - 8 色 status-pill → StatusPill { kind: 'kb-doc' }
 *  - doc-btn / doc-btn warn/danger → Button variant
 *  - error-detail 块 → Alert variant=error
 *  - 加载/空态 → Spinner / EmptyState
 *  - fileIcon 抽到 utils(本文件局部先用,Phase 6/7 集中)
 *  - snippet 走 shared/utils/format
 *  - getApiErrorMessage 统一错误归一
 *  - 颜色 / 间距 / 圆角 / 8 色全 token 替
 */
import { computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useKnowledgeStore } from '@/features/knowledge/store'
import {
  Button, StatusPill, Breadcrumb, EmptyState, Spinner, Alert,
} from '@/shared/components'
import { snippet as makeSnippet, fmtDateTime } from '@/shared/utils/format'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const route = useRoute()
const router = useRouter()
const store = useKnowledgeStore()
const modal = useModal()
const toast = useToast()

const kbId = computed(() => route.params.kbId as string)
const docId = computed(() => route.params.docId as string)

const detail = computed(() => store.currentDocumentDetail)
const chunks = computed(() => store.currentDocumentChunks)
const chunksTotal = computed(() => store.currentDocumentChunksTotal)

onMounted(async () => {
  await store.loadDocumentDetail(docId.value)
})

onUnmounted(() => {
  store.clearDocumentDetail()
})

function goBack() {
  router.push(`/knowledge/${kbId.value}`)
}

const breadcrumbItems = computed(() => [
  { label: '知识库详情', onClick: goBack },
  { label: detail.value?.filename || '文档详情' },
])

function asKbDocStatus(s: string): { kind: 'kb-doc'; status: 'uploading' | 'queued' | 'parsing' | 'chunking' | 'embedding' | 'ready' | 'failed' | 'deleted' } | null {
  const allowed = ['uploading', 'queued', 'parsing', 'chunking', 'embedding', 'ready', 'failed', 'deleted'] as const
  return (allowed as readonly string[]).includes(s)
    ? { kind: 'kb-doc', status: s as typeof allowed[number] }
    : null
}

async function reindex() {
  if (!detail.value) return
  try {
    await store.reindexDocument(detail.value.id)
    toast.info('已加入重新索引队列')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '重试失败'))
  }
}

async function deleteDoc() {
  if (!detail.value) return
  const ok = await modal.confirm(
    `确定删除「${detail.value.filename}」吗?该操作不可撤销。`,
    '删除文档'
  )
  if (!ok) return
  try {
    await store.deleteDocument(detail.value.id)
    toast.success('文档已删除')
    goBack()
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '删除失败'))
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
</script>

<template>
  <div class="doc-detail">
    <Breadcrumb :items="breadcrumbItems" />

    <!-- Loading / not found -->
    <div
      v-if="!detail && store.chunksLoading"
      class="doc-detail__loading"
    >
      <Spinner label="加载文档" />
    </div>
    <EmptyState
      v-else-if="!detail"
      title="未找到该文档"
      description="可能已被删除,或链接已失效"
    >
      <template #icon>
        <span
          class="doc-detail__empty-icon"
          aria-hidden="true"
        >🔍</span>
      </template>
    </EmptyState>

    <template v-else>
      <!-- Header -->
      <div class="doc-header">
        <div
          class="doc-icon"
          aria-hidden="true"
        >
          {{ fileIcon(detail.filename) }}
        </div>
        <div class="doc-info">
          <h2
            class="doc-info__name"
            :title="detail.filename"
          >
            {{ detail.filename }}
          </h2>
          <div class="doc-meta">
            <StatusPill
              v-if="asKbDocStatus(detail.status)"
              :status="asKbDocStatus(detail.status)!"
            />
            <span
              v-else
              class="doc-meta__status-fallback"
            >{{ detail.status }}</span>
            <span
              v-if="(detail.status === 'parsing' || detail.status === 'chunking' || detail.status === 'embedding') && detail.job_progress"
              class="status-pct numeric"
            >{{ detail.job_progress }}%</span>
            <span class="doc-meta__time">上传于 {{ fmtDateTime(detail.created_at) }}</span>
          </div>
          <Alert
            v-if="detail.status === 'failed' && detail.error_message"
            variant="error"
          >
            {{ detail.error_message }}
          </Alert>
        </div>
        <div class="doc-actions">
          <Button
            v-if="detail.status === 'failed'"
            variant="secondary"
            size="sm"
            @click="reindex"
          >
            重新索引
          </Button>
          <Button
            variant="danger-ghost"
            size="sm"
            @click="deleteDoc"
          >
            删除
          </Button>
        </div>
      </div>

      <!-- Stats -->
      <div class="stats-row">
        <div class="stat-card">
          <div class="stat-num numeric">
            {{ chunksTotal }}
          </div>
          <div class="stat-label">
            分块数
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-num numeric">
            {{ chunks.reduce((s, c) => s + (c.content?.length || 0), 0) }}
          </div>
          <div class="stat-label">
            已加载字符
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-num numeric">
            {{ chunks.filter(c => c.page_start != null).length }}
          </div>
          <div class="stat-label">
            带页码块
          </div>
        </div>
      </div>

      <!-- Chunks -->
      <section class="chunks-section">
        <div class="section-header">
          <h3>分块列表</h3>
          <span class="chunk-count numeric">显示 {{ chunks.length }} / {{ chunksTotal }} 个分块</span>
        </div>
        <EmptyState
          v-if="chunks.length === 0"
          title="该文档暂无分块"
          description="可能尚未完成向量化,或文档为空"
        />
        <ol
          v-else
          class="chunk-list"
        >
          <li
            v-for="chunk in chunks"
            :key="chunk.id"
            class="chunk-item"
          >
            <div class="chunk-header">
              <span class="chunk-idx numeric">#{{ chunk.chunk_index + 1 }}</span>
              <span
                v-if="chunk.token_count != null"
                class="chunk-tokens numeric"
              >{{ chunk.token_count }} tokens</span>
              <span
                v-if="chunk.page_start"
                class="chunk-page"
              >第 {{ chunk.page_start }} 页</span>
            </div>
            <div class="chunk-content">
              {{ makeSnippet(chunk.content, 400) }}
            </div>
          </li>
        </ol>
      </section>
    </template>
  </div>
</template>

<style lang="scss" scoped>
.doc-detail { max-width: 1100px; margin: 0 auto; }

.doc-detail__loading {
  padding: var(--space-3xl);
  display: flex; justify-content: center;
}
.doc-detail__empty-icon {
  font-size: 48px; opacity: 0.7; display: inline-block;
}

.doc-header {
  display: flex; align-items: flex-start; gap: var(--space-md);
  padding: var(--space-lg);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-lg);
  margin-bottom: var(--space-xl);
}
.doc-icon { font-size: 40px; line-height: 1; }
.doc-info { flex: 1; min-width: 0; }
.doc-info__name {
  margin: 0 0 var(--space-xs);
  font-family: var(--font-display);
  font-size: var(--text-xl);
  line-height: var(--lh-snug);
  color: var(--color-text-heading);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.doc-meta {
  display: flex; align-items: center; gap: var(--space-md);
  font-size: var(--text-xs); color: var(--color-text-tertiary);
  margin-bottom: var(--space-sm);
  &__status-fallback {
    padding: 2px 8px; border-radius: var(--radius-full);
    background: var(--color-bg-active); color: var(--color-text-secondary);
  }
  &__time { color: var(--color-text-tertiary); }
}
.status-pct {
  margin-left: var(--space-xs);
  font-weight: var(--font-semibold);
  color: var(--color-text-primary);
}
.doc-actions { display: flex; gap: var(--space-sm); }

.stats-row {
  display: grid; grid-template-columns: repeat(3, 1fr);
  gap: var(--space-md); margin-bottom: var(--space-xl);
}
.stat-card {
  padding: var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  text-align: center;
}
.stat-num {
  font-family: var(--font-display);
  font-size: var(--text-2xl);
  font-weight: var(--font-bold);
  color: var(--color-accent);
  line-height: var(--lh-tight);
}
.stat-label {
  font-size: var(--text-xs); color: var(--color-text-tertiary); margin-top: 4px;
}

.chunks-section { margin-top: var(--space-md); }
.section-header {
  display: flex; justify-content: space-between; align-items: baseline;
  margin-bottom: var(--space-md);
  h3 {
    margin: 0;
    font-family: var(--font-display);
    font-size: var(--text-lg);
    color: var(--color-text-heading);
  }
}
.chunk-count { font-size: var(--text-xs); color: var(--color-text-tertiary); }

.chunk-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: var(--space-sm); }
.chunk-item {
  padding: var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  transition: border-color var(--transition-fast);
  &:hover { border-color: var(--color-accent); }
}
.chunk-header {
  display: flex; align-items: center; gap: var(--space-md);
  margin-bottom: var(--space-sm);
  font-size: var(--text-xs); color: var(--color-text-tertiary);
}
.chunk-idx {
  font-family: var(--font-mono);
  color: var(--color-accent);
  font-weight: var(--font-semibold);
}
.chunk-tokens {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}
.chunk-page { color: var(--color-text-secondary); }
.chunk-content {
  font-size: var(--text-sm);
  color: var(--color-text-primary);
  line-height: var(--lh-base);
  white-space: pre-wrap;
  word-break: break-word;
}

@media (max-width: 640px) {
  .stats-row { grid-template-columns: 1fr; }
}
</style>
