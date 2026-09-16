<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, KeyRound, Plus, Trash2 } from 'lucide-vue-next'
import { useAgentsStore } from './store'
import AgentKeyDialog from './AgentKeyDialog.vue'
import type { AgentKeyCreateResponse } from './api'
import CopyButton from './components/CopyButton.vue'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const route = useRoute()
const router = useRouter()
const agents = useAgentsStore()
const modal = useModal()
const toast = useToast()
const agentId = computed(() => String(route.params.agentId))
const tab = ref<'overview' | 'keys' | 'settings'>('overview')
const issuedKey = ref<AgentKeyCreateResponse | null>(null)
const keyDialogOpen = ref(false)
const editName = ref('')
const editDescription = ref('')

async function reload() {
  try {
    await Promise.all([agents.loadAgent(agentId.value), agents.loadConfig()])
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, 'Agent 加载失败'))
    await router.replace('/agents')
  }
}

watch(() => agents.currentAgent, (agent) => {
  editName.value = agent?.name ?? ''
  editDescription.value = agent?.description ?? ''
})

async function createKey() {
  const name = await modal.prompt('名称', '创建 API Key')
  if (!name) return
  try {
    issuedKey.value = await agents.issueKey(agentId.value, name)
    keyDialogOpen.value = true
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '密钥创建失败'))
  }
}

async function revoke(keyId: string) {
  if (!await modal.confirm('吊销后客户端会立即失效。', '吊销密钥', { danger: true })) return
  try {
    await agents.revokeKey(keyId)
    await agents.loadKeys(agentId.value)
    toast.success('密钥已吊销')
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '密钥吊销失败'))
  }
}

async function save() {
  try {
    await agents.updateAgent(agentId.value, {
      name: editName.value.trim(),
      description: editDescription.value.trim() || null,
    })
    await reload()
    toast.success('已保存')
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '保存失败'))
  }
}

async function toggleStatus() {
  const agent = agents.currentAgent
  if (!agent) return
  const next = agent.status === 'active' ? 'suspended' : 'active'
  if (next === 'suspended' && !await modal.confirm('停用后所有 API Key 会停止工作。', '停用 Agent')) return
  try {
    await agents.updateAgent(agent.id, { status: next })
    await reload()
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '状态更新失败'))
  }
}

async function closeKeyDialog() {
  keyDialogOpen.value = false
  issuedKey.value = null
  try {
    await agents.loadKeys(agentId.value)
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '密钥列表刷新失败'))
  }
}

onMounted(reload)
</script>

<template>
  <div
    v-if="agents.currentAgent"
    class="agent-detail"
  >
    <button
      type="button"
      class="agent-detail__back"
      @click="router.push('/agents')"
    >
      <ArrowLeft
        :size="17"
        aria-hidden="true"
      />返回 Agent 列表
    </button>
    <header>
      <div>
        <h1>{{ agents.currentAgent.name }}</h1>
        <p v-if="agents.currentAgent.description">
          {{ agents.currentAgent.description }}
        </p>
      </div>
      <span :class="`agent-detail__status agent-detail__status--${agents.currentAgent.status}`">{{ agents.currentAgent.status === 'active' ? '已启用' : '已停用' }}</span>
      <button
        type="button"
        class="primary"
        @click="createKey"
      >
        <Plus
          :size="16"
          aria-hidden="true"
        />创建 Key
      </button>
    </header>

    <div
      class="agent-detail__tabs"
      role="tablist"
      aria-label="Agent 详情"
    >
      <button
        v-for="item in ['overview', 'keys', 'settings'] as const"
        :key="item"
        type="button"
        role="tab"
        :aria-selected="tab === item"
        @click="tab = item"
      >
        {{ { overview: '概览', keys: '密钥', settings: '设置' }[item] }}
      </button>
    </div>

    <section
      v-if="tab === 'overview'"
      class="agent-detail__panel"
    >
      <div class="agent-detail__endpoint">
        <span>MCP 端点</span><code>{{ agents.mcpConfig?.mcp_url || '加载中…' }}</code><CopyButton
          v-if="agents.mcpConfig?.mcp_url"
          :text="agents.mcpConfig.mcp_url"
          size="sm"
        />
      </div>
    </section>

    <section
      v-else-if="tab === 'keys'"
      class="agent-detail__panel"
    >
      <div
        v-if="!agents.currentKeys.length"
        class="agent-detail__empty"
      >
        <KeyRound
          :size="23"
          aria-hidden="true"
        /><span>还没有 API Key</span>
      </div>
      <div
        v-else
        class="agent-detail__keys"
      >
        <article
          v-for="key in agents.currentKeys"
          :key="key.id"
        >
          <KeyRound
            :size="18"
            aria-hidden="true"
          />
          <div><strong>{{ key.name }}</strong><span><code>{{ key.key_prefix }}…</code> · {{ key.last_used_at ? `最近使用 ${new Date(key.last_used_at).toLocaleString()}` : '从未使用' }}</span></div>
          <small>{{ key.revoked_at ? '已吊销' : '有效' }}</small>
          <button
            v-if="!key.revoked_at"
            type="button"
            aria-label="吊销密钥"
            @click="revoke(key.id)"
          >
            <Trash2
              :size="16"
              aria-hidden="true"
            />
          </button>
        </article>
      </div>
    </section>

    <section
      v-else
      class="agent-detail__panel"
    >
      <form @submit.prevent="save">
        <label>名称<input
          v-model="editName"
          required
          maxlength="120"
        ></label>
        <label>描述<textarea
          v-model="editDescription"
          rows="4"
          maxlength="2000"
        /></label>
        <div>
          <button
            type="button"
            @click="toggleStatus"
          >
            {{ agents.currentAgent.status === 'active' ? '停用 Agent' : '重新启用' }}
          </button><button
            type="submit"
            class="primary"
          >
            保存
          </button>
        </div>
      </form>
    </section>

    <AgentKeyDialog
      v-if="keyDialogOpen && issuedKey"
      :open="keyDialogOpen"
      :plaintext="issuedKey.plaintext"
      :key-name="issuedKey.name"
      @close="closeKeyDialog"
    />
  </div>
