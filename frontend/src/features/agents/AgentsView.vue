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
 *
 * Phase 6 改造:
 *  - 自实现 .agents-tab → Tabs 原语(方向键导航、ARIA 正确)
 *  - 自实现 .agents-denied 横幅 → Alert variant=warning
 *  - 自实现 .agents-empty → EmptyState + Button variant=primary
 *  - 自实现 .agents-tools__notice 横幅 → Alert variant=info
 *  - 颜色 / 间距 / 圆角 / 字体 token 化
 */
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAgentsStore } from '@/features/agents/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import { Tabs, EmptyState, Alert, Button } from '@/shared/components'
import type { TabItem } from '@/shared/components'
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

const tabs: TabItem[] = [
  { value: 'connected', label: '接入 Sage' },
  { value: 'tools', label: '外部工具' },
]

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
    <Alert
      v-if="denied"
      variant="warning"
      title="需要 admin 权限"
    >
      该工作空间需要 owner 或 admin 角色才能管理 Agent。请联系你的工作空间管理员。
    </Alert>

    <template v-else>
      <header class="agents-header">
        <h1>Agent 管理</h1>
        <p class="agents-header__sub">
          连接 Codex、Claude 或自研 Agent,让它们使用 Sage 的知识库与记忆。
        </p>
      </header>

      <Tabs
        :model-value="tab"
        :items="tabs"
        aria-label="Agent 管理子页"
        @update:model-value="(v) => switchTab(v as Tab)"
      />

      <!-- Tab 1: 接入 Sage (default) -->
      <section
        v-if="tab === 'connected'"
        class="agents-connected"
      >
        <EmptyState
          v-if="store.isLoadingAgents"
          title="加载中…"
        />
        <EmptyState
          v-else-if="store.agents.length === 0"
          title="还没有 Agent"
          description="连接 Codex、Claude Desktop 或自研 Agent,让它们使用 Sage 的知识与记忆。"
        >
          <template #icon>
            <span
              class="agents-empty__icon"
              aria-hidden="true"
            >🤖</span>
          </template>
          <Button
            variant="primary"
            size="md"
            @click="router.push('/agents/new')"
          >
            连接新 Agent
          </Button>
        </EmptyState>
        <div
          v-else
          class="agents-grid"
        >
          <AgentCard
            v-for="agent in store.agents"
            :key="agent.id"
            :agent="agent"
          />
        </div>
      </section>

      <!-- Tab 2: 外部工具 (embeds existing McpView) -->
      <section
        v-else
        class="agents-tools"
      >
        <Alert variant="info">
          外部工具当前仅供 Sage Chat 使用。外部 Agent 暂时只能使用 Sage 的知识库和记忆能力。
        </Alert>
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
  margin-bottom: var(--space-lg);

  h1 {
    font-size: var(--text-2xl);
    margin: 0 0 var(--space-xs);
    font-family: var(--font-display);
    color: var(--color-text-heading);
  }

  &__sub {
    color: var(--color-text-tertiary);
    font-size: var(--text-base);
    margin: 0;
  }
}

.agents-connected {
  padding-top: var(--space-lg);
}

.agents-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--space-lg);
}

.agents-tools {
  padding-top: var(--space-lg);
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.agents-empty__icon {
  font-size: 48px;
  display: inline-block;
  opacity: 0.7;
}
</style>
