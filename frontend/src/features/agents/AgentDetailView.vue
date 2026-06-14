<script setup lang="ts">
/**
 * AgentDetailView — /agents/:agentId
 *
 * 3 tabs (P2 #2):
 *   1. 概览 — endpoint, MCP URL, workspace, KB scope chips, recent activity
 *   2. 密钥   — key list, create new key, revoke
 *   3. 权限   — edit name/description/knowledge_scope/status
 *
 * Plus the failed-key banner (P0 #3) when ?failed_key=1.
 */
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAgentsStore } from '@/features/agents/store'
import { fetchKnowledgeBases } from '@/features/knowledge/api'
import { useWorkspaceStore } from '@/features/workspace/store'
import AgentKeyDialog from '@/features/agents/AgentKeyDialog.vue'
import CopyButton from '@/features/agents/components/CopyButton.vue'
import { PLACEHOLDER_TOKEN } from '@/features/agents/config-templates'
import type { AgentKeyCreateResponse, KnowledgeScope } from '@/features/agents/api'

const route = useRoute()
const router = useRouter()
const toastRef = inject<any>('toast')
const modalRef = inject<any>('modal')

const store = useAgentsStore()
const workspace = useWorkspaceStore()

interface KnowledgeBaseItem {
  id: string
  workspace_id: string
  name: string
  description?: string
  status: string
  role: string
  created_at: string
}
const knowledgeBases = ref<KnowledgeBaseItem[]>([])

type Tab = 'overview' | 'keys' | 'permissions'
const tab = ref<Tab>('overview')

const agentId = computed(() => route.params.agentId as string)
const failedKey = computed(() => route.query.failed_key === '1')

const keyDialogOpen = ref(false)
const issuedKey = ref<AgentKeyCreateResponse | null>(null)

onMounted(async () => {
  await reload()
  if (workspace.currentWorkspace) {
    knowledgeBases.value = await fetchKnowledgeBases(workspace.currentWorkspace.id)
  }
  await store.loadConfig()
})

watch(agentId, reload)

async function reload() {
  if (agentId.value) {
    await store.loadAgent(agentId.value)
  }
}

const mcpUrl = computed(() => store.mcpConfig?.mcp_url || '')
const mcpUrlConfigured = computed(() => store.mcpConfig?.mcp_url_configured ?? true)

const scopeLabel = computed(() => {
  const a = store.currentAgent
  if (!a) return ''
  if (a.allowed_kb_ids === null) return '当前及未来的全部知识库'
  if (a.allowed_kb_ids.length === 0) return '未选择任何知识库'
  const names = a.allowed_kb_ids.map(id => {
    const kb = knowledgeBases.value.find(k => k.id === id)
    return kb?.name || id.slice(0, 8)
  })
  return names.join('、')
})

async function onCreateKey() {
  if (!store.currentAgent) return
  const name = window.prompt('为这个 Key 起个名字（例如 laptop、ci-runner）', 'laptop')
  if (!name) return
  try {
    const resp = await store.issueKey(store.currentAgent.id, name)
    issuedKey.value = resp
    keyDialogOpen.value = true
  } catch (e: any) {
    toastRef?.value?.error(e.detail || e.message || '签发失败')
  }
}

function onKeyDialogClose() {
  keyDialogOpen.value = false
  store.clearCurrentKey()
  reload()  // refresh key list
}

async function onRevokeKey(keyId: string, keyName: string) {
  const ok = await modalRef?.value?.confirm(
    `吊销后，使用此 Key 的 Agent 将立即断开，且无法恢复。\n\nKey: ${keyName}`,
    '吊销 Key',
  )
  if (!ok) return
  try {
    await store.revokeKey(keyId)
    toastRef?.value?.success('已吊销')
    reload()
  } catch (e: any) {
    toastRef?.value?.error(e.detail || e.message || '吊销失败')
  }
}

async function onSuspend() {
  if (!store.currentAgent) return
  const ok = await modalRef?.value?.confirm(
    '停用后此 Agent 立即失效（所有 Key 拒绝连接），但数据保留。',
    '停用 Agent',
  )
  if (!ok) return
  try {
    await store.updateAgent(store.currentAgent.id, { status: 'suspended' })
    toastRef?.value?.success('已停用')
    reload()
  } catch (e: any) {
    toastRef?.value?.error(e.detail || e.message || '操作失败')
  }
}

