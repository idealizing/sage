<script setup lang="ts">
/**
 * MemoryDetailDrawer — 记忆详情抽屉壳。
 *
 * Phase 4 改造:
 *  - 退化为壳:开/关/标题由 Drawer 原语负责;a11y / focus trap / Esc
 *    / scrim 关闭全部走 Drawer 原语实现
 *  - 业务内容全在 MemoryDetailContent
 *  - key 变化 / 关闭时清 store state(避免下次打开闪现旧内容)
 */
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

// 关闭抽屉时清掉 store 里的 detail,避免下次开同一 key 闪现旧数据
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
    side="right"
    width="min(560px, 100vw)"
    @close="emit('close')"
  >
    <MemoryDetailContent
      :memory-key="memoryKey"
      @closed="emit('close')"
    />
  </Drawer>
</template>
