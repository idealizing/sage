<script setup lang="ts">
/**
 * AgentAuthSection — Agent 授权视图(只读,D3 deferred)。
 *
 * Phase 5 改造:
 *  - inject<any>('toast') → useToast
 *  - getApiErrorMessage 统一错误归一
 *  - 颜色 / 间距 / 圆角 / 8 色全 token 替
 *  - empty → EmptyState
 */
import { ref, computed, onMounted, watch } from 'vue'
import { fetchAgents } from '@/features/agents/api'
import { EmptyState } from '@/shared/components'
import { useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

interface AgentRow {
  id: string
  name: string
  status: string
  allowed_kb_ids: string[] | null
}

const props = defineProps<{
  kbId: string
  workspaceId: string
}>()

const toast = useToast()

const agents = ref<AgentRow[]>([])
const loading = ref(false)

const authorized = computed(() => agents.value.filter(a => canAccess(a)))
const unauthorized = computed(() => agents.value.filter(a => !canAccess(a)))

function canAccess(a: AgentRow): boolean {
  if (a.status !== 'active') return false
  if (a.allowed_kb_ids === null) return true
  return a.allowed_kb_ids.includes(props.kbId)
}

async function refresh() {
  if (!props.workspaceId) return
  loading.value = true
  try {
    agents.value = (await fetchAgents(props.workspaceId)) as AgentRow[]
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '加载 Agent 列表失败'))
    agents.value = []
  } finally {
    loading.value = false
  }
}

onMounted(refresh)
watch(() => props.workspaceId, refresh)
</script>

<template>
  <div class="agent-auth-section">
    <div
      v-if="loading"
      class="agent-auth-section__loading"
    >
      加载中…
    </div>
    <EmptyState
      v-else-if="agents.length === 0"
      title="该工作空间还没有 Agent"
    />
    <div
      v-else
      class="agent-grid"
    >
      <section class="agent-col">
        <header class="col-header">
          <h4>已授权</h4>
          <span class="col-count numeric">{{ authorized.length }}</span>
        </header>
        <ul
          v-if="authorized.length"
          class="agent-list"
        >
          <li
            v-for="a in authorized"
            :key="a.id"
            class="agent-item agent-item--ok"
          >
            <span class="agent-name">{{ a.name }}</span>
            <span class="agent-scope">
              {{ a.allowed_kb_ids === null ? '全部 KB' : `${a.allowed_kb_ids.length} 个 KB` }}
            </span>
          </li>
        </ul>
        <p
          v-else
          class="agent-auth-section__empty-muted"
        >
          尚无 Agent 可访问此 KB
        </p>
      </section>
      <section class="agent-col">
        <header class="col-header">
          <h4>未授权</h4>
          <span class="col-count numeric">{{ unauthorized.length }}</span>
        </header>
        <ul
          v-if="unauthorized.length"
          class="agent-list"
        >
          <li
            v-for="a in unauthorized"
            :key="a.id"
            class="agent-item agent-item--muted"
          >
            <span class="agent-name">{{ a.name }}</span>
            <span class="agent-scope">
              {{ a.allowed_kb_ids === null ? '全部 KB' : `${a.allowed_kb_ids.length} 个 KB` }}
            </span>
          </li>
        </ul>
        <p
          v-else
          class="agent-auth-section__empty-muted"
        >
          所有 Agent 均可访问
        </p>
      </section>
    </div>
    <p class="note">
      📌 当前为只读视图。授权 / 取消授权需要编辑 Agent 的 <code>knowledge_scope</code>,
      暂未开放(参见 Phase 1 deferred 项)。
    </p>
  </div>
</template>

<style lang="scss" scoped>
.agent-auth-section { display: flex; flex-direction: column; gap: var(--space-md); }
.agent-grid {
  display: grid; grid-template-columns: 1fr 1fr;
  gap: var(--space-md);
}
.agent-col {
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  padding: var(--space-md);
}
.col-header {
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: var(--space-sm);
  h4 {
    margin: 0;
    font-family: var(--font-display);
    font-size: var(--text-sm);
    color: var(--color-text-heading);
  }
}
.col-count {
  font-size: var(--text-xs);
  background: var(--color-bg-active);
  color: var(--color-text-secondary);
  padding: 1px 6px; border-radius: var(--radius-full);
}
.agent-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
.agent-item {
  display: flex; justify-content: space-between;
  padding: 6px 8px; border-radius: var(--radius-sm);
  font-size: var(--text-sm);
  &--ok { color: var(--color-text-primary); }
  &--muted { color: var(--color-text-tertiary); }
}
.agent-scope { font-size: var(--text-xs); color: var(--color-text-tertiary); }

.agent-auth-section {
  &__loading {
    padding: var(--space-md);
    text-align: center;
    color: var(--color-text-tertiary);
    font-size: var(--text-sm);
  }
  &__empty-muted {
    padding: var(--space-md);
    text-align: center;
    color: var(--color-text-muted);
    font-size: var(--text-sm);
    font-style: italic;
  }
}
.note {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  code {
    background: var(--color-bg-hover);
    padding: 1px 4px; border-radius: 3px;
    font-family: var(--font-mono);
  }
}
</style>
