<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { KeyRound, Play, Plus, RefreshCw, Square, Trash2, Wrench, X } from 'lucide-vue-next'
import { useMcpStore } from '@/features/mcp/store'
import type { McpServerCreate } from '@/features/mcp/api'
import { parseArgs, parseEnv } from '@/shared/utils/parse'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const mcp = useMcpStore()
const modal = useModal()
const toast = useToast()
const adding = ref(false)
const password = ref('')
const authorizing = ref(false)
const form = ref({ name: '', transport: 'stdio' as McpServerCreate['transport_type'], command: '', args: '', url: '', environment: '' })

function reset() {
  form.value = { name: '', transport: 'stdio', command: '', args: '', url: '', environment: '' }
  adding.value = false
}

async function add() {
  const value = form.value
  const payload: McpServerCreate = value.transport === 'stdio'
    ? {
        name: value.name.trim(),
        transport_type: value.transport,
        command: value.command.trim(),
        args: parseArgs(value.args),
        ...(value.environment.trim() ? { env_vars: parseEnv(value.environment) } : {}),
      }
    : { name: value.name.trim(), transport_type: value.transport, url: value.url.trim() }
  if (!payload.name || (value.transport === 'stdio' ? !payload.command : !payload.url)) {
    toast.error('请填写必填项')
    return
  }
  try {
    await mcp.addServer(payload)
    reset()
    toast.success('MCP 服务已添加')
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '添加失败'))
  }
}

async function authorize() {
  if (!password.value) return
  authorizing.value = true
  try {
    await mcp.authorize(password.value)
    password.value = ''
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, 'MCP 管理口令验证失败'))
  } finally {
    authorizing.value = false
  }
}

async function remove(id: string) {
  if (!await modal.confirm('删除后需重新配置。', '删除 MCP 服务', { danger: true })) return
  try {
    await mcp.deleteServer(id)
    toast.success('MCP 服务已删除')
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '删除失败'))
  }
}

async function runAction(action: () => Promise<void>, successMessage: string) {
  try {
    await action()
    toast.success(successMessage)
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '操作失败'))
  }
}

async function refresh() {
  try {
    await mcp.fetchServers()
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, 'MCP 服务加载失败'))
  }
}

onMounted(() => {
  if (mcp.isAuthorized) void refresh()
})
</script>

<template>
  <section class="mcp-panel">
    <form
      v-if="!mcp.isAuthorized"
      class="mcp-panel__gate"
      @submit.prevent="authorize"
    >
      <span aria-hidden="true"><KeyRound :size="22" /></span>
      <h2>解锁 MCP 管理</h2>
      <label>
        <span class="sr-only">MCP 管理口令</span>
        <input
          v-model="password"
          type="password"
          autocomplete="current-password"
          placeholder="MCP 管理口令"
          required
          autofocus
        >
      </label>
      <button
        type="submit"
        class="primary"
        :disabled="authorizing"
      >
        {{ authorizing ? '验证中…' : '解锁' }}
      </button>
    </form>
    <template v-else>
      <header>
        <button
          v-if="!adding"
          type="button"
          class="primary"
          @click="adding = true"
        >
          <Plus
            :size="16"
            aria-hidden="true"
          />添加服务
        </button>
      </header>

      <form
        v-if="adding"
        class="mcp-panel__form"
        @submit.prevent="add"
      >
        <div class="mcp-panel__form-head">
          <strong>添加 MCP 服务</strong><button
            type="button"
            aria-label="关闭"
            @click="reset"
          >
            <X
              :size="17"
              aria-hidden="true"
            />
          </button>
        </div>
        <label>名称<input
          v-model="form.name"
          required
          maxlength="120"
        ></label>
        <label>传输方式<select v-model="form.transport"><option value="stdio">stdio</option><option value="sse">SSE</option><option value="streamable-http">Streamable HTTP</option></select></label>
        <label
          v-if="form.transport === 'stdio'"
          class="wide"
        >命令<input
          v-model="form.command"
          required
          placeholder="npx"
        ></label>
        <label
          v-if="form.transport === 'stdio'"
          class="wide"
        >参数<input
          v-model="form.args"
          placeholder="-y package-name"
        ></label>
        <label
          v-if="form.transport === 'stdio'"
          class="wide"
        >环境变量<textarea
          v-model="form.environment"
          rows="3"
          placeholder="KEY=VALUE，每行一个"
        /></label>
        <label
          v-else
          class="wide"
        >URL<input
          v-model="form.url"
          type="url"
          required
          placeholder="https://example.com/mcp"
        ></label>
        <div class="mcp-panel__form-actions">
          <button
            type="button"
            @click="reset"
          >
            取消
          </button><button
            type="submit"
            class="primary"
          >
            保存
          </button>
        </div>
      </form>

      <div
        v-if="mcp.isLoading"
        class="mcp-panel__empty"
      >
        正在加载…
      </div>
      <div
        v-else-if="!mcp.servers.length"
        class="mcp-panel__empty"
      >
        还没有外部工具
      </div>
      <div
        v-else
        class="mcp-panel__list"
      >
        <article
          v-for="server in mcp.servers"
          :key="server.id"
        >
          <span class="mcp-panel__server-icon"><Wrench
            :size="18"
            aria-hidden="true"
          /></span>
          <div><strong>{{ server.name }}</strong><p>{{ server.tools_count }} 个工具</p><small v-if="server.error_message">{{ server.error_message }}</small></div>
          <span class="mcp-panel__status">{{ server.status }}</span>
          <div class="mcp-panel__actions">
            <button
              type="button"
              aria-label="启动"
              @click="runAction(() => mcp.startServer(server.id), 'MCP 服务已启动')"
            >
              <Play
                :size="15"
                aria-hidden="true"
              />
            </button>
            <button
              type="button"
              aria-label="停止"
              @click="runAction(() => mcp.stopServer(server.id), 'MCP 服务已停止')"
            >
              <Square
                :size="14"
                aria-hidden="true"
              />
            </button>
            <button
              type="button"
              aria-label="重启"
              @click="runAction(() => mcp.restartServer(server.id), 'MCP 服务已重启')"
            >
              <RefreshCw
                :size="15"
                aria-hidden="true"
              />
            </button>
            <button
              type="button"
              aria-label="删除"
              @click="remove(server.id)"
            >
              <Trash2
                :size="15"
                aria-hidden="true"
              />
            </button>
          </div>
        </article>
      </div>
    </template>
  </section>
