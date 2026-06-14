<script setup lang="ts">
/**
 * CopyButton — wraps `navigator.clipboard.writeText` with toast feedback.
 * Inlined into AgentKeyDialog per plan §P2 #5 (not over-componentized for MVP).
 * But kept as a separate file because the Agent detail page also reuses it
 * (the "copy Codex config" button on the overview tab).
 */
import { inject, ref } from 'vue'

const props = defineProps<{
  text: string
  /** Button label (default: "复制"). */
  label?: string
  /** Optional tooltip / aria-label. */
  title?: string
  /** Optional extra class for sizing. */
  size?: 'sm' | 'md'
}>()

const toastRef = inject<any>('toast')
const copied = ref(false)

async function onClick() {
  try {
    await navigator.clipboard.writeText(props.text)
    copied.value = true
    toastRef?.value?.success('已复制到剪贴板')
    setTimeout(() => { copied.value = false }, 1500)
  } catch {
    toastRef?.value?.error('复制失败，请手动选中')
  }
}
</script>

<template>
  <button
    class="copy-btn"
    :class="['copy-btn--' + (size || 'md'), { 'copy-btn--copied': copied }]"
    :title="title"
    @click="onClick"
  >
    <svg v-if="!copied" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
    </svg>
    <svg v-else width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <polyline points="20 6 9 17 4 12"></polyline>
    </svg>
    <span>{{ copied ? '已复制' : (label || '复制') }}</span>
  </button>
</template>

<style lang="scss" scoped>
.copy-btn {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  padding: var(--space-xs) var(--space-md);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  background: var(--sage-surface);
  color: var(--sage-text-primary);
  cursor: pointer;
  font-size: var(--text-sm);
  transition: background 0.15s;

  &:hover {
    background: var(--sage-surface-hover);
  }

  &--sm {
    padding: 2px var(--space-sm);
    font-size: var(--text-xs);
  }

  &--copied {
    border-color: var(--sage-success);
    color: var(--sage-success);
  }
}
</style>
