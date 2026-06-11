<script setup lang="ts">
import { ref, watch, inject } from 'vue'
import { useAuthStore } from '@/features/auth/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import { fetchKnowledgeBases } from '@/features/knowledge/api'
import { fetchUploadImage } from '@/shared/api/oss'

const props = defineProps<{
  disabled?: boolean
}>()

const emit = defineEmits<{
  send: [content: string, images?: string[], ragKbId?: string]
  abort: []
}>()

const authStore = useAuthStore()
const workspaceStore = useWorkspaceStore()
const toastRef = inject<any>('toast')

const inputText = ref('')
const isFocused = ref(false)
const pendingImages = ref<Array<{ url: string; name: string }>>([])
const ragEnabled = ref(false)
const ragKbId = ref<string>('')
const knowledgeBases = ref<Array<{ id: string; name: string }>>([])

watch(ragEnabled, async (enabled) => {
  if (enabled) {
    if (!workspaceStore.currentWorkspace) {
      try { await workspaceStore.fetchWorkspaces() } catch { /* RAG 初始化静默失败 */ }
    }
    const wsId = workspaceStore.currentWorkspace?.id
    if (!wsId) { knowledgeBases.value = []; return }
    try {
      const list = await fetchKnowledgeBases(wsId)
      knowledgeBases.value = (list || []).map(kb => ({ id: kb.id, name: kb.name }))
    } catch { knowledgeBases.value = [] }
  }
})

function handleSubmit() {
  const text = inputText.value.trim()
  if ((!text && pendingImages.value.length === 0) || props.disabled) return
  const images = pendingImages.value.map(img => img.url)
  emit('send', text, images.length > 0 ? images : undefined, ragEnabled.value ? ragKbId.value : undefined)
  inputText.value = ''
  pendingImages.value = []
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    handleSubmit()
  }
}

async function handleFileUpload(file: File) {
  if (!file.type.startsWith('image/')) return
  try {
    const res = await fetchUploadImage(file)
    const url = res.data?.url
    if (url) {
      pendingImages.value.push({ url, name: file.name })
    } else {
      toastRef?.value?.error('上传失败：未返回 URL')
    }
  } catch (e: any) {
    toastRef?.value?.error(e.message || '上传失败')
  }
}

function handleFileSelect() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'image/*'
  input.onchange = (e: Event) => {
    const file = (e.target as HTMLInputElement).files?.[0]
    if (file) handleFileUpload(file)
  }
  input.click()
}

function handlePaste(e: ClipboardEvent) {
  const items = e.clipboardData?.items
  if (!items) return
  for (const item of items) {
    if (item.type.startsWith('image/')) {
      e.preventDefault()
      const file = item.getAsFile()
      if (file) handleFileUpload(file)
    }
  }
}

function removePendingImage(index: number) {
  pendingImages.value.splice(index, 1)
}
</script>

<template>
  <div class="chat-input-wrapper">
    <!-- RAG controls -->
    <div v-if="authStore.isAuthenticated" class="rag-controls">
      <label class="rag-toggle">
        <input type="checkbox" v-model="ragEnabled" />
        <span>RAG</span>
      </label>
      <select v-if="ragEnabled" v-model="ragKbId" class="rag-selector">
        <option value="">选择知识库</option>
        <option v-for="kb in knowledgeBases" :key="kb.id" :value="kb.id">{{ kb.name }}</option>
      </select>
    </div>

    <!-- Pending images -->
    <div v-if="pendingImages.length > 0" class="pending-images">
      <div v-for="(img, idx) in pendingImages" :key="idx" class="pending-image">
        <img :src="img.url" :alt="img.name" />
        <button class="pending-remove" @click="removePendingImage(idx)">&times;</button>
      </div>
    </div>

    <div class="chat-input-box" :class="{ focused: isFocused }">
      <textarea
        v-model="inputText"
        :disabled="disabled"
        placeholder="输入消息..."
        rows="1"
        @keydown="handleKeydown"
        @focus="isFocused = true"
        @blur="isFocused = false"
        @paste="handlePaste"
      />
      <div class="chat-input-actions">
        <button class="upload-btn" @click="handleFileSelect" title="上传图片">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <rect x="3" y="3" width="18" height="18" rx="2" ry="2"/>
            <circle cx="8.5" cy="8.5" r="1.5"/>
            <polyline points="21 15 16 10 5 21"/>
          </svg>
        </button>
        <button v-if="disabled" class="send-btn abort-btn" @click="emit('abort')">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>
        </button>
        <button v-else class="send-btn" :disabled="!inputText.trim() && pendingImages.length === 0" @click="handleSubmit">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M22 2L11 13"/><path d="M22 2l-7 20-4-9-9-4 20-7z"/>
          </svg>
        </button>
      </div>
    </div>
    <div class="chat-input-hint">Enter 发送, Shift+Enter 换行 | 可粘贴图片</div>
  </div>
</template>

<style lang="scss" scoped>
.chat-input-wrapper { padding: var(--space-md) 0; width: 100%; }

.rag-controls {
  display: flex; align-items: center; gap: var(--space-sm);
  margin-bottom: var(--space-sm);
}
.rag-toggle {
  display: flex; align-items: center; gap: 4px;
  font-size: var(--text-sm); cursor: pointer; color: var(--sage-text-secondary);
}
.rag-selector {
  padding: 4px 8px; background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
  color: var(--sage-text-primary); font-size: var(--text-xs);
}

.pending-images {
  display: flex; gap: var(--space-sm); margin-bottom: var(--space-sm); flex-wrap: wrap;
}
.pending-image {
  position: relative;
  img { width: 60px; height: 60px; object-fit: cover; border-radius: var(--radius-sm); }
}
.pending-remove {
  position: absolute; top: -4px; right: -4px;
  width: 18px; height: 18px; border-radius: 50%;
  background: var(--sage-error); color: white;
  font-size: 12px; display: flex; align-items: center; justify-content: center;
}

.chat-input-box {
  display: flex; align-items: flex-end; gap: var(--space-sm);
  padding: var(--space-md); background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-xl);
  transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
  &.focused { border-color: var(--sage-accent); box-shadow: 0 0 0 2px rgba(var(--sage-accent-rgb), 0.2); }
}

textarea {
  flex: 1; background: transparent; border: none; outline: none; resize: none;
  font-family: var(--font-sans); font-size: var(--text-base);
  color: var(--sage-text-primary); line-height: 1.5;
  max-height: 200px; min-height: 24px;
  &::placeholder { color: var(--sage-text-muted); }
  &:disabled { opacity: 0.6; }
}

.chat-input-actions { display: flex; align-items: center; gap: var(--space-xs); }

.upload-btn {
  display: flex; align-items: center; justify-content: center;
  width: 32px; height: 32px; border-radius: var(--radius-full);
  color: var(--sage-text-tertiary); transition: all var(--transition-fast);
  &:hover { color: var(--sage-text-primary); background: var(--sage-surface-hover); }
}

.send-btn {
  display: flex; align-items: center; justify-content: center;
  width: 32px; height: 32px; border-radius: var(--radius-full);
  background: var(--sage-accent); color: white; transition: all var(--transition-fast);
  &:hover:not(:disabled) { background: var(--sage-accent-light); }
  &:disabled { opacity: 0.4; cursor: not-allowed; }
}
.abort-btn { background: var(--sage-error); }

.chat-input-hint { text-align: center; font-size: var(--text-xs); color: var(--sage-text-muted); margin-top: var(--space-xs); }
</style>