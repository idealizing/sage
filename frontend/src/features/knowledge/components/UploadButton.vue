<script setup lang="ts">
import { useId } from 'vue'
import { Upload } from 'lucide-vue-next'

const emit = defineEmits<{ select: [files: File[]] }>()
const inputId = useId()

function selected(event: Event) {
  const input = event.currentTarget as HTMLInputElement
  emit('select', Array.from(input.files ?? []))
  input.value = ''
}
</script>

<template>
  <div class="upload-button">
    <input
      :id="inputId"
      type="file"
      multiple
      accept=".pdf,.docx,.pptx,.txt,.md,.markdown"
      aria-label="上传文档"
      @change="selected"
    >
    <label :for="inputId">
      <Upload
        :size="16"
        aria-hidden="true"
      />
      上传文档
    </label>
  </div>
</template>

<style scoped>
.upload-button { position: relative; }
.upload-button input { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.upload-button label { min-height: 38px; display: inline-flex; align-items: center; gap: 7px; padding: 0 14px; border: 1px solid var(--color-accent); border-radius: var(--radius-sm); color: var(--color-accent-fg); background: var(--color-accent); font-size: 14px; font-weight: 600; white-space: nowrap; cursor: pointer; }
.upload-button label:hover { background: var(--color-accent-hover); }
.upload-button input:focus-visible + label { box-shadow: var(--ring-focus); }
</style>
