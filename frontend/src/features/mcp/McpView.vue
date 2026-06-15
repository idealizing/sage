<script setup lang="ts">
/**
 * McpView — Sage 的「外部工具」管理面板(由 /agents 嵌入,或直接 /mcp 入口)。
 *
 * Phase 6 改造:
 *  - inject<any>('toast'|'modal') → useToast / useModal
 *  - 自实现 .mcp-view__notice 横幅 → Alert variant=info
 *  - 自实现 .sage-btn-primary / .sage-btn-secondary → Button 原语
 *  - 自实现 .form-group / .field → Input / Textarea / Select
 *  - 自实现 .status-dot + 3 种状态颜色 → StatusPill { kind: 'mcp' }
 *  - parseArgs / parseEnv 抽到 shared/utils/parse
 *  - server-header 加 keyboard accessibility: role=button + tabindex=0 + Enter/Space
 *  - .action-btn 块 → Button variant=ghost / danger-ghost / secondary
 *  - payload: any → 显式类型化
 *  - 死 CSS(mcp-password-gate / gate-* / .mcp-toolbar / .verified-badge / .switch / .op-btns / .logs / .sage-btn-ghost / .sage-btn-sm)清掉
 *  - (e: any) → catch (e: unknown) + getApiErrorMessage
 */
import { ref, onMounted } from 'vue'
import { useMcpStore } from '@/features/mcp/store'
import {
  Button, Input, Textarea, Select, Alert, EmptyState, StatusPill, Spinner,
} from '@/shared/components'
import type { SelectOption } from '@/shared/components'
import type { McpServerCreate } from '@/features/mcp/api'
import { useToast, useModal } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'
import { parseArgs, parseEnv } from '@/shared/utils/parse'

const mcpStore = useMcpStore()
const toast = useToast()
const modal = useModal()

const showAddForm = ref(false)
const expandedId = ref<string | null>(null)

const form = ref({
  name: '',
  transport_type: 'stdio' as McpServerCreate['transport_type'],
  command: '',
  args: '',
  url: '',
  env_vars: '',
})

const TRANSPORT_OPTIONS: SelectOption[] = [
  { value: 'stdio', label: 'stdio' },
  { value: 'sse', label: 'sse' },
  { value: 'streamable-http', label: 'streamable-http' },
]

onMounted(() => { mcpStore.fetchServers() })

function resetForm() {
  form.value = { name: '', transport_type: 'stdio', command: '', args: '', url: '', env_vars: '' }
  showAddForm.value = false
}

function buildPayload(): McpServerCreate | null {
  const f = form.value
  if (!f.name.trim()) return null
  const base: McpServerCreate = {
    name: f.name.trim(),
    transport_type: f.transport_type,
  }
  if (f.transport_type === 'stdio') {
    if (!f.command.trim()) return null
    return {
      ...base,
      command: f.command.trim(),
      args: parseArgs(f.args),
      ...(f.env_vars.trim() ? { env_vars: parseEnv(f.env_vars) } : {}),
    }
  }
  if (!f.url.trim()) return null
  return {
    ...base,
    url: f.url.trim(),
  }
}

async function handleSave() {
  const payload = buildPayload()
  if (!payload) {
    toast.error('请填全必填项')
    return
  }
  try {
    await mcpStore.addServer(payload)
    toast.success('添加成功')
    resetForm()
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '操作失败'))
  }
}

async function handleDelete(id: string) {
  const confirmed = await modal.confirm('确定要删除这个 MCP 服务吗?', '删除确认')
  if (!confirmed) return
  try {
    await mcpStore.deleteServer(id)
    toast.success('已删除')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '删除失败'))
  }
}

async function handleStart(id: string) {
  try {
    await mcpStore.startServer(id)
    toast.success('已启动')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '启动失败'))
  }
}

async function handleStop(id: string) {
  try {
    await mcpStore.stopServer(id)
    toast.success('已停止')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '停止失败'))
  }
}

async function handleRestart(id: string) {
  try {
    await mcpStore.restartServer(id)
    toast.success('重启中…')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '重启失败'))
  }
}

function toggleExpand(id: string) {
  expandedId.value = expandedId.value === id ? null : id
}

function onServerKeydown(e: KeyboardEvent, id: string) {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    toggleExpand(id)
  }
}