</template>

<style scoped>
.mcp-panel > header { display: flex; align-items: center; justify-content: space-between; gap: var(--space-md); }
.mcp-panel__gate { min-height: 200px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: var(--space-md); text-align: center; }
.mcp-panel__gate > span { width: 36px; height: 36px; display: inline-flex; align-items: center; justify-content: center; border-radius: var(--radius-md); background: var(--color-bg-surface); }
.mcp-panel__gate h2 { margin: 0; font-size: var(--text-lg); }
.mcp-panel__gate label { width: min(100%, 300px); }
.mcp-panel__gate input { width: 100%; min-height: 38px; padding: 7px 10px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); }
.mcp-panel h2 { margin: 0; font-size: var(--text-lg); }
.mcp-panel button { display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 36px; padding: 0 11px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); cursor: pointer; }
.mcp-panel button:hover { background: var(--color-bg-hover); }
.mcp-panel button.primary { border-color: var(--color-text-primary); color: var(--color-text-inverse); background: var(--color-text-primary); }
.mcp-panel__form { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-md); margin-top: var(--space-md); padding: var(--space-md); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); background: var(--color-bg-surface); }
.mcp-panel__form-head, .mcp-panel__form-actions, .mcp-panel__form .wide { grid-column: 1 / -1; }
.mcp-panel__form-head, .mcp-panel__form-actions { display: flex; align-items: center; justify-content: space-between; }
.mcp-panel__form-head button { min-height: 30px; padding: 0 7px; border: 0; background: transparent; }
.mcp-panel__form label { display: flex; flex-direction: column; gap: var(--space-xs); color: var(--color-text-secondary); font-size: var(--text-sm); }
.mcp-panel__form input, .mcp-panel__form select, .mcp-panel__form textarea { min-height: 36px; padding: 7px 10px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); resize: vertical; }
.mcp-panel__form-actions { justify-content: flex-end; gap: var(--space-sm); }
.mcp-panel__empty { min-height: 140px; display: flex; align-items: center; justify-content: center; color: var(--color-text-muted); }
.mcp-panel__list { display: flex; flex-direction: column; gap: var(--space-sm); margin-top: var(--space-lg); }
.mcp-panel__list article { display: flex; align-items: center; gap: var(--space-md); padding: var(--space-sm) var(--space-md); border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); }
.mcp-panel__server-icon { width: 36px; height: 36px; display: inline-flex; align-items: center; justify-content: center; border-radius: var(--radius-sm); background: var(--color-bg-surface); }
.mcp-panel__list article > div:nth-child(2) { min-width: 0; flex: 1; }
.mcp-panel__list p { margin: 2px 0 0; color: var(--color-text-muted); font-size: var(--text-xs); }
.mcp-panel__list small { color: var(--color-status-error-fg); }
.mcp-panel__status { padding: 2px 8px; border-radius: var(--radius-full); color: var(--color-status-success-fg); background: var(--color-status-success-bg); font-size: var(--text-xs); }
.mcp-panel__actions { display: flex; gap: var(--space-xs); }
.mcp-panel__actions button { min-height: 32px; width: 32px; padding: 0; border: 0; }
</style>
