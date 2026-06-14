<script setup lang="ts">
import { ref, computed } from 'vue'
import { useKnowledgeStore, type UploadTask } from '@/features/knowledge/store'

const props = defineProps<{
  kbId: string
}>()

const store = useKnowledgeStore()
const isDragOver = ref(false)
const fileInput = ref<HTMLInputElement>()

const accept = '.pdf,.docx,.txt,.md,.html,.htm,.csv,.xlsx,.xls,.pptx,.ppt,.json'
const maxSize = 50 * 1024 * 1024  // 50MB 单文件

const tasks = computed(() => store.uploadQueue)
const activeCount = computed(() =>
  tasks.value.filter(t => t.status === 'uploading' || t.status === 'queued').length
)
const completedCount = computed(() =>
  tasks.value.filter(t => t.status === 'success' || t.status === 'failed').length
)

function onDragEnter(e: DragEvent) {
  e.preventDefault()
  isDragOver.value = true
}
function onDragOver(e: DragEvent) {
  e.preventDefault()
  isDragOver.value = true
}
function onDragLeave(e: DragEvent) {
  e.preventDefault()
  // 只有真正离开 dropzone(不是进入子元素)才取消高亮
  if (!e.relatedTarget || !(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) {
    isDragOver.value = false
  }
}
function onDrop(e: DragEvent) {
  e.preventDefault()
  isDragOver.value = false
  const files = e.dataTransfer?.files
  if (!files || files.length === 0) return
  addFiles(Array.from(files))
}

function openFilePicker() {
  fileInput.value?.click()
}
function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  if (!input.files) return
  addFiles(Array.from(input.files))
  input.value = ''  // 允许同名重选
}

function addFiles(files: File[]) {
  const valid: File[] = []
  for (const f of files) {
    if (f.size > maxSize) {
      console.warn(`[upload] skip ${f.name}: exceeds 50MB`)
      continue
    }
    valid.push(f)
  }
  if (valid.length > 0) {
    store.enqueueUploads(props.kbId, valid)
  }
}

function cancelTask(t: UploadTask) {
  store.cancelUpload(t.id)
}

function fileIcon(name: string): string {
  const ext = name.split('.').pop()?.toLowerCase() || ''
  if (['pdf'].includes(ext)) return '📕'
  if (['doc', 'docx'].includes(ext)) return '📘'
  if (['xls', 'xlsx', 'csv'].includes(ext)) return '📗'
  if (['ppt', 'pptx'].includes(ext)) return '📙'
  if (['md', 'markdown'].includes(ext)) return '📝'
  if (['html', 'htm'].includes(ext)) return '🌐'
  if (['json'].includes(ext)) return '🔧'
  return '📄'
}

function humanSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

function statusLabel(t: UploadTask): string {
  if (t.status === 'queued') return '等待中'
  if (t.status === 'uploading') return '上传中'
  if (t.status === 'success') return '已上传'
  return '失败'
}
</script>

<template>
  <div class="upload-section">
    <!-- Dropzone -->
    <div
      class="dropzone"
      :class="{ 'drag-over': isDragOver, 'has-active': activeCount > 0 }"
      @dragenter="onDragEnter"
      @dragover="onDragOver"
      @dragleave="onDragLeave"
      @drop="onDrop"
      @click="openFilePicker"
      role="button"
      tabindex="0"
      @keydown.enter="openFilePicker"
      @keydown.space.prevent="openFilePicker"
    >
      <div class="dropzone-icon">📤</div>
      <div class="dropzone-text">
        <strong>拖拽文件到此处,或<span class="link">点击选择</span></strong>
        <small>支持 PDF / DOCX / TXT / MD / HTML / CSV / XLSX / PPTX / JSON,单文件 ≤ 50MB,可一次选择多个</small>
      </div>
      <input
        ref="fileInput"
        type="file"
        :accept="accept"
        multiple
        hidden
        @change="onFileChange"
      />
    </div>

    <!-- Queue -->
    <div v-if="tasks.length > 0" class="upload-queue">
      <div class="queue-header">
        <span class="queue-title">上传队列 ({{ activeCount }} 进行中,{{ completedCount }} 完成)</span>
        <button class="queue-clear" :disabled="activeCount > 0" @click="store.clearFinishedUploads()">
          清除已完成
        </button>
      </div>
      <ul class="queue-list">
        <li v-for="t in tasks" :key="t.id" class="queue-item" :class="`status-${t.status}`">
          <span class="item-icon">{{ fileIcon(t.file.name) }}</span>
          <div class="item-info">
            <div class="item-name" :title="t.file.name">{{ t.file.name }}</div>
            <div class="item-meta">
              <span>{{ humanSize(t.file.size) }}</span>
              <span class="meta-dot">·</span>
              <span>{{ statusLabel(t) }}</span>
            </div>
            <div v-if="t.status === 'uploading' || t.status === 'success'" class="item-progress">
              <div class="progress-bar">
                <div class="progress-fill" :style="{ width: t.progress + '%' }" />
              </div>
              <span class="progress-text">{{ t.progress }}%</span>
            </div>
            <div v-if="t.status === 'failed'" class="item-error">⚠ {{ t.error }}</div>
          </div>
          <button
            v-if="t.status === 'queued' || t.status === 'failed'"
            class="item-cancel"
            title="移除"
            @click.stop="cancelTask(t)"
          >
            ×
          </button>
        </li>
      </ul>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.upload-section { width: 100%; }

