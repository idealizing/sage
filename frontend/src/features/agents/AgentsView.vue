<script setup lang="ts">
/**
 * /agents — Agent 管理主页
 *
 * Two tabs (query string driven):
 *   ?tab=connected (default) — 接入 Sage: list of agents + new button
 *   ?tab=tools                — 外部工具: embeds the existing McpView
 *
 * "Activity log" tab was deferred per plan §P2 #1 (backend aggregation
 * is not yet implemented).
 */
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAgentsStore } from '@/features/agents/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import AgentCard from '@/features/agents/components/AgentCard.vue'
import McpView from '@/features/mcp/McpView.vue'

const route = useRoute()
const router = useRouter()
const store = useAgentsStore()
const workspace = useWorkspaceStore()

type Tab = 'connected' | 'tools'
const tab = computed<Tab>(() => {
  const t = (route.query.tab as string) || 'connected'
  return t === 'tools' ? 'tools' : 'connected'
})

const denied = computed(() => route.query.denied === '1')

function switchTab(t: Tab) {
  router.replace({ query: { ...route.query, tab: t } })
}

async function reload() {
  if (workspace.currentWorkspace) {
    await store.loadAgents(workspace.currentWorkspace.id)
  }
}

onMounted(reload)
watch(() => workspace.currentWorkspace?.id, reload)
</script>

<template>
  <div class="agents-view">
    <!-- Access denied banner (P1 #6) -->
    <div v-if="denied" class="agents-denied">
      <div class="agents-denied__icon">⚠️</div>
      <h2>需要 admin 权限</h2>
      <p>该工作空间需要 owner 或 admin 角色才能管理 Agent。请联系你的工作空间管理员。</p>
    </div>

    <template v-else>
      <header class="agents-header">
        <h1>Agent 管理</h1>
        <p class="agents-header__sub">
          连接 Codex、Claude 或自研 Agent，让它们使用 Sage 的知识库与记忆。
        </p>
        <nav class="agents-tabs">
          <button
            class="agents-tab"
            :class="{ 'agents-tab--active': tab === 'connected' }"
            @click="switchTab('connected')"
          >接入 Sage</button>
          <button
            class="agents-tab"
            :class="{ 'agents-tab--active': tab === 'tools' }"
            @click="switchTab('tools')"
          >外部工具</button>
        </nav>
      </header>

      <!-- Tab 1: 接入 Sage (default) -->
      <section v-if="tab === 'connected'" class="agents-connected">
        <div v-if="store.isLoadingAgents" class="agents-loading">加载中…</div>
        <div v-else-if="store.agents.length === 0" class="agents-empty">
          <div class="agents-empty__icon">🤖</div>
          <h2>还没有 Agent</h2>
          <p>连接 Codex、Claude Desktop 或自研 Agent，让它们使用 Sage 的知识与记忆。</p>
          <button class="agents-empty__cta" @click="router.push('/agents/new')">
            连接新 Agent
          </button>
        </div>
        <div v-else class="agents-grid">
          <AgentCard
            v-for="agent in store.agents"
            :key="agent.id"
            :agent="agent"
          />
        </div>
      </section>

      <!-- Tab 2: 外部工具 (embeds existing McpView) -->
      <section v-else class="agents-tools">
        <div class="agents-tools__notice">
          外部工具当前仅供 Sage Chat 使用。外部 Agent 暂时只能使用 Sage 的知识库和记忆能力。
        </div>
        <McpView />
      </section>
    </template>
  </div>
</template>

<style lang="scss" scoped>
.agents-view {
  max-width: 1100px;
  margin: 0 auto;
}

.agents-header {
  margin-bottom: var(--space-xl);

  h1 {
    font-size: var(--text-2xl);
    margin-bottom: var(--space-sm);
  }

  &__sub {
    color: var(--sage-text-secondary);
    font-size: var(--text-base);
    margin-bottom: var(--space-lg);
  }
}

.agents-tabs {
  display: flex;
  gap: var(--space-xs);
  border-bottom: 1px solid var(--sage-surface-active);
}

.agents-tab {
  padding: var(--space-sm) var(--space-lg);
  border: none;
  background: transparent;
  color: var(--sage-text-secondary);
  font-size: var(--text-base);
  cursor: pointer;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;

  &--active {
    color: var(--sage-text-primary);
    border-bottom-color: var(--sage-accent);
  }
}

.agents-connected {
  padding-top: var(--space-xl);
}

.agents-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--space-lg);
}

.agents-loading {
  text-align: center;
  color: var(--sage-text-secondary);
  padding: var(--space-3xl);
}

.agents-empty {
  text-align: center;
  padding: var(--space-3xl) var(--space-xl);
  background: var(--sage-surface);
  border: 1px dashed var(--sage-surface-active);
  border-radius: var(--radius-lg);

  &__icon {
    font-size: 48px;
    margin-bottom: var(--space-md);
  }

  h2 {
    font-size: var(--text-xl);
    margin-bottom: var(--space-sm);
  }

  p {
    color: var(--sage-text-secondary);
    margin-bottom: var(--space-lg);
  }

  &__cta {
    background: var(--sage-accent);
    color: white;
    border: none;
    padding: var(--space-sm) var(--space-xl);
    border-radius: var(--radius-md);
    font-size: var(--text-base);
    cursor: pointer;

    &:hover { background: var(--sage-accent-light); }
  }
}

.agents-tools {
  padding-top: var(--space-md);

  &__notice {
    background: var(--sage-surface);
    border-left: 3px solid var(--sage-info);
    padding: var(--space-sm) var(--space-md);
    color: var(--sage-text-tertiary);
    font-size: var(--text-sm);
    margin-bottom: var(--space-md);
    border-radius: 0 var(--radius-md) var(--radius-md) 0;
  }
}

.agents-denied {
  text-align: center;
  padding: var(--space-3xl) var(--space-xl);
  background: var(--sage-surface);
  border-radius: var(--radius-lg);
  border: 1px solid var(--sage-warning);

  &__icon {
    font-size: 48px;
    margin-bottom: var(--space-md);
  }

  h2 {
    color: var(--sage-warning);
    margin-bottom: var(--space-md);
  }

  p {
    color: var(--sage-text-secondary);
  }
}
</style>