async function onResume() {
  if (!store.currentAgent) return
  try {
    await store.updateAgent(store.currentAgent.id, { status: 'active' })
    toastRef?.value?.success('已启用')
    reload()
  } catch (e: any) {
    toastRef?.value?.error(e.detail || e.message || '操作失败')
  }
}

// Permission tab local form
const editName = ref('')
const editDescription = ref('')
const editScope = ref<KnowledgeScope>('all')
const editKbIds = ref<string[]>([])

watch(() => store.currentAgent, (a) => {
  if (a) {
    editName.value = a.name
    editDescription.value = a.description || ''
    editScope.value = a.allowed_kb_ids === null ? 'all' : 'subset'
    editKbIds.value = a.allowed_kb_ids ? [...a.allowed_kb_ids] : []
  }
}, { immediate: true })

function toggleEditKb(id: string) {
  const idx = editKbIds.value.indexOf(id)
  if (idx >= 0) editKbIds.value.splice(idx, 1)
  else editKbIds.value.push(id)
}

async function onSavePermissions() {
  if (!store.currentAgent) return
  try {
    await store.updateAgent(store.currentAgent.id, {
      name: editName.value.trim(),
      description: editDescription.value.trim() || null,
      knowledge_scope: editScope.value,
      ...(editScope.value === 'subset' ? { allowed_kb_ids: editKbIds.value } : {}),
    })
    toastRef?.value?.success('已保存')
    reload()
  } catch (e: any) {
    toastRef?.value?.error(e.detail || e.message || '保存失败')
  }
}

const availableKbs = computed(() => knowledgeBases.value.filter(k => k.status !== 'archived'))
const lastUsedAt = computed(() => {
  if (!store.currentKeys.length) return null
  const times = store.currentKeys.map(k => k.last_used_at).filter(Boolean) as string[]
  if (!times.length) return null
  return times.sort().reverse()[0]
})
</script>

