<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useKnowledgeStore } from '@/features/knowledge/store'
import KBSearchPanel from '@/features/knowledge/components/KBSearchPanel.vue'

const route = useRoute()
const router = useRouter()
const store = useKnowledgeStore()

const kbId = computed(() => route.params.kbId as string)
const kb = computed(() => store.knowledgeBases.find(k => k.id === kbId.value))

onMounted(async () => {
  if (store.knowledgeBases.length === 0) {
    const wsId = (window as any).__currentWorkspaceId
    if (wsId) await store.fetchKBs(wsId)
  }
  store.clearKBSearch()
})

onUnmounted(() => {
  store.clearKBSearch()
})

function goBack() {
  router.push(`/knowledge/${kbId.value}`)
}
</script>

<template>
  <div class="kb-search-view">
    <div class="breadcrumb">
      <button class="bc-link" @click="goBack">← {{ kb?.name || '知识库' }}</button>
      <span class="bc-sep">/</span>
      <span class="bc-current">纯检索</span>
    </div>

    <div class="page-header">
      <h2>纯检索 · {{ kb?.name || '加载中' }}</h2>
      <p class="hint">不调用 LLM,直接查看混合检索结果。用于评估检索质量和调试。</p>
    </div>

    <KBSearchPanel :kb-id="kbId" />
  </div>
</template>

<style lang="scss" scoped>
.kb-search-view { max-width: 900px; margin: 0 auto; }

.breadcrumb {
  display: flex; align-items: center; gap: var(--space-sm);
  margin-bottom: var(--space-md); font-size: var(--text-sm);
}
.bc-link { background: transparent; border: none; cursor: pointer; color: var(--sage-accent-light); &:hover { text-decoration: underline; } }
.bc-sep { color: var(--sage-text-muted); }
.bc-current { color: var(--sage-text-primary); font-weight: var(--font-medium); }

.page-header { margin-bottom: var(--space-xl); }
.page-header h2 { margin: 0 0 4px; font-size: var(--text-xl); }
.hint { margin: 0; font-size: var(--text-sm); color: var(--sage-text-tertiary); }
</style>