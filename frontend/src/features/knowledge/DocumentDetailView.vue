<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, Download, FileText, RefreshCw, Trash2 } from 'lucide-vue-next'
import { useKnowledgeStore } from './store'
import { humanBytes } from '@/shared/utils/format'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const route = useRoute()
const router = useRouter()
const knowledge = useKnowledgeStore()
const modal = useModal()
const toast = useToast()
const documentId = computed(() => String(route.params.id))

async function reindex() {
  await knowledge.reindexDocument(documentId.value)
  await knowledge.loadDocument(documentId.value)
  toast.success('已加入重建队列')
}

async function remove() {
  if (!await modal.confirm('文档及其索引将被删除。', '删除文档', { danger: true })) return
  await knowledge.deleteDocument(documentId.value)
  await router.replace('/knowledge')
}

onMounted(async () => {
  try {
    await knowledge.loadDocument(documentId.value)
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '文档加载失败'))
    await router.replace('/knowledge')
  }
})
</script>

<template>
  <div class="document-page">
    <button
      type="button"
      class="document-page__back"
      @click="router.push('/knowledge')"
    >
      <ArrowLeft
        :size="17"
        aria-hidden="true"
      /> 返回知识库
    </button>
    <template v-if="knowledge.currentDocument">
      <header>
        <span class="document-page__icon"><FileText
          :size="24"
          aria-hidden="true"
        /></span>
        <div><h1>{{ knowledge.currentDocument.filename }}</h1><p>{{ knowledge.currentDocument.file_type.toUpperCase() }} · {{ humanBytes(knowledge.currentDocument.file_size) }}</p></div>
        <div class="document-page__actions">
          <button
            type="button"
            @click="knowledge.downloadDocument(documentId)"
          >
            <Download
              :size="16"
              aria-hidden="true"
            />下载
          </button>
          <button
            type="button"
            @click="reindex"
          >
            <RefreshCw
              :size="16"
              aria-hidden="true"
            />重建索引
          </button>
          <button
            type="button"
            class="danger"
            @click="remove"
          >
            <Trash2
              :size="16"
              aria-hidden="true"
            />删除
          </button>
        </div>
      </header>
      <details class="document-page__details disclosure">
        <summary>文档详情</summary>
        <dl>
          <div><dt>处理状态</dt><dd>{{ knowledge.currentDocument.status }}</dd></div>
          <div><dt>页数</dt><dd>{{ knowledge.currentDocument.page_count ?? '—' }}</dd></div>
          <div><dt>分块数量</dt><dd>{{ knowledge.currentDocument.chunk_count }}</dd></div>
          <div><dt>更新时间</dt><dd>{{ new Date(knowledge.currentDocument.updated_at).toLocaleString() }}</dd></div>
        </dl>
      </details>
      <p
        v-if="knowledge.currentDocument.error_message"
        class="document-page__error"
      >
        {{ knowledge.currentDocument.error_message }}
      </p>
    </template>
  </div>
</template>

<style scoped>
.document-page { width: min(calc(100% - var(--page-inline-offset)), var(--page-detail-width)); margin: 0 auto; padding: var(--space-xl) 0; }
.document-page__back { display: inline-flex; align-items: center; gap: var(--space-xs); margin-bottom: var(--space-lg); padding: 0; border: 0; color: var(--color-text-secondary); background: transparent; cursor: pointer; }
.document-page > header { display: flex; align-items: center; gap: var(--space-md); }
.document-page__icon { width: 40px; height: 40px; display: inline-flex; align-items: center; justify-content: center; border-radius: var(--radius-md); color: var(--color-accent); background: var(--color-accent-subtle); }
.document-page h1 { margin: 0; font-size: var(--text-xl); }
.document-page header p { margin: 2px 0 0; color: var(--color-text-muted); font-size: var(--text-sm); }
.document-page__actions { margin-left: auto; display: flex; gap: var(--space-xs); }
.document-page__actions button { display: inline-flex; align-items: center; gap: 6px; min-height: 34px; padding: 0 10px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); cursor: pointer; }
.document-page__actions button:hover { background: var(--color-bg-hover); }
.document-page__actions .danger { color: var(--color-status-error-fg); }
.document-page__details { margin-top: var(--space-xl); padding: var(--space-lg); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); }
.document-page__details h2 { margin: 0 0 var(--space-lg); font-size: var(--text-md); }
.document-page__details dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: var(--space-lg); margin: 0; }
.document-page__details dt { color: var(--color-text-muted); font-size: var(--text-xs); }
.document-page__details dd { margin: 4px 0 0; color: var(--color-text-primary); }
.document-page__error { padding: var(--space-md); color: var(--color-status-error-fg); background: var(--color-status-error-bg); border-radius: var(--radius-sm); }
</style>
