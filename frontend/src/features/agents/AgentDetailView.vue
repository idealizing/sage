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
 *
 * Phase 6 改造:
 *  - inject<any>('toast'|'modal') → useToast / useModal
 *  - 自实现 .agent-detail__tab → Tabs 原语
 *  - 3 处 .btn { .btn--primary, .btn--ghost, .btn--danger-sm } → Button / IconButton
 *  - 1 处 .field 块 → Input / Textarea 自带 label
 *  - 1 处 .radio-group / .radio-option → RadioGroup
 *  - 1 处 .kb-picker → 共享 KbPicker
 *  - 1 处 .agent-detail__warn / .agent-detail__failed-banner → Alert
 *  - 1 处 .badge (key status) → StatusPill { kind: 'agent' | 'generic' }
 *  - keys-table → 简单 token 化(Phase 6 暂不抽到 Table 原语,留待后续)
 *  - window.prompt → modal.prompt(Modal 已有内置方法,不再侵入式提示)
 *  - catch (e: any) → catch (e: unknown) + getApiErrorMessage
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAgentsStore } from '@/features/agents/store'
import { fetchKnowledgeBases, type KnowledgeBaseItem } from '@/features/knowledge/api'
import { useWorkspaceStore } from '@/features/workspace/store'
import {
  Button, Input, Textarea, RadioGroup, KbPicker, Alert, Tabs, EmptyState,
  Spinner, StatusPill,
} from '@/shared/components'
import type { TabItem, RadioOption } from '@/shared/components'
import { useToast, useModal } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'
import AgentKeyDialog from '@/features/agents/AgentKeyDialog.vue'
import CopyButton from '@/features/agents/components/CopyButton.vue'
import { PLACEHOLDER_TOKEN } from '@/features/agents/config-templates'
import type { AgentKeyCreateResponse, KnowledgeScope } from '@/features/agents/api'

const route = useRoute()
const router = useRouter()
const toast = useToast()
const modal = useModal()

const store = useAgentsStore()
const workspace = useWorkspaceStore()

const knowledgeBases = ref<KnowledgeBaseItem[]>([])

type Tab = 'overview' | 'keys' | 'permissions'
const tab = ref<Tab>('overview')

const tabs: TabItem[] = [
  { value: 'overview', label: '概览' },
  { value: 'keys', label: '密钥' },
  { value: 'permissions', label: '权限' },
]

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

const SCOPE_OPTIONS: RadioOption[] = [
  {
    value: 'all',
    label: '当前及未来全部',
    description: 'Agent 获得此工作空间所有 KB(含未来新建)的权限。',
  },
  {
    value: 'subset',
    label: '仅选择的 KB',
    description: '从下方勾选具体知识库。',
  },
]

async function onCreateKey() {
  if (!store.currentAgent) return
  const name = await modal.prompt(
    '为这个 Key 起个名字(例如 laptop、ci-runner)',
    '创建 Key',
    'laptop',
  )
  if (!name) return
  try {
    const resp = await store.issueKey(store.currentAgent.id, name)
    issuedKey.value = resp
    keyDialogOpen.value = true
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '签发失败'))
  }
}

function onKeyDialogClose() {
  keyDialogOpen.value = false
  store.clearCurrentKey()
  reload()  // refresh key list
}

async function onRevokeKey(keyId: string, keyName: string) {
  const ok = await modal.confirm(
    `吊销后,使用此 Key 的 Agent 将立即断开,且无法恢复。\n\nKey: ${keyName}`,
    '吊销 Key',
  )
  if (!ok) return
  try {
    await store.revokeKey(keyId)
    toast.success('已吊销')
    reload()
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '吊销失败'))
  }
}

async function onSuspend() {
  if (!store.currentAgent) return
  const ok = await modal.confirm(
    '停用后此 Agent 立即失效(所有 Key 拒绝连接),但数据保留。',
    '停用 Agent',
  )
  if (!ok) return
  try {
    await store.updateAgent(store.currentAgent.id, { status: 'suspended' })
    toast.success('已停用')
    reload()
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '操作失败'))
  }
}

async function onResume() {
  if (!store.currentAgent) return
  try {
    await store.updateAgent(store.currentAgent.id, { status: 'active' })
    toast.success('已启用')
    reload()
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '操作失败'))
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

async function onSavePermissions() {
  if (!store.currentAgent) return
  try {
    await store.updateAgent(store.currentAgent.id, {
      name: editName.value.trim(),
      description: editDescription.value.trim() || null,
      knowledge_scope: editScope.value,
      ...(editScope.value === 'subset' ? { allowed_kb_ids: editKbIds.value } : {}),
    })
    toast.success('已保存')
    reload()
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '保存失败'))
  }
}