<template>
  <div class="agent-detail" v-if="store.currentAgent">
    <!-- P0 #3: failed-key banner -->
    <div v-if="failedKey" class="agent-detail__failed-banner">
      ⚠️ Agent 已创建，但 Key 签发失败。请
      <button class="agent-detail__failed-cta" @click="onCreateKey">立即签发 Key</button>
    </div>

    <header class="agent-detail__head">
      <button class="agent-detail__back" @click="router.push('/agents')">← Agent 列表</button>
      <div class="agent-detail__title-row">
        <h1>{{ store.currentAgent.name }}</h1>
        <span
          class="agent-detail__status"
          :class="['agent-detail__status--' + store.currentAgent.status]"
        >
          {{ store.currentAgent.status === 'active' ? '已启用' : '已停用' }}
        </span>
      </div>
      <p v-if="store.currentAgent.description" class="agent-detail__desc">
        {{ store.currentAgent.description }}
      </p>
      <div class="agent-detail__actions">
        <button v-if="store.currentAgent.status === 'active'" class="btn btn--ghost" @click="onSuspend">
          停用
        </button>
        <button v-else class="btn btn--ghost" @click="onResume">启用</button>
        <button class="btn btn--primary" @click="onCreateKey">+ 创建新 Key</button>
      </div>
    </header>

    <nav class="agent-detail__tabs">
      <button
        v-for="t in (['overview', 'keys', 'permissions'] as Tab[])"
        :key="t"
        class="agent-detail__tab"
        :class="{ 'agent-detail__tab--active': tab === t }"
        @click="tab = t"
      >
        {{ t === 'overview' ? '概览' : t === 'keys' ? '密钥' : '权限' }}
      </button>
    </nav>

    <!-- Tab 1: 概览 -->
    <section v-if="tab === 'overview'" class="agent-detail__panel">
      <div v-if="!mcpUrlConfigured" class="agent-detail__warn">
        ⚠️ MCP 公共地址未配置；展示的 URL 可能无法直接连接（仅供本地/演示）。
      </div>

      <div class="overview-grid">
        <div class="overview-cell">
          <div class="overview-label">MCP 端点</div>
          <div class="overview-value">
            <code class="overview-code">{{ mcpUrl || '加载中…' }}</code>
            <CopyButton v-if="mcpUrl" :text="mcpUrl" label="复制" size="sm" />
          </div>
        </div>
        <div class="overview-cell">
          <div class="overview-label">工作空间</div>
          <div class="overview-value">{{ workspace.currentWorkspace?.name || '-' }}</div>
        </div>
        <div class="overview-cell overview-cell--wide">
          <div class="overview-label">知识库范围</div>
          <div class="overview-value">{{ scopeLabel }}</div>
        </div>
        <div class="overview-cell">
          <div class="overview-label">最近活动</div>
          <div class="overview-value">
            {{ lastUsedAt ? new Date(lastUsedAt).toLocaleString('zh-CN') : '从未使用' }}
          </div>
        </div>
      </div>

      <div class="overview-memory-note">
        ℹ️ 记忆访问说明：该 Agent 与 owner 共享个人记忆命名空间。Agent 写入的记忆对 owner 可见，反之亦然。
      </div>
    </section>

    <!-- Tab 2: 密钥 -->
    <section v-else-if="tab === 'keys'" class="agent-detail__panel">
      <div class="keys-header">
        <h3>API Keys</h3>
        <button class="btn btn--primary" @click="onCreateKey">+ 创建 Key</button>
      </div>

      <div v-if="store.currentKeys.length === 0" class="keys-empty">
        还没有 Key。点"创建 Key"签发第一个。
      </div>
      <table v-else class="keys-table">
        <thead>
          <tr>
            <th>名称</th>
            <th>Prefix</th>
            <th>状态</th>
            <th>最近使用</th>
            <th>创建</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="k in store.currentKeys" :key="k.id">
            <td>{{ k.name }}</td>
            <td><code>{{ k.key_prefix }}…</code></td>
            <td>
              <span v-if="k.revoked_at" class="badge badge--revoked">已吊销</span>
              <span v-else class="badge badge--active">有效</span>
            </td>
            <td>{{ k.last_used_at ? new Date(k.last_used_at).toLocaleString('zh-CN') : '从未使用' }}</td>
            <td>{{ new Date(k.created_at).toLocaleDateString('zh-CN') }}</td>
            <td>
              <button
                v-if="!k.revoked_at"
                class="btn btn--danger-sm"
                @click="onRevokeKey(k.id, k.name)"
              >吊销</button>
            </td>
          </tr>
        </tbody>
      </table>

      <div class="keys-foot">
        💡 复制完整连接配置（含 Key）请到<strong>创建 Key 弹窗</strong>，那里会显示 plaintext 并可直接复制。
        详情页不展示完整 Key，只能复制不含 Key 的配置模板（含 <code>{{ PLACEHOLDER_TOKEN }}</code> 占位符）作为参考。
      </div>
    </section>

    <!-- Tab 3: 权限 -->
    <section v-else class="agent-detail__panel">
      <div class="perm-form">
        <label class="field">
          <span class="field__label">名称</span>
          <input v-model="editName" class="field__input" maxlength="120" />
        </label>
        <label class="field">
          <span class="field__label">描述</span>
          <textarea v-model="editDescription" class="field__input" rows="2" maxlength="2000" />
        </label>

        <div class="field">
          <span class="field__label">知识库范围</span>
          <div class="radio-group">
            <label class="radio-option">
              <input type="radio" v-model="editScope" value="all" />
              <div>
                <div class="radio-option__title">当前及未来全部</div>
                <div class="radio-option__desc">Agent 获得此工作空间所有 KB（含未来新建）的权限。</div>
              </div>
            </label>
            <label class="radio-option">
              <input type="radio" v-model="editScope" value="subset" />
              <div>
                <div class="radio-option__title">仅选择的 KB</div>
                <div class="radio-option__desc">从下方勾选具体知识库。</div>
              </div>
            </label>
          </div>
          <div v-if="editScope === 'subset'" class="kb-picker">
            <div v-if="availableKbs.length === 0" class="kb-picker__empty">
              当前工作空间没有可选知识库。
            </div>
            <label v-for="kb in availableKbs" :key="kb.id" class="kb-picker__item">
              <input
                type="checkbox"
                :checked="editKbIds.includes(kb.id)"
                @change="toggleEditKb(kb.id)"
              />
              <span>{{ kb.name }}</span>
            </label>
          </div>
        </div>

        <div class="perm-form__actions">
          <button class="btn btn--primary" @click="onSavePermissions">保存</button>
        </div>
      </div>
    </section>

    <AgentKeyDialog
      v-if="keyDialogOpen && issuedKey"
      :open="keyDialogOpen"
      :agent-name="store.currentAgent.name"
      :plaintext="issuedKey.plaintext"
      :key-name="issuedKey.name"
      @close="onKeyDialogClose"
    />
  </div>

  <div v-else-if="store.isLoadingAgent" class="agent-detail__loading">加载中…</div>
  <div v-else class="agent-detail__not-found">
    <h2>未找到 Agent</h2>
    <button class="btn btn--primary" @click="router.push('/agents')">返回列表</button>
  </div>
