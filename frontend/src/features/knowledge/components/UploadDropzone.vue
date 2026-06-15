<script setup lang="ts">
/**
 * UploadDropzone — 知识库文档上传区(拖拽 + 点击选择 + 队列展示)。
 *
 * Phase 5 改造:
 *  - dropzone div 加 aria-label(之前无)
 *  - hidden file input 关联 label(隐式但用 aria-label 描述)
 *  - queue 移除按钮:Button variant=ghost,加 aria-label
 *  - humanSize 走 shared/utils/format
 *  - 颜色 / 间距 / 圆角全部 token
 *  - 状态色走语义 token
 */
import { ref, computed } from 'vue'
import { useKnowledgeStore, type UploadTask } from '@/features/knowledge/store'
import { Button, IconButton } from '@/shared/components'
import { humanBytes } from '@/shared/utils/format'

const props = defineProps<{
  kbId: string
}>()

const store = useKnowledgeStore()
const isDragOver = ref(false)
const fileInput = ref<HTMLInputElement>()

const accept = '.pdf,.docx,.txt,.md,.html,.htm,.csv,.xlsx,.xls,.pptx,.ppt,.json'
const MAX_SIZE = 50 * 1024 * 1024  // 50MB
const ZONE_ID = `sage-upload-zone-${Math.random().toString(36).slice(2, 8)}`
const INPUT_ID = `sage-upload-input-${Math.random().toString(36).slice(2, 8)}`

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
  input.value = ''
}

function addFiles(files: File[]) {
  const valid: File[] = []
  for (const f of files) {
    if (f.size > MAX_SIZE) {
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
      :id="ZONE_ID"
      class="dropzone"
      :class="{ 'dropzone--drag-over': isDragOver, 'dropzone--has-active': activeCount > 0 }"
      role="button"
      tabindex="0"
      aria-label="拖拽文件到此处,或按 Enter 选择文件;支持 PDF / DOCX / TXT / Markdown / HTML / CSV / XLSX / PPTX / JSON,单文件 ≤ 50MB"
      :aria-describedby="`${ZONE_ID}-hint`"
      @dragenter="onDragEnter"
      @dragover="onDragOver"
      @dragleave="onDragLeave"
      @drop="onDrop"
      @click="openFilePicker"
      @keydown.enter="openFilePicker"
      @keydown.space.prevent="openFilePicker"
    >
      <div
        class="dropzone__icon"
        aria-hidden="true"
      >
        📤
      </div>
      <div class="dropzone__text">
        <strong>拖拽文件到此处,或<span class="dropzone__link">点击选择</span></strong>
        <small :id="`${ZONE_ID}-hint`">支持 PDF / DOCX / TXT / MD / HTML / CSV / XLSX / PPTX / JSON,单文件 ≤ 50MB,可一次选择多个</small>
      </div>
      <input
        :id="INPUT_ID"
        ref="fileInput"
        type="file"
        :accept="accept"
        multiple
        class="dropzone__input"
        :aria-label="'选择要上传的文件'"
        @change="onFileChange"
      >
    </div>

    <!-- Queue -->
    <div
      v-if="tasks.length > 0"
      class="upload-queue"
    >
      <div class="queue-header">
        <span class="queue-title">上传队列 ({{ activeCount }} 进行中,{{ completedCount }} 完成)</span>
        <Button
          variant="ghost"
          size="sm"
          :disabled="activeCount > 0"
          @click="store.clearFinishedUploads()"
        >
          清除已完成
        </Button>
      </div>
      <ul class="queue-list">
        <li
          v-for="t in tasks"
          :key="t.id"
          class="queue-item"
          :class="`queue-item--${t.status}`"
        >
          <span
            class="queue-item__icon"
            aria-hidden="true"
          >{{ fileIcon(t.file.name) }}</span>
          <div class="queue-item__info">
            <div
              class="queue-item__name"
              :title="t.file.name"
            >
              {{ t.file.name }}
            </div>
            <div class="queue-item__meta">
              <span>{{ humanBytes(t.file.size) }}</span>
              <span
                class="meta-dot"
                aria-hidden="true"
              >·</span>
              <span>{{ statusLabel(t) }}</span>
            </div>
            <div
              v-if="t.status === 'uploading' || t.status === 'success'"
              class="queue-item__progress"
            >
              <div class="progress-bar">
                <div
                  class="progress-fill"
                  :style="{ width: t.progress + '%' }"
                />
              </div>
              <span class="progress-text numeric">{{ t.progress }}%</span>
            </div>
            <div
              v-if="t.status === 'failed'"
              class="queue-item__error"
            >
              ⚠ {{ t.error }}
            </div>
          </div>
          <IconButton
            v-if="t.status === 'queued' || t.status === 'failed'"
            label="移除任务"
            variant="ghost"
            size="sm"
            @click.stop="cancelTask(t)"
          >
            ×
          </IconButton>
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
  background: var(--color-bg-surface);
  border: 2px dashed var(--color-border-default);
  border-radius: var(--radius-lg);
  cursor: pointer;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast);
  user-select: none;

  &:hover {
    border-color: var(--color-accent);
    background: var(--color-bg-hover);
  }

  &--drag-over {
    border-color: var(--color-accent);
    background: var(--color-accent-subtle);
  }

  &--has-active { border-style: solid; }
}
.dropzone__icon { font-size: 32px; flex-shrink: 0; }
.dropzone__text {
  flex: 1; display: flex; flex-direction: column; gap: 2px;
  strong { font-size: var(--text-base); color: var(--color-text-primary); font-weight: var(--font-semibold); }
  small { font-size: var(--text-xs); color: var(--color-text-tertiary); }
  .dropzone__link { color: var(--color-accent); margin: 0 4px; }
}
.dropzone__input {
  position: absolute;
  width: 1px; height: 1px;
  padding: 0; margin: -1px;
  overflow: hidden; clip: rect(0,0,0,0);
  border: 0;
}

.upload-queue {
  margin-top: var(--space-md);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  overflow: hidden;
}
.queue-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: var(--space-sm) var(--space-md);
  background: var(--color-bg-hover);
  font-size: var(--text-sm);
}
.queue-title { color: var(--color-text-secondary); }

.queue-list { list-style: none; padding: 0; margin: 0; }
.queue-item {
  display: flex; align-items: flex-start; gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-top: 1px solid var(--color-hairline);
  &--success .queue-item__icon { opacity: 0.7; }
  &--failed .queue-item__info { color: var(--color-status-error-fg); }
}
.queue-item__icon { font-size: 20px; flex-shrink: 0; line-height: 1.5; }
.queue-item__info { flex: 1; min-width: 0; }
.queue-item__name {
  font-size: var(--text-sm); color: var(--color-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.queue-item__meta {
  display: flex; gap: 6px;
  font-size: var(--text-xs); color: var(--color-text-tertiary);
  margin-top: 2px;
}
.meta-dot { color: var(--color-text-muted); }

.queue-item__progress {
  display: flex; align-items: center; gap: 6px;
  margin-top: 4px;
}
.progress-bar {
  flex: 1; height: 4px;
  background: var(--color-bg-active);
  border-radius: 2px;
  overflow: hidden;
}
.progress-fill {
  height: 100%;
  background: var(--color-accent);
  transition: width 0.2s ease;
}
.progress-text {
  font-size: var(--text-xs);
  color: var(--color-accent);
  min-width: 36px;
}
.queue-item__error {
  font-size: var(--text-xs);
  margin-top: 4px;
  color: var(--color-status-error-fg);
}
</style>
