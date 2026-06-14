<script setup lang="ts">
import { ref, onMounted, inject } from 'vue'
import { useMcpStore } from '@/features/mcp/store'

const mcpStore = useMcpStore()
const modalRef = inject<any>('modal')
const toastRef = inject<any>('toast')

const showAddForm = ref(false)
const expandedId = ref<string | null>(null)

const form = ref({
  name: '',
  transport_type: 'stdio' as 'stdio' | 'sse' | 'streamable-http',
  command: '',
  args: '',
  url: '',
  env_vars: ''
})

onMounted(() => { mcpStore.fetchServers() })

function resetForm() {
  form.value = { name: '', transport_type: 'stdio', command: '', args: '', url: '', env_vars: '' }
  showAddForm.value = false
}

function parseArgs(s: string): string[] {
  return s.split(/\s+/).filter(x => x.length > 0)
}

function parseEnv(s: string): Record<string, string> {
  const out: Record<string, string> = {}
  s.split('\n').forEach(line => {
    const m = line.match(/^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$/i)
    if (m) out[m[1]] = m[2]
  })
  return out
}

async function handleSave() {
  try {
    const payload: any = {
      name: form.value.name,
      transport_type: form.value.transport_type
    }
    if (form.value.transport_type === 'stdio') {
      payload.command = form.value.command
      payload.args = parseArgs(form.value.args)
      if (form.value.env_vars.trim()) payload.env_vars = parseEnv(form.value.env_vars)
    } else {
      payload.url = form.value.url
    }
    await mcpStore.addServer(payload)
    toastRef?.value?.success('添加成功')
    resetForm()
  } catch (e: any) {
    toastRef?.value?.error(e.detail || e.message || '操作失败')
  }
}

async function handleDelete(id: string) {
  const confirmed = await modalRef?.value?.confirm('确定要删除这个 MCP 服务吗？', '删除确认')
  if (confirmed) {
    await mcpStore.deleteServer(id)
    toastRef?.value?.success('已删除')
  }
}

async function handleStart(id: string) {
  try {
    await mcpStore.startServer(id)
    toastRef?.value?.success('已启动')
  } catch (e: any) { toastRef?.value?.error(e.detail || e.message || '启动失败') }
}

async function handleStop(id: string) {
  try {
    await mcpStore.stopServer(id)
    toastRef?.value?.success('已停止')
  } catch (e: any) { toastRef?.value?.error(e.detail || e.message || '停止失败') }
}

async function handleRestart(id: string) {
  try {
    await mcpStore.restartServer(id)
    toastRef?.value?.success('重启中...')
  } catch (e: any) { toastRef?.value?.error(e.detail || e.message || '重启失败') }
}

function toggleExpand(id: string) {
  expandedId.value = expandedId.value === id ? null : id
}

function getStatusClass(status: string) {
  return { running: 'status-active', active: 'status-active', started: 'status-active', stopped: 'status-inactive', inactive: 'status-inactive', error: 'status-error' }[status] || 'status-inactive'
}
</script>

