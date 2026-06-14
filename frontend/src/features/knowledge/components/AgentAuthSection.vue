<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { fetchAgents } from '@/features/agents/api'
import { inject } from 'vue'

// Phase 1 #1 (D3 deferred): Agent 授权只读展示。把 workspace 下所有 active agent
// 拉出来,分两列:已授权 / 未授权,本期不做 toggle 写回 — 写 allowed_kb_ids 走
// PATCH /sage-mcp/agents/{id} 需要单独 UX 决策(knowledge_scope 字段联动),
// 在 follow-up 里做(见 plan §6 deferred)。
const props = defineProps<{
  kbId: string
  workspaceId: string
}>()

const toastRef = inject<any>('toast')

interface AgentRow {
  id: string
  name: string
  status: string
  allowed_kb_ids: string[] | null
}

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
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '加载 Agent 列表失败')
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
    <div v-if="loading" class="empty">加载中…</div>
    <div v-else-if="agents.length === 0" class="empty">该工作空间还没有 Agent</div>
    <div v-else class="agent-grid">
      <section class="agent-col">
        <header class="col-header">
          <h4>已授权</h4>
          <span class="col-count">{{ authorized.length }}</span>
        </header>
        <ul v-if="authorized.length" class="agent-list">
          <li v-for="a in authorized" :key="a.id" class="agent-item ok">
            <span class="agent-name">{{ a.name }}</span>
            <span class="agent-scope">
              {{ a.allowed_kb_ids === null ? '全部 KB' : `${a.allowed_kb_ids.length} 个 KB` }}
            </span>
          </li>
        </ul>
        <p v-else class="empty muted">尚无 Agent 可访问此 KB</p>
      </section>
      <section class="agent-col">
        <header class="col-header">
          <h4>未授权</h4>
          <span class="col-count">{{ unauthorized.length }}</span>
        </header>
        <ul v-if="unauthorized.length" class="agent-list">
          <li v-for="a in unauthorized" :key="a.id" class="agent-item muted">
            <span class="agent-name">{{ a.name }}</span>
            <span class="agent-scope">
              {{ a.allowed_kb_ids === null ? '全部 KB' : `${a.allowed_kb_ids.length} 个 KB` }}
            </span>
          </li>
        </ul>
        <p v-else class="empty muted">所有 Agent 均可访问</p>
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
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  padding: var(--space-md);
}
.col-header {
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: var(--space-sm);
  h4 { margin: 0; font-size: var(--text-sm); }
}
.col-count {
  font-size: var(--text-xs);
  background: var(--sage-surface-active); color: var(--sage-text-secondary);
  padding: 1px 6px; border-radius: var(--radius-full);
  font-variant-numeric: tabular-nums;
}
.agent-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
.agent-item {
  display: flex; justify-content: space-between;
  padding: 6px 8px; border-radius: var(--radius-sm);
  font-size: var(--text-sm);
  &.ok { color: var(--sage-text-primary); }
  &.muted { color: var(--sage-text-tertiary); }
}
.agent-scope { font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.empty { padding: var(--space-md); text-align: center; color: var(--sage-text-tertiary); font-size: var(--text-sm); }
.empty.muted { color: var(--sage-text-muted); font-style: italic; }
.note {
  font-size: var(--text-xs); color: var(--sage-text-tertiary);
  code { background: var(--sage-surface-hover); padding: 1px 4px; border-radius: 3px; }
}
</style>