</template>

<style lang="scss" scoped>
.agent-detail {
  max-width: 960px;
  margin: 0 auto;

  &__failed-banner {
    background: rgba(239, 68, 68, 0.15);
    border-left: 3px solid var(--sage-error);
    color: var(--sage-error);
    padding: var(--space-md);
    border-radius: 0 var(--radius-md) var(--radius-md) 0;
    margin-bottom: var(--space-lg);
  }
  &__failed-cta {
    background: transparent;
    border: 1px solid var(--sage-error);
    color: var(--sage-error);
    padding: 2px var(--space-sm);
    border-radius: var(--radius-sm);
    cursor: pointer;
    margin-left: var(--space-sm);
  }

  &__head {
    margin-bottom: var(--space-lg);
  }
  &__back {
    background: transparent;
    border: none;
    color: var(--sage-text-secondary);
    cursor: pointer;
    font-size: var(--text-sm);
    margin-bottom: var(--space-sm);
    padding: 0;
    &:hover { color: var(--sage-text-primary); }
  }
  &__title-row {
    display: flex;
    align-items: center;
    gap: var(--space-md);
    margin-bottom: var(--space-sm);
    h1 { font-size: var(--text-2xl); margin: 0; }
  }
  &__status {
    padding: 2px var(--space-sm);
    border-radius: var(--radius-full);
    font-size: var(--text-xs);
    &--active { background: rgba(16, 185, 129, 0.15); color: var(--sage-success); }
    &--suspended { background: rgba(160, 160, 176, 0.15); color: var(--sage-text-tertiary); }
  }
  &__desc {
    color: var(--sage-text-secondary);
    margin-bottom: var(--space-md);
  }
  &__actions {
    display: flex;
    gap: var(--space-sm);
  }

  &__tabs {
    display: flex;
    gap: var(--space-xs);
    border-bottom: 1px solid var(--sage-surface-active);
    margin-bottom: var(--space-lg);
  }
  &__tab {
    padding: var(--space-sm) var(--space-lg);
    border: none;
    background: transparent;
    color: var(--sage-text-secondary);
    cursor: pointer;
    border-bottom: 2px solid transparent;
    margin-bottom: -1px;
    &--active { color: var(--sage-text-primary); border-bottom-color: var(--sage-accent); }
  }

  &__panel {
    background: var(--sage-surface);
    border: 1px solid var(--sage-surface-active);
    border-radius: var(--radius-lg);
    padding: var(--space-xl);
  }

  &__warn {
    background: rgba(245, 158, 11, 0.1);
    border-left: 3px solid var(--sage-warning);
    padding: var(--space-sm) var(--space-md);
    color: var(--sage-warning);
    font-size: var(--text-sm);
    margin-bottom: var(--space-lg);
    border-radius: 0 var(--radius-md) var(--radius-md) 0;
  }

  &__loading, &__not-found {
    text-align: center;
    padding: var(--space-3xl);
    color: var(--sage-text-secondary);
  }
}