const lastUsedAt = computed(() => {
  if (!store.currentKeys.length) return null
  const times = store.currentKeys.map(k => k.last_used_at).filter(Boolean) as string[]
  if (!times.length) return null
  return times.sort().reverse()[0]
})
</script>

<template>
  <div
    v-if="store.currentAgent"
    class="agent-detail"
  >
    <!-- P0 #3: failed-key banner -->
    <Alert
      v-if="failedKey"
      variant="error"
    >
      ⚠️ Agent 已创建,但 Key 签发失败。请
      <Button
        variant="ghost"
        size="sm"
        @click="onCreateKey"
      >
        立即签发 Key
      </Button>
    </Alert>

    <header class="agent-detail__head">
      <Button
        variant="ghost"
        size="sm"
        @click="router.push('/agents')"
      >
        ← Agent 列表
      </Button>
      <div class="agent-detail__title-row">
        <h1>{{ store.currentAgent.name }}</h1>
        <StatusPill
          :status="{
            kind: 'agent',
            status: store.currentAgent.status,
          }"
        />
      </div>
      <p
        v-if="store.currentAgent.description"
        class="agent-detail__desc"
      >
        {{ store.currentAgent.description }}
      </p>
      <div class="agent-detail__actions">
        <Button
          v-if="store.currentAgent.status === 'active'"
          variant="ghost"
          @click="onSuspend"
        >
          停用
        </Button>
        <Button
          v-else
          variant="ghost"
          @click="onResume"
        >
          启用
        </Button>
        <Button
          variant="primary"
          @click="onCreateKey"
        >
          + 创建新 Key
        </Button>
      </div>
    </header>

    <Tabs
      v-model="tab"
      :items="tabs"
      aria-label="Agent 详情子页"
    />

    <!-- Tab 1: 概览 -->
    <section
      v-if="tab === 'overview'"
      class="agent-detail__panel"
    >
      <Alert
        v-if="!mcpUrlConfigured"
        variant="warning"
      >
        MCP 公共地址未配置;展示的 URL 可能无法直接连接(仅供本地/演示)。
      </Alert>

      <div class="overview-grid">
        <div class="overview-cell">
          <div class="overview-label">
            MCP 端点
          </div>
          <div class="overview-value">
            <code class="overview-code">{{ mcpUrl || '加载中…' }}</code>
            <CopyButton
              v-if="mcpUrl"
              :text="mcpUrl"
              label="复制"
              size="sm"
            />
          </div>
        </div>
        <div class="overview-cell">
          <div class="overview-label">
            工作空间
          </div>
          <div class="overview-value">
            {{ workspace.currentWorkspace?.name || '-' }}
          </div>
        </div>
        <div class="overview-cell overview-cell--wide">
          <div class="overview-label">
            知识库范围
          </div>
          <div class="overview-value">
            {{ scopeLabel }}
          </div>
        </div>
        <div class="overview-cell">
          <div class="overview-label">
            最近活动
          </div>
          <div class="overview-value">
            {{ lastUsedAt ? new Date(lastUsedAt).toLocaleString('zh-CN') : '从未使用' }}
          </div>
        </div>
      </div>

      <Alert variant="info">
        记忆访问说明:该 Agent 与 owner 共享个人记忆命名空间。Agent 写入的记忆对 owner 可见,反之亦然。
      </Alert>
    </section>

    <!-- Tab 2: 密钥 -->
    <section
      v-else-if="tab === 'keys'"
      class="agent-detail__panel"
    >
      <div class="keys-header">
        <h3>API Keys</h3>
        <Button
          variant="primary"
          size="sm"
          @click="onCreateKey"
        >
          + 创建 Key
        </Button>
      </div>

      <EmptyState
        v-if="store.currentKeys.length === 0"
        title="还没有 Key。点&quot;创建 Key&quot;签发第一个。"
      />
      <table
        v-else
        class="keys-table"
      >
        <thead>
          <tr>
            <th>名称</th>
            <th>Prefix</th>
            <th>状态</th>
            <th>最近使用</th>
            <th>创建</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="k in store.currentKeys"
            :key="k.id"
          >
            <td>{{ k.name }}</td>
            <td><code>{{ k.key_prefix }}…</code></td>
            <td>
              <StatusPill
                v-if="k.revoked_at"
                :status="{ kind: 'agent', status: 'revoked' }"
              />
              <StatusPill
                v-else
                :status="{ kind: 'generic', status: 'active' }"
              />
            </td>
            <td>{{ k.last_used_at ? new Date(k.last_used_at).toLocaleString('zh-CN') : '从未使用' }}</td>
            <td>{{ new Date(k.created_at).toLocaleDateString('zh-CN') }}</td>
            <td>
              <Button
                v-if="!k.revoked_at"
                variant="danger-ghost"
                size="sm"
                @click="onRevokeKey(k.id, k.name)"
              >
                吊销
              </Button>
            </td>
          </tr>
        </tbody>
      </table>

      <Alert variant="info">
        复制完整连接配置(含 Key)请到<strong>创建 Key 弹窗</strong>,那里会显示 plaintext 并可直接复制。
        详情页不展示完整 Key,只能复制不含 Key 的配置模板(含 <code>{{ PLACEHOLDER_TOKEN }}</code> 占位符)作为参考。
      </Alert>
    </section>

    <!-- Tab 3: 权限 -->
    <section
      v-else
      class="agent-detail__panel"
    >
      <div class="perm-form">
        <label class="agent-detail__field">
          <span class="agent-detail__field-label">名称</span>
          <Input
            v-model="editName"
            :maxlength="120"
          />
        </label>
        <label class="agent-detail__field">
          <span class="agent-detail__field-label">描述</span>
          <Textarea
            v-model="editDescription"
            :rows="2"
            :maxlength="2000"
          />
        </label>

        <div class="agent-detail__field">
          <span class="agent-detail__field-label">知识库范围</span>
          <RadioGroup
            v-model="editScope"
            :options="SCOPE_OPTIONS"
            orientation="stack"
          />
          <div
            v-if="editScope === 'subset'"
            class="agent-detail__kb-section"
          >
            <KbPicker
              v-model="editKbIds"
              :kbs="knowledgeBases"
            />
          </div>
        </div>

        <div class="perm-form__actions">
          <Button
            variant="primary"
            @click="onSavePermissions"
          >
            保存
          </Button>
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

  <div
    v-else-if="store.isLoadingAgent"
    class="agent-detail__loading"
  >
    <Spinner label="加载 Agent" />
  </div>
  <EmptyState
    v-else
    title="未找到 Agent"
    description="可能链接已失效,或该 Agent 已被删除。"
  >
    <template #icon>
      <span
        class="agent-detail__notfound-icon"
        aria-hidden="true"
      >🔍</span>
    </template>
    <Button
      variant="primary"
      @click="router.push('/agents')"
    >
      返回列表
    </Button>
  </EmptyState>
