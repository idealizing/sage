<script setup lang="ts">
import { Download, FileText, MoreHorizontal, RefreshCw, Trash2 } from 'lucide-vue-next'
import type { DocumentItem } from '../api'

defineProps<{ documents: DocumentItem[]; loading?: boolean }>()
defineEmits<{
  download: [id: string]
  reindex: [id: string]
  delete: [id: string]
}>()

const labels: Record<string, string> = {
  uploading: '上传中',
  queued: '等待处理',
  parsing: '解析中',
  chunking: '分块中',
  embedding: '向量化',
  ready: '可用',
  failed: '失败',
  deleting: '删除中',
}
</script>

<template>
  <div class="documents">
    <div
      v-if="loading"
      class="documents__empty"
    >
      加载中…
    </div>
    <div
      v-else-if="documents.length === 0"
      class="documents__empty"
    >
      <FileText
        :size="28"
        aria-hidden="true"
      />
      <strong>暂无文档</strong>
    </div>
    <ul v-else>
      <li
        v-for="document in documents"
        :key="document.id"
      >
        <router-link
          :to="`/knowledge/documents/${document.id}`"
          class="documents__file"
        >
          <FileText
            :size="18"
            aria-hidden="true"
          />
          <span>
            <strong>{{ document.filename }}</strong>
            <small>
              <span :class="`documents__status--${document.status}`">{{ labels[document.status] ?? document.status }}</span>
              <template v-if="document.job_progress != null && document.status !== 'ready'"> {{ document.job_progress }}%</template>
            </small>
          </span>
        </router-link>
        <details class="documents__menu">
          <summary :aria-label="`${document.filename} 操作`">
            <MoreHorizontal
              :size="17"
              aria-hidden="true"
            />
          </summary>
          <div>
            <button
              type="button"
              @click="$emit('download', document.id)"
            >
              <Download
                :size="15"
                aria-hidden="true"
              />下载
            </button>
            <button
              type="button"
              @click="$emit('reindex', document.id)"
            >
              <RefreshCw
                :size="15"
                aria-hidden="true"
              />重建索引
            </button>
            <button
              type="button"
              class="documents__delete"
              @click="$emit('delete', document.id)"
            >
              <Trash2
                :size="15"
                aria-hidden="true"
              />删除
            </button>
          </div>
        </details>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.documents { border: 1px solid var(--color-border-default); border-radius: var(--radius-lg); background: var(--color-bg-surface); }
.documents ul { margin: 0; padding: 0; list-style: none; }
.documents li { position: relative; display: flex; align-items: center; gap: var(--space-sm); min-height: 82px; padding: 4px 10px; border-bottom: 1px solid var(--color-border-subtle); }
.documents li:last-child { border-bottom: 0; }
.documents li:hover { background: var(--color-bg-elevated); }
.documents li:first-child { border-radius: var(--radius-lg) var(--radius-lg) 0 0; }
.documents li:last-child { border-radius: 0 0 var(--radius-lg) var(--radius-lg); }
.documents__file > svg { box-sizing: content-box; flex-shrink: 0; padding: 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-accent); background: var(--color-bg-elevated); }
.documents__file { min-width: 0; flex: 1; display: flex; align-items: center; gap: var(--space-md); padding: var(--space-sm); color: var(--color-text-primary); text-decoration: none; }
.documents__file > span { min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.documents__file strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: var(--text-sm); font-weight: var(--font-medium); }
.documents__file small { color: var(--color-text-muted); font-size: var(--text-xs); }
.documents__status--ready { color: var(--color-status-success-fg); }
.documents__status--failed { color: var(--color-status-error-fg); }
.documents__menu { position: relative; margin-right: var(--space-sm); }
.documents__menu summary { width: 30px; height: 30px; display: inline-flex; align-items: center; justify-content: center; border-radius: var(--radius-xs); color: var(--color-text-secondary); list-style: none; cursor: pointer; }
.documents__menu summary::-webkit-details-marker { display: none; }
.documents__menu summary:hover, .documents__menu[open] summary { background: var(--color-bg-hover); }
.documents__menu > div { position: absolute; top: 34px; right: 0; z-index: var(--z-popover); width: 132px; padding: var(--space-xs); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-sm); background: var(--color-bg-app); box-shadow: var(--shadow-md); }
.documents__menu button { width: 100%; min-height: 32px; display: flex; align-items: center; gap: var(--space-sm); padding: 0 var(--space-sm); border: 0; border-radius: var(--radius-xs); color: var(--color-text-primary); background: transparent; font-size: var(--text-sm); cursor: pointer; }
.documents__menu button:hover { background: var(--color-bg-hover); }
.documents__menu .documents__delete { color: var(--color-status-error-fg); }
.documents__empty { display: flex; flex-direction: column; align-items: center; gap: 12px; font-size: var(--text-xs); padding: var(--space-3xl) var(--space-lg); color: var(--color-text-muted); text-align: center; }
</style>