</template>

<style scoped>
.agent-detail { width: min(calc(100% - var(--page-inline-offset)), var(--page-detail-width)); margin: 0 auto; padding: var(--space-xl) 0; }
.agent-detail__back { display: inline-flex; align-items: center; gap: var(--space-xs); padding: 0; border: 0; color: var(--color-text-secondary); background: transparent; cursor: pointer; }
.agent-detail > header { display: flex; align-items: center; gap: var(--space-md); margin-top: var(--space-lg); }
.agent-detail > header > div { min-width: 0; flex: 1; }
.agent-detail h1 { margin: 0; font-size: var(--text-2xl); }
.agent-detail header p { margin: 3px 0 0; color: var(--color-text-secondary); }
.agent-detail button { min-height: 36px; padding: 0 11px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); cursor: pointer; }
.agent-detail button.primary { border-color: var(--color-text-primary); color: var(--color-text-inverse); background: var(--color-text-primary); }
.agent-detail__status { padding: 3px 9px; border-radius: var(--radius-full); color: var(--color-status-warning-fg); background: var(--color-status-warning-bg); font-size: var(--text-xs); white-space: nowrap; }
.agent-detail__status--active { color: var(--color-status-success-fg); background: var(--color-status-success-bg); }
.agent-detail__tabs { display: flex; gap: var(--space-xl); margin-top: var(--space-lg); border-bottom: 1px solid var(--color-border-subtle); }
.agent-detail__tabs button { padding: 8px 1px; border: 0; border-bottom: 2px solid transparent; color: var(--color-text-secondary); background: transparent; }
.agent-detail__tabs button[aria-selected='true'] { border-color: var(--color-text-primary); color: var(--color-text-primary); }
.agent-detail__panel { padding-top: var(--space-lg); }
.agent-detail__access { display: flex; align-items: center; gap: var(--space-sm); padding: var(--space-md); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); }
.agent-detail__access span { margin-left: auto; color: var(--color-text-secondary); font-size: var(--text-sm); }
.agent-detail__endpoint { display: flex; align-items: center; gap: var(--space-sm); margin-top: var(--space-md); padding: var(--space-md); border-radius: var(--radius-lg); background: var(--color-bg-surface); }
.agent-detail__endpoint > span { color: var(--color-text-muted); font-size: var(--text-xs); }
.agent-detail__endpoint code { min-width: 0; flex: 1; overflow: hidden; text-overflow: ellipsis; }
.agent-detail__empty { min-height: 140px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: var(--space-sm); color: var(--color-text-muted); }
.agent-detail__keys { display: flex; flex-direction: column; gap: var(--space-sm); }
.agent-detail__keys article { display: flex; align-items: center; gap: var(--space-md); padding: var(--space-md); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); }
.agent-detail__keys article > div { min-width: 0; flex: 1; display: flex; flex-direction: column; }
.agent-detail__keys span, .agent-detail__keys small { color: var(--color-text-muted); font-size: var(--text-xs); }
.agent-detail__keys button { width: 34px; padding: 0; color: var(--color-status-error-fg); border: 0; }
.agent-detail form { display: flex; flex-direction: column; gap: var(--space-lg); }
.agent-detail form label { display: flex; flex-direction: column; gap: var(--space-xs); color: var(--color-text-secondary); font-size: var(--text-sm); }
.agent-detail form input, .agent-detail form textarea { padding: 10px 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); resize: vertical; }
.agent-detail form > div { display: flex; justify-content: space-between; }
</style>