</template>

<style lang="scss" scoped>
.agent-detail {
  max-width: 960px;
  margin: 0 auto;

  &__head {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: var(--space-sm);
    margin-bottom: var(--space-lg);
  }

  &__title-row {
    display: flex;
    align-items: center;
    gap: var(--space-md);
    margin-top: var(--space-xs);
  }

  &__title-row h1 {
    font-size: var(--text-2xl);
    margin: 0;
    font-family: var(--font-display);
    color: var(--color-text-heading);
  }

  &__desc {
    color: var(--color-text-tertiary);
    font-size: var(--text-sm);
    margin: 0;
  }

  &__actions {
    display: flex;
    gap: var(--space-sm);
    margin-top: var(--space-sm);
  }

  &__panel {
    background: var(--color-bg-surface);
    border: 1px solid var(--color-border-default);
    border-radius: var(--radius-lg);
    padding: var(--space-xl);
    display: flex;
    flex-direction: column;
    gap: var(--space-md);
  }

  &__loading {
    text-align: center;
    padding: var(--space-3xl);
    color: var(--color-text-tertiary);
  }

  &__notfound-icon {
    font-size: 48px;
    display: inline-block;
    opacity: 0.7;
  }

  &__field {
    display: block;
    margin-bottom: var(--space-lg);
  }

  &__field-label {
    display: block;
    color: var(--color-text-secondary);
    font-size: var(--text-sm);
    font-weight: var(--font-medium);
    margin-bottom: var(--space-xs);
  }

  &__kb-section {
    margin-top: var(--space-md);
  }
}

.overview-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-md);
}

.overview-cell {
  background: var(--color-bg-elevated);
  padding: var(--space-md);
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border-default);

  &--wide {
    grid-column: 1 / -1;
  }
}

.overview-label {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: var(--space-xs);
}

.overview-value {
  color: var(--color-text-primary);
  font-size: var(--text-base);
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  word-break: break-all;
}

.overview-code {
  font-family: var(--font-mono);
  background: var(--color-bg-surface);
  padding: 2px var(--space-sm);
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
  flex: 1;
}

.keys-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: var(--space-md);

  h3 {
    font-size: var(--text-lg);
    margin: 0;
  }
}

.keys-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);

  th, td {
    padding: var(--space-sm) var(--space-md);
    text-align: left;
    border-bottom: 1px solid var(--color-hairline);
  }

  th {
    color: var(--color-text-tertiary);
    font-weight: var(--font-medium);
    font-size: var(--text-xs);
    text-transform: uppercase;
  }
}

.perm-form {
  &__actions {
    display: flex;
    justify-content: flex-end;
  }
}
</style>