function asMcpStatus(status: string): 'running' | 'stopped' | 'error' | 'pending' | null {
  if (status === 'running' || status === 'active' || status === 'started') return 'running'
  if (status === 'stopped' || status === 'inactive') return 'stopped'
  if (status === 'error') return 'error'
  if (status === 'pending') return 'pending'
  return null
}

function toolsCount(s: { tools_count?: number; tools?: string[] }): number {
  return s.tools_count ?? s.tools?.length ?? 0
}
</script>

<template>
  <div class="mcp-view">
    <div class="mcp-header">
      <h2>外部工具</h2>
      <Button
        v-if="!showAddForm"
        variant="primary"
        size="md"
        @click="showAddForm = true"
      >
        + 添加服务
      </Button>
    </div>

    <Alert variant="info">
      外部工具当前仅供 Sage Chat 使用。外部 Agent 暂时只能使用 Sage 的知识库和记忆能力。
    </Alert>

    <!-- Add form -->
    <div
      v-if="showAddForm"
      class="mcp-form-card"
    >
      <h3>添加 MCP 服务器</h3>
      <div class="form-grid">
        <label class="mcp-form__field">
          <span class="mcp-form__label">名称 *</span>
          <Input
            v-model="form.name"
            placeholder="服务名称"
          />
        </label>
        <label class="mcp-form__field">
          <span class="mcp-form__label">传输类型 *</span>
          <Select
            v-model="form.transport_type"
            :options="TRANSPORT_OPTIONS"
          />
        </label>

        <template v-if="form.transport_type === 'stdio'">
          <label class="mcp-form__field mcp-form__field--full">
            <span class="mcp-form__label">命令 (command) *</span>
            <Input
              v-model="form.command"
              placeholder="例如:npx"
            />
          </label>
          <label class="mcp-form__field mcp-form__field--full">
            <span class="mcp-form__label">参数 (空格分隔)</span>
            <Input
              v-model="form.args"
              placeholder="例如:-y @modelcontextprotocol/server-fs /tmp"
            />
          </label>
          <label class="mcp-form__field mcp-form__field--full">
            <span class="mcp-form__label">环境变量 (KEY=VALUE, 一行一个)</span>
            <Textarea
              v-model="form.env_vars"
              :rows="3"
              placeholder="API_KEY=xxx&#10;DEBUG=true"
            />
          </label>
        </template>

        <template v-else>
          <label class="mcp-form__field mcp-form__field--full">
            <span class="mcp-form__label">URL *</span>
            <Input
              v-model="form.url"
              placeholder="https://example.com/mcp"
            />
          </label>
        </template>
      </div>
      <div class="form-actions">
        <Button
          variant="ghost"
          @click="resetForm"
        >
          取消
        </Button>
        <Button
          variant="primary"
          @click="handleSave"
        >
          保存
        </Button>
      </div>
    </div>

    <!-- Server list -->
    <div class="mcp-server-list">
      <template v-if="mcpStore.isLoading && mcpStore.servers.length === 0">
        <div class="mcp-loading">
          <Spinner label="加载 MCP 服务器" />
        </div>
      </template>
      <EmptyState
        v-else-if="mcpStore.servers.length === 0"
        title="暂无 MCP 服务器"
        description="点&quot;+ 添加服务&quot;接入第一个外部工具。"
      >
        <template #icon>
          <span
            class="mcp-empty__icon"
            aria-hidden="true"
          >🧰</span>
        </template>
      </EmptyState>
      <template v-else>
        <div
          v-for="server in mcpStore.servers"
          :key="server.id"
          class="mcp-server-card"
          :class="{ expanded: expandedId === server.id }"
        >
          <div
            class="server-header"
            role="button"
            tabindex="0"
            :aria-expanded="expandedId === server.id"
            :aria-label="`展开 ${server.name} 详情`"
            @click="toggleExpand(server.id)"
            @keydown="(e) => onServerKeydown(e, server.id)"
          >
            <div class="server-info">
              <div class="server-name">
                {{ server.name }}
              </div>
              <div class="server-meta">
                <StatusPill
                  v-if="asMcpStatus(server.status)"
                  :status="{
                    kind: 'mcp',
                    status: asMcpStatus(server.status)!,
                  }"
                />
                <span
                  v-else
                  class="server-meta__unknown"
                >{{ server.status || '未知' }}</span>
                <span
                  class="server-meta__divider"
                  aria-hidden="true"
                >•</span>
                <span>{{ toolsCount(server) }} 个工具</span>
              </div>
            </div>
            <div
              class="server-actions"
              @click.stop
            >
              <Button
                variant="ghost"
                size="sm"
                @click="handleStart(server.id)"
              >
                启动
              </Button>
              <Button
                variant="ghost"
                size="sm"
                @click="handleStop(server.id)"
              >
                停止
              </Button>
              <Button
                variant="secondary"
                size="sm"
                @click="handleRestart(server.id)"
              >
                重启
              </Button>
              <Button
                variant="danger-ghost"
                size="sm"
                @click="handleDelete(server.id)"
              >
                删除
              </Button>
            </div>
          </div>
          <div
            v-if="expandedId === server.id"
            class="server-body"
          >
            <div class="body-section">
              <div class="section-title">
                配置信息
              </div>
              <div class="config-grid">
                <div class="config-item">
                  <span class="config-item__label">类型</span>
                  <span class="config-item__value">{{ server.transport_type }}</span>
                </div>
                <div class="config-item">
                  <span class="config-item__label">地址</span>
                  <span class="config-item__value config-item__value--mono">{{ server.command || server.url }}</span>
                </div>
              </div>
            </div>
            <div class="body-section">
              <div class="section-title">
                可用工具 ({{ toolsCount(server) }})
              </div>
              <div class="tools-list">
                <span
                  v-for="tool in (server.tools || [])"
                  :key="tool"
                  class="tool-tag"
                >{{ tool }}</span>
                <span
                  v-if="!server.tools?.length"
                  class="no-tools"
                >暂无工具</span>
              </div>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.mcp-view { max-width: 900px; margin: 0 auto; display: flex; flex-direction: column; gap: var(--space-md); }

