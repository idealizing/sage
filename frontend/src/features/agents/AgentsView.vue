<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Bot, Plus, Wrench } from 'lucide-vue-next'
import { useAgentsStore } from './store'
import AgentCard from './components/AgentCard.vue'
import McpServersPanel from './components/McpServersPanel.vue'
import { EmptyState } from '@/shared/components'
import { useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const route = useRoute()
const router = useRouter()
const agents = useAgentsStore()
const toast = useToast()
const tab = computed(() => route.query.tab === 'mcp' ? 'mcp' : 'agents')

function setTab(value: 'agents' | 'mcp') {
  void router.replace({ path: '/agents', query: value === 'mcp' ? { tab: 'mcp' } : {} })
}

onMounted(async () => {
  try {
    await agents.loadAgents()
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, 'Agent 列表加载失败'))
  }
})
</script>

<template>
  <div class="agents-page">
    <header class="agents-page__header">
      <div>
        <h1>Agent / MCP</h1>
      </div>
      <button
        v-if="tab === 'agents'"
        type="button"
        @click="router.push('/agents/new')"
      >
        <Plus
          :size="17"
          aria-hidden="true"
        />创建 Agent
      </button>
    </header>
    <div
      class="agents-page__tabs"
      role="tablist"
      aria-label="Agent 与 MCP"
    >
      <button
        type="button"
        role="tab"
        :aria-selected="tab === 'agents'"
        @click="setTab('agents')"
      >
        <Bot
          :size="17"
          aria-hidden="true"
        />Agents
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="tab === 'mcp'"
        @click="setTab('mcp')"
      >
        <Wrench
          :size="17"
          aria-hidden="true"
        />MCP 工具
      </button>
    </div>
    <section
      v-if="tab === 'agents'"
      class="agents-page__content"
    >
      <div
        v-if="agents.isLoadingAgents"
        class="agents-page__empty"
      >
        正在加载…
      </div>
      <div
        v-else-if="!agents.agents.length"
        class="agents-page__empty-state"
      >
        <EmptyState title="还没有 Agent" />
      </div>
      <div
        v-else
        class="agents-page__grid"
      >
        <AgentCard
          v-for="agent in agents.agents"
          :key="agent.id"
          :agent="agent"
        />
      </div>
    </section>
    <McpServersPanel
      v-else
      class="agents-page__content"
    />
  </div>
</template>

<style scoped>
.agents-page { width: min(calc(100% - var(--page-inline-offset)), var(--page-max-width)); margin: 0 auto; padding: 40px 0 var(--space-3xl); }
.agents-page__header { display: flex; align-items: center; justify-content: space-between; gap: var(--space-lg); }
.agents-page__header h1 { margin: 0; color: var(--color-text-heading); font-size: clamp(22px, 2.4vw, 28px); font-weight: 500; letter-spacing: var(--tracking-heading); }
.agents-page__header > button { min-height: 38px; display: inline-flex; align-items: center; gap: 7px; padding: 0 14px; border: 0; border-radius: var(--radius-sm); color: var(--color-accent-fg); background: var(--color-accent); font-size: 14px; font-weight: 600; white-space: nowrap; cursor: pointer; }
.agents-page__tabs { display: flex; gap: var(--space-lg); margin-top: var(--space-lg); border-bottom: 1px solid var(--color-border-subtle); }
.agents-page__tabs button { display: inline-flex; align-items: center; gap: var(--space-xs); padding: 8px 2px; border: 0; border-bottom: 2px solid transparent; color: var(--color-text-secondary); background: transparent; cursor: pointer; }
.agents-page__tabs button[aria-selected='true'] { border-color: var(--color-accent); color: var(--color-accent); }
.agents-page__content { margin-top: var(--space-lg); }
.agents-page__grid { display: grid; grid-template-columns: 1fr; gap: var(--space-lg); }
.agents-page__empty { min-height: 160px; display: flex; align-items: center; justify-content: center; color: var(--color-text-muted); }
.agents-page__empty-state { min-height: 160px; }
@media (max-width: 767px) { .agents-page__header { align-items: flex-start; flex-direction: column; } }
</style>
