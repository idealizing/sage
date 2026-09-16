<script setup lang="ts">
import { ref } from 'vue'
import { Check, Copy } from 'lucide-vue-next'
import { Button } from '@/shared/components'
import { useToast } from '@/shared/composables'

const props = defineProps<{
  text: string
  label?: string
  size?: 'sm' | 'md'
}>()

const toast = useToast()
const copied = ref(false)

async function onClick() {
  try {
    await navigator.clipboard.writeText(props.text)
    copied.value = true
    setTimeout(() => { copied.value = false }, 1500)
  } catch (error: unknown) {
    console.warn('Clipboard write failed.', error)
    toast.error('复制失败，请手动选择')
  }
}
</script>

<template>
  <Button
    variant="secondary"
    :size="size || 'md'"
    @click="onClick"
  >
    <Copy
      v-if="!copied"
      :size="14"
      aria-hidden="true"
    />
    <Check
      v-else
      :size="14"
      aria-hidden="true"
    />
    {{ copied ? '已复制' : (label || '复制') }}
  </Button>
</template>