.mcp-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  h2 {
    margin: 0;
    font-size: var(--text-2xl);
    font-family: var(--font-display);
    color: var(--color-text-heading);
  }
}

.mcp-form-card {
  background: var(--color-bg-surface);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
  h3 { margin: 0; font-size: var(--text-lg); }
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-md);
}

.mcp-form__field {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  &--full { grid-column: 1 / -1; }
}

.mcp-form__label {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  font-weight: var(--font-medium);
}

.form-actions {
  display: flex;
  gap: var(--space-sm);
  justify-content: flex-end;
}

.mcp-server-list { display: flex; flex-direction: column; gap: var(--space-sm); }

.mcp-server-card {
  background: var(--color-bg-surface);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-lg);
  overflow: hidden;
  transition: border-color var(--transition-fast);
  &:hover { border-color: var(--color-border-strong); }
  &.expanded { border-color: var(--color-accent); }
}

.server-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-md) var(--space-lg);
  cursor: pointer;
  user-select: none;
  &:focus-visible {
    outline: none;
    box-shadow: var(--ring-focus);
  }
}

.server-name {
  font-weight: var(--font-semibold);
  margin-bottom: 4px;
  color: var(--color-text-heading);
}

.server-meta {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);

  &__divider { color: var(--color-text-muted); }
  &__unknown { color: var(--color-text-tertiary); }
}

.server-actions {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
}

.server-body {
  border-top: 1px solid var(--color-hairline);
  padding: var(--space-lg);
  display: flex;
  flex-direction: column;
  gap: var(--space-lg);
}

.body-section { display: flex; flex-direction: column; gap: var(--space-sm); }

.section-title {
  font-size: var(--text-sm);
  font-weight: var(--font-semibold);
  color: var(--color-text-secondary);
}

.config-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-sm);
}

.config-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  &__label {
    font-size: var(--text-xs);
    color: var(--color-text-muted);
  }
  &__value {
    font-size: var(--text-sm);
    color: var(--color-text-primary);
    &--mono {
      font-family: var(--font-mono);
      font-size: var(--text-xs);
    }
  }
}

.tools-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.tool-tag {
  font-size: var(--text-xs);
  padding: 2px 8px;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-full);
  color: var(--color-text-secondary);
}

.no-tools {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.mcp-loading {
  padding: var(--space-3xl);
  display: flex;
  justify-content: center;
}

.mcp-empty__icon {
  font-size: 48px;
  opacity: 0.7;
  display: inline-block;
}
</style>
