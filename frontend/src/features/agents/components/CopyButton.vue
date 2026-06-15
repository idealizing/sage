<script setup lang="ts">
/**
 * CopyButton — wraps `navigator.clipboard.writeText` with toast feedback.
 *
 * Plan references:
 *  - P0:在 AgentKeyDialog / Agent detail 页复用 — 因此保留独立组件而非 inline
 *  - Phase 6:inject<any>('toast') → useToast()
 */
import { ref } from 'vue'
import { Button } from '@/shared/components'
import { useToast } from '@/shared/composables'

const props = defineProps<{
  text: string
  /** Button label (default: "复制"). */
  label?: string
  /** Optional tooltip / aria-label. */
  title?: string
  /** Optional extra class for sizing. */
  size?: 'sm' | 'md'
}>()

const toast = useToast()
const copied = ref(false)

async function onClick() {
  try {
    await navigator.clipboard.writeText(props.text)
    copied.value = true
    toast.success('已复制到剪贴板')
    setTimeout(() => { copied.value = false }, 1500)
  } catch {
    toast.error('复制失败,请手动选中')
  }
}
</script>

<template>
  <Button
    variant="secondary"
    :size="size || 'md'"
    :title="title"
    @click="onClick"
  >
    <template v-if="!copied">
      <svg
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        aria-hidden="true"
      >
        <rect
          x="9"
          y="9"
          width="13"
          height="13"
          rx="2"
          ry="2"
        />
        <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
      </svg>
    </template>
    <template v-else>
      <svg
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        aria-hidden="true"
      >
        <polyline points="20 6 9 17 4 12" />
      </svg>
    </template>
    {{ copied ? '已复制' : (label || '复制') }}
  </Button>
</template>
