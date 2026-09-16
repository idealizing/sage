<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { ArrowUp, ImagePlus, Square, X } from 'lucide-vue-next'
import { fetchUploadImage } from '@/shared/api/oss'
import { useToast } from '@/shared/composables/useToast'
import { getApiErrorMessage } from '@/shared/utils/error'

const props = defineProps<{ streaming: boolean; disabled?: boolean }>()
const emit = defineEmits<{
  send: [content: string, images?: string[]]
  abort: []
}>()

const text = ref('')
const images = ref<Array<{ url: string; name: string }>>([])
const uploading = ref(false)
const fileInputId = useId()
const toast = useToast()
const canSend = computed(() =>
  !props.streaming && !props.disabled && !uploading.value && Boolean(text.value.trim() || images.value.length)
)

async function selectFile(event: Event) {
  const input = event.currentTarget as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  uploading.value = true
  try {
    const response = await fetchUploadImage(file)
    const url = response.data?.url
    if (!url) throw new Error('未返回图片地址')
    images.value.push({ url, name: file.name })
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '图片上传失败'))
  } finally {
    uploading.value = false
  }
}

function submit() {
  if (!canSend.value) return
  const content = text.value.trim() || '请分析这些图片'
  emit('send', content, images.value.length ? images.value.map((image) => image.url) : undefined)
  text.value = ''
  images.value = []
}

function keydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    submit()
  }
}
</script>

<template>
  <div class="composer">
    <ul
      v-if="images.length"
      class="composer__images"
      aria-label="待发送图片"
    >
      <li
        v-for="(image, index) in images"
        :key="image.url"
      >
        <img
          :src="image.url"
          :alt="image.name"
        >
        <button
          type="button"
          :aria-label="`移除 ${image.name}`"
          @click="images.splice(index, 1)"
        >
          <X
            :size="13"
            aria-hidden="true"
          />
        </button>
      </li>
    </ul>
    <div class="composer__box">
      <textarea
        v-model="text"
        rows="2"
        aria-label="消息"
        placeholder="输入消息…"
        :disabled="streaming || disabled"
        @keydown="keydown"
      />
      <div class="composer__actions">
        <input
          :id="fileInputId"
          class="composer__file"
          type="file"
          accept="image/*"
          :disabled="streaming || uploading || disabled"
          @change="selectFile"
        >
        <label
          :for="fileInputId"
          class="composer__action"
          :aria-label="uploading ? '正在上传图片' : '上传图片'"
        >
          <ImagePlus
            :size="19"
            aria-hidden="true"
          />
        </label>
        <span
          class="composer__keyboard"
          aria-hidden="true"
        >Shift + Enter 换行</span>
        <button
          v-if="streaming"
          type="button"
          class="composer__action composer__action--primary"
          aria-label="停止生成"
          @click="$emit('abort')"
        >
          <Square
            :size="13"
            fill="currentColor"
            aria-hidden="true"
          />
        </button>
        <button
          v-else
          type="button"
          class="composer__action composer__action--primary"
          :disabled="!canSend"
          aria-label="发送消息"
          @click="submit"
        >
          <ArrowUp
            :size="18"
            aria-hidden="true"
          />
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.composer { width: min(100%, var(--input-max-width)); margin: 0 auto; }
.composer__box { min-height: 126px; display: flex; flex-direction: column; gap: var(--space-sm); padding: 17px 14px 12px 18px; border: 1px solid var(--color-border-default); border-radius: 24px; background: var(--color-bg-app); box-shadow: var(--shadow-md); transition: border-color var(--transition-fast), box-shadow var(--transition-fast); }
.composer__box:focus-within { border-color: var(--color-accent); box-shadow: var(--shadow-input-focus); }
.composer textarea { width: 100%; min-height: 48px; max-height: 180px; resize: none; border: 0; outline: 0; padding: 0; color: var(--color-text-primary); background: transparent; font-size: 16px; line-height: var(--lh-base); field-sizing: content; }
.composer textarea:focus-visible { box-shadow: none; }
.composer__actions { width: 100%; display: flex; align-items: center; gap: var(--space-xs); }
.composer__mode { display: inline-flex; align-items: center; gap: 6px; margin-left: 4px; padding-left: 12px; border-left: 1px solid var(--color-border-default); color: var(--color-text-secondary); font: 13px / 1.5 var(--font-mono); }
.composer__mode svg { color: var(--color-accent); }
.composer__keyboard { margin-left: auto; margin-right: 10px; color: var(--color-text-muted); font-size: 12px; }
.composer__file { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.composer__file:focus-visible + .composer__action { box-shadow: var(--ring-focus); }
.composer__action { width: 36px; height: 36px; display: inline-flex; align-items: center; justify-content: center; border: 0; border-radius: var(--radius-full); color: var(--color-text-secondary); background: transparent; cursor: pointer; }
.composer__action:hover { background: var(--color-bg-hover); }
.composer__action--primary { color: var(--color-accent-fg); background: var(--color-accent); border-radius: var(--radius-sm); }
.composer__action--primary:hover { background: var(--color-accent-hover); }
.composer__action:disabled { opacity: var(--opacity-disabled); cursor: default; }
.composer__images { display: flex; gap: var(--space-sm); margin: 0 0 var(--space-sm); padding: 0; list-style: none; }
.composer__images li { position: relative; }
.composer__images img { width: 56px; height: 56px; object-fit: cover; border: 1px solid var(--color-border-subtle); border-radius: var(--radius-sm); }
.composer__images button { position: absolute; top: -5px; right: -5px; width: 20px; height: 20px; display: inline-flex; align-items: center; justify-content: center; border: 0; border-radius: var(--radius-full); color: var(--color-text-inverse); background: var(--color-text-primary); cursor: pointer; }
</style>