<template>
  <div class="mcp-view">
    <div class="mcp-header">
      <h2>外部工具</h2>
      <button class="sage-btn-primary" @click="showAddForm = true">+ 添加服务</button>
    </div>
    <p class="mcp-view__notice">
      外部工具当前仅供 Sage Chat 使用。外部 Agent 暂时只能使用 Sage 的知识库和记忆能力。
    </p>

    <div v-if="showAddForm" class="mcp-form-card">
      <h3>添加 MCP 服务器</h3>
      <div class="form-grid">
        <div class="form-group"><label>名称</label><input v-model="form.name" placeholder="服务名称" /></div>
        <div class="form-group"><label>传输类型</label>
          <select v-model="form.transport_type">
            <option value="stdio">stdio</option>
            <option value="sse">sse</option>
            <option value="streamable-http">streamable-http</option>
          </select>
        </div>

        <template v-if="form.transport_type === 'stdio'">
          <div class="form-group full"><label>命令 (command)</label><input v-model="form.command" placeholder="例如: npx" /></div>
          <div class="form-group full"><label>参数 (空格分隔)</label><input v-model="form.args" placeholder="例如: -y @modelcontextprotocol/server-fs /tmp" /></div>
          <div class="form-group full"><label>环境变量 (KEY=VALUE, 一行一个)</label><textarea v-model="form.env_vars" rows="3" placeholder="API_KEY=xxx&#10;DEBUG=true"></textarea></div>
        </template>

        <template v-else>
          <div class="form-group full"><label>URL</label><input v-model="form.url" placeholder="https://example.com/mcp" /></div>
        </template>
      </div>
      <div class="form-actions">
        <button class="sage-btn-secondary" @click="resetForm">取消</button>
        <button class="sage-btn-primary" @click="handleSave">保存</button>
      </div>
    </div>

    <div class="mcp-server-list">
      <div v-for="server in mcpStore.servers" :key="server.id" class="mcp-server-card" :class="{ expanded: expandedId === server.id }">
        <div class="server-header" @click="toggleExpand(server.id)">
          <div class="server-info">
            <div class="server-name">{{ server.name }}</div>
            <div class="server-meta">
              <span class="status-dot" :class="getStatusClass(server.status)"></span>
              <span>{{ { running: '运行中', active: '运行中', started: '运行中', stopped: '已停止', inactive: '已停止', error: '错误' }[server.status] || (server.status || '未知') }}</span>
              <span class="divider">•</span>
              <span>{{ server.tools_count ?? server.tools?.length ?? 0 }} 个工具</span>
            </div>
          </div>
          <div class="server-actions" @click.stop>
            <button class="action-btn" @click="handleStart(server.id)">启动</button>
            <button class="action-btn" @click="handleStop(server.id)">停止</button>
            <button class="action-btn" @click="handleRestart(server.id)">重启</button>
            <button class="action-btn danger" @click="handleDelete(server.id)">删除</button>
          </div>
        </div>
        <div v-if="expandedId === server.id" class="server-body">
          <div class="body-section"><div class="section-title">配置信息</div>
            <div class="config-grid">
              <div class="config-item"><span class="label">类型</span><span class="value">{{ server.transport_type }}</span></div>
              <div class="config-item"><span class="label">地址</span><span class="value mono">{{ server.command || server.url }}</span></div>
            </div>
          </div>
          <div class="body-section"><div class="section-title">可用工具 ({{ server.tools_count ?? server.tools?.length ?? 0 }})</div>
            <div class="tools-list">
              <span v-for="tool in (server.tools || [])" :key="tool" class="tool-tag">{{ tool }}</span>
              <span v-if="!server.tools?.length" class="no-tools">暂无工具</span>
            </div>
          </div>
        </div>
      </div>
      <div v-if="mcpStore.servers.length === 0" class="mcp-empty">暂无 MCP 服务器</div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.mcp-view { max-width: 900px; margin: 0 auto; }
.mcp-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: var(--space-md); h2 { margin: 0; font-size: var(--text-2xl); } }
.mcp-view__notice {
  background: var(--sage-surface);
  border-left: 3px solid var(--sage-info);
  padding: var(--space-sm) var(--space-md);
  color: var(--sage-text-tertiary);
  font-size: var(--text-sm);
  margin-bottom: var(--space-lg);
  border-radius: 0 var(--radius-md) var(--radius-md) 0;
}
.sage-btn-primary { padding: var(--space-sm) var(--space-lg); background: var(--sage-accent); color: white; border-radius: var(--radius-md); font-size: var(--text-sm); cursor: pointer; &:hover { background: var(--sage-accent-light); } }
.sage-btn-secondary { padding: var(--space-sm) var(--space-lg); background: var(--sage-surface-active); color: var(--sage-text-primary); border-radius: var(--radius-md); font-size: var(--text-sm); cursor: pointer; }
.sage-btn-ghost { padding: var(--space-xs) var(--space-sm); background: transparent; color: var(--sage-text-secondary); border-radius: var(--radius-sm); cursor: pointer; }
.sage-btn-sm { padding: 4px 12px; background: var(--sage-surface-hover); border-radius: var(--radius-sm); font-size: var(--text-xs); cursor: pointer; }

// Password gate
.mcp-password-gate { text-align: center; padding: 60px 20px; background: var(--sage-surface); border-radius: var(--radius-lg); border: 1px solid var(--sage-surface-active); }
.gate-icon { font-size: 48px; margin-bottom: var(--space-lg); }
.gate-title { font-size: var(--text-xl); font-weight: var(--font-semibold); margin-bottom: var(--space-sm); }
.gate-desc { color: var(--sage-text-tertiary); margin-bottom: var(--space-lg); }
.gate-form { display: flex; gap: var(--space-sm); justify-content: center; max-width: 300px; margin: 0 auto;
  input { flex: 1; padding: var(--space-sm) var(--space-md); background: var(--sage-surface-hover); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-md); color: var(--sage-text-primary); }
}

