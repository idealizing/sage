<script setup lang="ts">
import { watch } from 'vue'
import { Drawer } from '@/shared/components'
import { useMemoryStore } from '@/features/memory/store'
import MemoryDetailContent from '@/features/memory/components/MemoryDetailContent.vue'

const props = defineProps<{
  open: boolean
  memoryKey: string | null
}>()

const emit = defineEmits<{
  close: []
}>()

const memoryStore = useMemoryStore()

watch(
  () => props.open,
  (v) => {
    if (!v) memoryStore.clearDetail()
  }
)
</script>

<template>
  <Drawer
    :open="open"
    title="记忆详情"
    @close="emit('close')"
  >
    <MemoryDetailContent
      :memory-key="memoryKey"
      @closed="emit('close')"
    />
  </Drawer>
</template>
