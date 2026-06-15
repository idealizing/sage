<script setup lang="ts">
import KBSearchPanel from '@/features/knowledge/components/KBSearchPanel.vue'

defineProps<{
  kbId: string
}>()
</script>

<template>
  <div class="search-test-tab">
    <p class="hint">
      不调用 LLM,直接查看混合检索结果。用于评估检索质量和调试。
    </p>
    <KBSearchPanel :kb-id="kbId" />
  </div>
</template>

<style lang="scss" scoped>
.search-test-tab { display: flex; flex-direction: column; gap: var(--space-md); }
.hint { margin: 0 0 var(--space-sm); font-size: var(--text-sm); color: var(--color-text-tertiary); }
</style>