.mcp-toolbar { display: flex; justify-content: space-between; align-items: center; margin-bottom: var(--space-md); }
.verified-badge { color: var(--sage-success); font-size: var(--text-sm); }

// Form
.mcp-form-card { background: var(--sage-surface); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-lg); padding: var(--space-xl); margin-bottom: var(--space-xl);
  h3 { margin: 0 0 var(--space-lg); }
}
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-md); }
.form-group { &.full { grid-column: 1 / -1; }
  label { display: block; font-size: var(--text-sm); color: var(--sage-text-secondary); margin-bottom: var(--space-xs); }
  input, textarea, select { width: 100%; padding: var(--space-sm) var(--space-md); background: var(--sage-surface-hover); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-md); color: var(--sage-text-primary); font-family: inherit; font-size: var(--text-sm); &:focus { outline: none; border-color: var(--sage-accent); } }
}
.form-actions { display: flex; gap: var(--space-sm); justify-content: flex-end; margin-top: var(--space-lg); }

// Server cards
.mcp-server-card { background: var(--sage-surface); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-lg); margin-bottom: var(--space-md); overflow: hidden;
  &:hover { border-color: var(--sage-accent); }
  &.expanded { border-color: var(--sage-accent); }
}
.server-header { display: flex; justify-content: space-between; align-items: center; padding: var(--space-lg); cursor: pointer; }
.server-name { font-weight: var(--font-semibold); margin-bottom: 4px; }
.server-meta { display: flex; align-items: center; gap: var(--space-xs); font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.status-dot { width: 8px; height: 8px; border-radius: 50%; &.status-active { background: var(--sage-success); } &.status-inactive { background: var(--sage-text-muted); } &.status-error { background: var(--sage-error); } }
.divider { color: var(--sage-text-muted); }
.server-actions { display: flex; align-items: center; gap: var(--space-sm); }
.switch { position: relative; width: 36px; height: 20px; input { opacity: 0; width: 0; height: 0; } .slider { position: absolute; cursor: pointer; inset: 0; background: var(--sage-text-muted); border-radius: 20px; transition: 0.3s; &:before { content: ""; position: absolute; height: 14px; width: 14px; left: 3px; bottom: 3px; background: white; border-radius: 50%; transition: 0.3s; } } input:checked + .slider { background: var(--sage-accent); } input:checked + .slider:before { transform: translateX(16px); } }
.action-btn { padding: 4px 10px; border-radius: var(--radius-sm); font-size: var(--text-xs); background: var(--sage-surface-active); color: var(--sage-text-primary); cursor: pointer; &:hover { background: var(--sage-surface-hover); } &.danger { color: var(--sage-error); &:hover { background: rgba(239, 68, 68, 0.1); } } }

.server-body { border-top: 1px solid var(--sage-surface-active); padding: var(--space-lg); }
.body-section { margin-bottom: var(--space-lg); &:last-child { margin-bottom: 0; } }
.section-title { font-size: var(--text-sm); font-weight: var(--font-semibold); margin-bottom: var(--space-sm); color: var(--sage-text-secondary); }
.config-grid { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-sm); }
.config-item { .label { font-size: var(--text-xs); color: var(--sage-text-muted); } .value { font-size: var(--text-sm); &.mono { font-family: var(--font-mono); font-size: var(--text-xs); } } }
.tools-list { display: flex; flex-wrap: wrap; gap: var(--space-xs); }
.tool-tag { font-size: var(--text-xs); padding: 2px 8px; background: var(--sage-surface-active); border-radius: var(--radius-full); color: var(--sage-accent-light); }
.no-tools { font-size: var(--text-xs); color: var(--sage-text-muted); }
.op-btns { display: flex; gap: var(--space-sm); }
.logs pre { background: var(--sage-code-bg); padding: var(--space-md); border-radius: var(--radius-md); font-size: var(--text-xs); max-height: 200px; overflow: auto; font-family: var(--font-mono); }

.mcp-empty { text-align: center; color: var(--sage-text-muted); padding: var(--space-3xl); }
</style>