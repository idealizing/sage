<script setup lang="ts">
/**
 * ChatInput — Chat 底部输入区(textarea + 上传 + send/abort)。
 *
 * Phase 3 改造:
 *  - icon-only 按钮(上传 / 发送 / 停止)改 IconButton 原语,`label` 必填
 *    自动落到 `aria-label` + `title`
 *  - textarea 套 `<label class="sr-only">` 给屏阅读器一个可读 label
 *  - `inject<any>('toast')` → `useToast()`(类型化 facade)
 *  - 上传失败的 catch 走 `useToast().error` + `getApiErrorMessage` 归一化
 *  - textarea 改用 Textarea 原语(autosize 已内置),受控 + 焦点态 token
 */
import { ref, computed } from 'vue'
import { fetchUploadImage } from '@/shared/api/oss'
import { useToast } from '@/shared/composables/useToast'
import { getApiErrorMessage } from '@/shared/utils/error'
import IconButton from '@/shared/components/IconButton.vue'
import Textarea from '@/shared/components/Textarea.vue'

const props = defineProps<{
  disabled?: boolean
  /** 检索范围标签(从 URL ?kbIds 传入),用于占位文案和提示条 */
  scopeLabel?: string | null
}>()

const emit = defineEmits<{
  send: [content: string, images?: string[]]
  abort: []
}>()

const toast = useToast()

const inputText = ref('')
const pendingImages = ref<Array<{ url: string; name: string }>>([])
const isFocused = ref(false)

const canSend = computed(
  () => (inputText.value.trim() || pendingImages.value.length > 0) && !props.disabled
)
const isStreaming = computed(() => !!props.disabled)

const fieldId = `sage-chat-input-${Math.random().toString(36).slice(2, 8)}`

function handleSubmit() {
  if (!canSend.value) return
  const text = inputText.value.trim()
  const images = pendingImages.value.map(img => img.url)
  emit('send', text, images.length > 0 ? images : undefined)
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
      toast.error('上传失败:未返回 URL')
    }
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '上传失败'))
  }
}

function handleFileSelect() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'image/*'
  input.onchange = (e: Event) => {
    const file = (e.target as HTMLInputElement).files?.[0]
    if (file) handleFileUpload(file)
    input.remove()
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
  <div class="sage-chat-input">
    <!-- KB 范围提示(从 URL ?kbIds 传入;无 KB 范围时显示"全工作空间") -->
    <div
      v-if="scopeLabel"
      class="sage-chat-input__scope"
    >
      <span
        class="sage-chat-input__scope-icon"
        aria-hidden="true"
      >🧠</span>
      <span class="sage-chat-input__scope-text">检索范围:{{ scopeLabel }}</span>
    </div>

    <!-- Pending images -->
    <ul
      v-if="pendingImages.length > 0"
      class="sage-chat-input__pending"
      :aria-label="`待发送图片 ${pendingImages.length} 张`"
    >
      <li
        v-for="(img, idx) in pendingImages"
        :key="idx"
        class="sage-chat-input__pending-item"
      >
        <img
          :src="img.url"
          :alt="img.name"
        >
        <button
          type="button"
          class="sage-chat-input__pending-remove"
          :aria-label="`移除待发送图片 ${idx + 1}`"
          @click="removePendingImage(idx)"
        >
          <span aria-hidden="true">×</span>
        </button>
      </li>
    </ul>

    <div
      class="sage-chat-input__box"
      :class="{ 'sage-chat-input__box--focused': isFocused }"
    >
      <label
        :for="fieldId"
        class="sr-only"
      >消息输入</label>
      <Textarea
        :id="fieldId"
        v-model="inputText"
        :placeholder="scopeLabel ? '基于此知识库提问…' : '输入消息...'"
        :disabled="disabled"
        :rows="1"
        :autosize="true"
        class="sage-chat-input__textarea"
        @keydown="handleKeydown"
        @focus="isFocused = true"
        @blur="isFocused = false"
        @paste="handlePaste"
      />
      <div class="sage-chat-input__actions">
        <IconButton
          label="上传图片"
          variant="ghost"
          size="md"
          :disabled="disabled"
          @click="handleFileSelect"
        >
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <rect
              x="3"
              y="3"
              width="18"
              height="18"
              rx="2"
              ry="2"
            />
            <circle
              cx="8.5"
              cy="8.5"
              r="1.5"
            />
            <polyline points="21 15 16 10 5 21" />
          </svg>
        </IconButton>
        <IconButton
          v-if="isStreaming"
          label="停止生成"
          variant="danger"
          size="md"
          @click="emit('abort')"
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="currentColor"
            aria-hidden="true"
          ><rect
            x="6"
            y="6"
            width="12"
            height="12"
            rx="2"
          /></svg>
        </IconButton>
        <IconButton
          v-else
          label="发送消息"
          variant="primary"
          size="md"
          :disabled="!canSend"
          @click="handleSubmit"
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path d="M22 2L11 13" /><path d="M22 2l-7 20-4-9-9-4 20-7z" />
          </svg>
        </IconButton>
      </div>
    </div>
    <p class="sage-chat-input__hint">
      {{ scopeLabel ? '回答将基于检索到的知识库内容' : 'Enter 发送, Shift+Enter 换行' }} · 可粘贴图片
    </p>
  </div>
</template>

<style lang="scss" scoped>
.sage-chat-input {
  padding: var(--space-md) 0;
  width: 100%;
}

.sage-chat-input__scope {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  background: var(--color-accent-subtle);
  color: var(--color-accent);
  border-radius: var(--radius-full);
  font-size: var(--text-xs);
  margin-bottom: var(--space-sm);
}

.sage-chat-input__scope-icon { font-size: 14px; }
.sage-chat-input__scope-text { font-weight: var(--font-medium); }

.sage-chat-input__pending {
  display: flex;
  gap: var(--space-sm);
  margin-bottom: var(--space-sm);
  flex-wrap: wrap;
  list-style: none;
  padding: 0;
}

.sage-chat-input__pending-item {
  position: relative;

  img {
    width: 60px;
    height: 60px;
    object-fit: cover;
    border-radius: var(--radius-sm);
    border: 1px solid var(--color-hairline);
  }
}

.sage-chat-input__pending-remove {
  position: absolute;
  top: -4px;
  right: -4px;
  width: 18px;
  height: 18px;
  border-radius: var(--radius-full);
  background: var(--color-status-error-fg);
  color: var(--color-text-on-accent);
  border: none;
  font-size: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  padding: 0;
  line-height: 1;
}

.sage-chat-input__box {
  display: flex;
  align-items: flex-end;
  gap: var(--space-sm);
  padding: var(--space-md);
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-xl);
  transition:
    border-color var(--transition-fast),
    box-shadow var(--transition-fast);

  &--focused {
    border-color: var(--color-border-focus);
    box-shadow: 0 0 0 3px var(--color-accent-subtle);
  }
}

.sage-chat-input__textarea {
  flex: 1;
  background: transparent;
  border: none;
  padding: 0;
  font-size: var(--text-base);
  min-height: 24px;
  max-height: 200px;

  /* Textarea 原语自带的 border/background 干掉,我们这里已经有外框 */
  :deep(.sage-textarea) {
    background: transparent;
    border: none;
    padding: 0;
    min-height: 24px;
    font-size: var(--text-base);
    line-height: var(--lh-base);

    &:focus { border: none; box-shadow: none; }
  }
}

.sage-chat-input__actions {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
  flex-shrink: 0;
}

.sage-chat-input__hint {
  text-align: center;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  margin: var(--space-xs) 0 0;
}
</style>