.dropzone {
  display: flex; align-items: center; gap: var(--space-md);
  padding: var(--space-xl);
  background: var(--sage-surface);
  border: 2px dashed var(--sage-surface-active);
  border-radius: var(--radius-lg);
  cursor: pointer;
  transition: all var(--transition-fast);
  user-select: none;

  &:hover {
    border-color: var(--sage-accent);
    background: var(--sage-surface-hover);
  }
  &.drag-over {
    border-color: var(--sage-accent);
    background: rgba(var(--sage-accent-rgb), 0.06);
    transform: scale(1.005);
  }
  &.has-active { border-style: solid; }
}
.dropzone-icon { font-size: 32px; flex-shrink: 0; }
.dropzone-text {
  flex: 1; display: flex; flex-direction: column; gap: 2px;
  strong { font-size: var(--text-base); color: var(--sage-text-primary); font-weight: var(--font-semibold); }
  small { font-size: var(--text-xs); color: var(--sage-text-tertiary); }
  .link { color: var(--sage-accent-light); margin: 0 4px; }
}

.upload-queue {
  margin-top: var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  overflow: hidden;
}
.queue-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: var(--space-sm) var(--space-md);
  background: var(--sage-surface-hover);
  font-size: var(--text-sm);
}
.queue-title { color: var(--sage-text-secondary); }
.queue-clear {
  padding: 2px 8px; font-size: var(--text-xs);
  background: transparent; color: var(--sage-text-tertiary); cursor: pointer;
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
  &:hover:not(:disabled) { color: var(--sage-error); border-color: var(--sage-error); }
  &:disabled { opacity: 0.4; cursor: not-allowed; }
}
.queue-list { list-style: none; padding: 0; margin: 0; }
.queue-item {
  display: flex; align-items: flex-start; gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-top: 1px solid var(--sage-surface-active);
  &.status-success .item-icon { filter: grayscale(0.3); }
  &.status-failed .item-info { color: var(--sage-error); }
}
.item-icon { font-size: 20px; flex-shrink: 0; line-height: 1.5; }
.item-info { flex: 1; min-width: 0; }
.item-name {
  font-size: var(--text-sm); color: var(--sage-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.item-meta {
  display: flex; gap: 6px;
  font-size: var(--text-xs); color: var(--sage-text-tertiary);
  margin-top: 2px;
}
.meta-dot { color: var(--sage-text-muted); }
.item-progress {
  display: flex; align-items: center; gap: 6px;
  margin-top: 4px;
}
.progress-bar {
  flex: 1; height: 4px; background: var(--sage-surface-active);
  border-radius: 2px; overflow: hidden;
}
.progress-fill {
  height: 100%; background: var(--sage-accent);
  transition: width 0.2s ease;
}
.progress-text {
  font-size: var(--text-xs); color: var(--sage-accent-light);
  font-variant-numeric: tabular-nums; min-width: 36px;
}
.item-error {
  font-size: var(--text-xs); margin-top: 4px;
  color: var(--sage-error);
}
.item-cancel {
  width: 24px; height: 24px; border-radius: 50%;
  background: var(--sage-surface-active); color: var(--sage-text-secondary);
  border: none; cursor: pointer; font-size: 16px; line-height: 1;
  display: flex; align-items: center; justify-content: center;
  &:hover { background: var(--sage-error); color: white; }
}
</style>