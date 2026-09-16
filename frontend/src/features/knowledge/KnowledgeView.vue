<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, watch } from 'vue'
import { useDebounceFn, useDocumentVisibility } from '@vueuse/core'
import { X } from 'lucide-vue-next'
import { useKnowledgeStore } from './store'
import DocumentTable from './components/DocumentTable.vue'
import UploadButton from './components/UploadButton.vue'
import { Pagination } from '@/shared/components'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const knowledge = useKnowledgeStore()
const visibility = useDocumentVisibility()
watch(visibility, (state) => {
  if (state === 'visible') knowledge.resumePolling()
  else knowledge.stopPolling()
})
const modal = useModal()
const toast = useToast()

const uploadStatusLabels = {
  queued: '等待上传',
  uploading: '上传中',
  complete: '已完成',
  failed: '失败',
} as const

const hasFinishedUploads = computed(() => knowledge.uploadQueue.some(
  (task) => task.status === 'complete' || task.status === 'failed',
))

const reloadFromSearch = useDebounceFn(async () => {
  knowledge.page = 1
  try {
    await knowledge.loadDocuments()
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '文档加载失败'))
  }
}, 250)

async function changePage(page: number) {
  knowledge.page = page
  try {
    await knowledge.loadDocuments()
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '文档加载失败'))
  }
}

async function upload(files: File[]) {
  if (!files.length) return
  try {
    await knowledge.uploadFiles(files)
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '上传队列刷新失败'))
  }
}

async function remove(documentId: string) {
  if (!await modal.confirm('文档及其索引将被删除。', '删除文档', { danger: true })) return
  try {
    await knowledge.deleteDocument(documentId)
    toast.success('已加入删除队列')
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '删除失败'))
  }
}

async function reindex(documentId: string) {
  try {
    await knowledge.reindexDocument(documentId)
    toast.success('已加入重建队列')
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '重建失败'))
  }
}

async function download(documentId: string) {
  try {
    await knowledge.downloadDocument(documentId)
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '下载链接获取失败'))
  }
}

onMounted(async () => {
  if (visibility.value === 'visible') knowledge.resumePolling()
  try {
    await knowledge.refresh()
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '知识库加载失败'))
  }
})
onBeforeUnmount(() => knowledge.stopPolling())
</script>

<template>
  <div class="knowledge-page">
    <header class="knowledge-page__header">
      <div>
        <h1>知识库</h1>
      </div>
      <UploadButton @select="upload" />
    </header>

    <section
      v-if="knowledge.uploadQueue.length"
      class="knowledge-page__queue"
      aria-label="上传队列"
    >
      <button
        v-if="hasFinishedUploads"
        type="button"
        aria-label="清除已完成上传"
        class="knowledge-page__queue-clear"
        @click="knowledge.clearFinishedUploads"
      >
        <X
          :size="15"
          aria-hidden="true"
        />
      </button>
      <ul>
        <li
          v-for="task in knowledge.uploadQueue"
          :key="task.id"
        >
          <span>{{ task.file.name }}</span>
          <small :class="`queue--${task.status}`">{{ task.error || uploadStatusLabels[task.status] }}</small>
        </li>
      </ul>
    </section>

    <input
      v-if="knowledge.total > 0 || knowledge.search"
      v-model="knowledge.search"
      class="knowledge-page__search"
      type="search"
      placeholder="搜索文档"
      aria-label="搜索文档"
      @input="reloadFromSearch()"
    >

    <DocumentTable
      :documents="knowledge.documents"
      :loading="knowledge.isLoading && !knowledge.documents.length"
      @download="download"
      @reindex="reindex"
      @delete="remove"
    />
    <Pagination
      v-if="knowledge.total > knowledge.pageSize"
      class="knowledge-page__pagination"
      :page="knowledge.page"
      :total="knowledge.total"
      :page-size="knowledge.pageSize"
      @update:page="changePage"
    />
  </div>
</template>

<style scoped>
.knowledge-page { width: min(calc(100% - var(--page-inline-offset)), var(--page-detail-width)); margin: 0 auto; padding: 40px 0 var(--space-3xl); }
.knowledge-page__header { display: flex; align-items: center; justify-content: space-between; gap: var(--space-lg); margin-bottom: var(--space-xl); }
.knowledge-page__header h1 { margin: 0; color: var(--color-text-heading); font-size: clamp(22px, 2.4vw, 28px); font-weight: 500; letter-spacing: var(--tracking-heading); }
.knowledge-page__queue { position: relative; margin-bottom: var(--space-md); padding: var(--space-sm) 36px var(--space-sm) var(--space-md); border-radius: var(--radius-sm); background: var(--color-bg-surface); }
.knowledge-page__queue ul { margin: 0; padding: 0; list-style: none; }
.knowledge-page__queue li { display: flex; justify-content: space-between; gap: var(--space-md); padding: 3px 0; font-size: var(--text-sm); }
.knowledge-page__queue li span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.knowledge-page__queue small { flex: 0 0 auto; color: var(--color-text-muted); }
.knowledge-page__queue .queue--failed { color: var(--color-status-error-fg); }
.knowledge-page__queue .queue--complete { color: var(--color-status-success-fg); }
.knowledge-page__queue-clear { position: absolute; top: var(--space-sm); right: var(--space-sm); width: 24px; height: 24px; display: inline-flex; align-items: center; justify-content: center; border: 0; border-radius: var(--radius-xs); color: var(--color-text-muted); background: transparent; cursor: pointer; }
.knowledge-page__queue-clear:hover { background: var(--color-bg-hover); }
.knowledge-page__search { width: 100%; height: 36px; margin-bottom: var(--space-sm); padding: 0 var(--space-md); border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); }
.knowledge-page__pagination { justify-content: flex-end; margin-top: var(--space-md); }
@media (max-width: 767px) { .knowledge-page__header { align-items: flex-start; flex-direction: column; } }
</style>