.overview-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-md);
  margin-bottom: var(--space-lg);
}
.overview-cell {
  background: var(--sage-bg);
  padding: var(--space-md);
  border-radius: var(--radius-md);
  border: 1px solid var(--sage-surface-active);
  &--wide { grid-column: 1 / -1; }
}
.overview-label {
  color: var(--sage-text-tertiary);
  font-size: var(--text-xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: var(--space-xs);
}
.overview-value {
  color: var(--sage-text-primary);
  font-size: var(--text-base);
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  word-break: break-all;
}
.overview-code {
  font-family: var(--font-mono);
  background: var(--sage-surface);
  padding: 2px var(--space-sm);
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
  flex: 1;
}
.overview-memory-note {
  background: var(--sage-bg);
  border: 1px solid var(--sage-surface-active);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  color: var(--sage-text-tertiary);
  font-size: var(--text-sm);
}

.keys-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-md);
  h3 { font-size: var(--text-lg); margin: 0; }
}
.keys-empty {
  text-align: center;
  padding: var(--space-xl);
  color: var(--sage-text-tertiary);
}
.keys-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
  th, td {
    padding: var(--space-sm) var(--space-md);
    text-align: left;
    border-bottom: 1px solid var(--sage-surface-active);
  }
  th {
    color: var(--sage-text-tertiary);
    font-weight: 500;
    font-size: var(--text-xs);
    text-transform: uppercase;
  }
}
.keys-foot {
  margin-top: var(--space-md);
  color: var(--sage-text-tertiary);
  font-size: var(--text-sm);
  code { font-size: var(--text-xs); color: var(--sage-text-secondary); }
}

.badge {
  display: inline-block;
  padding: 2px var(--space-sm);
  border-radius: var(--radius-full);
  font-size: var(--text-xs);
  &--active { background: rgba(16, 185, 129, 0.15); color: var(--sage-success); }
  &--revoked { background: rgba(160, 160, 176, 0.15); color: var(--sage-text-tertiary); }
}

.field {
  display: block;
  margin-bottom: var(--space-lg);
  &__label { display: block; color: var(--sage-text-secondary); font-size: var(--text-sm); margin-bottom: var(--space-xs); }
  &__input {
    width: 100%;
    padding: var(--space-sm) var(--space-md);
    background: var(--sage-bg);
    color: var(--sage-text-primary);
    border: 1px solid var(--sage-surface-active);
    border-radius: var(--radius-md);
    font-family: inherit;
    font-size: var(--text-base);
    &:focus { outline: none; border-color: var(--sage-accent); }
  }
  textarea.field__input { resize: vertical; min-height: 60px; }
}

.radio-group { margin-bottom: var(--space-md); }
.radio-option {
  display: flex;
  align-items: flex-start;
  gap: var(--space-md);
  padding: var(--space-md);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-sm);
  cursor: pointer;
  &:has(input:checked) {
    border-color: var(--sage-accent);
    background: var(--sage-bg);
  }
  &__title { font-weight: 600; margin-bottom: var(--space-xs); }
  &__desc { color: var(--sage-text-secondary); font-size: var(--text-sm); }
}

.kb-picker {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  padding: var(--space-md);
  background: var(--sage-bg);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  max-height: 240px;
  overflow-y: auto;
  &__item { display: flex; align-items: center; gap: var(--space-sm); cursor: pointer; }
  &__empty { color: var(--sage-text-tertiary); text-align: center; padding: var(--space-md); }
}

.perm-form__actions { display: flex; justify-content: flex-end; }

.btn {
  padding: var(--space-sm) var(--space-xl);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  font-size: var(--text-base);
  cursor: pointer;
  background: transparent;
  color: var(--sage-text-primary);

  &--primary {
    background: var(--sage-accent);
    color: white;
    border-color: var(--sage-accent);
    &:hover { background: var(--sage-accent-light); }
  }
  &--ghost {
    border-color: var(--sage-surface-active);
    color: var(--sage-text-secondary);
    &:hover { color: var(--sage-text-primary); }
  }
  &--danger-sm {
    padding: 2px var(--space-sm);
    font-size: var(--text-xs);
    background: transparent;
    border-color: var(--sage-error);
    color: var(--sage-error);
    &:hover { background: var(--sage-error); color: white; }
  }
}
</style>
