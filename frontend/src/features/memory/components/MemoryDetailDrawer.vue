<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useMemoryStore } from '@/features/memory/store'

const props = defineProps<{ open: boolean; memoryKey: string | null }>()
const emit = defineEmits<{ close: [] }>()

const memoryStore = useMemoryStore()

const editing = ref(false)
const formContent = ref('')
const formConfidence = ref(0.8)
const formEntities = ref('')
const formError = ref<string | null>(null)
const saving = ref(false)

// 2-step delete confirmation
const confirmDelete = ref(false)
const deleting = ref(false)

watch(
  () => [props.open, props.memoryKey] as const,
  async ([isOpen, key]) => {
    if (isOpen && key) {
      editing.value = false
      confirmDelete.value = false
      formError.value = null
      await memoryStore.loadDetail(key)
      // Initialise the form from the loaded detail.
      const d = memoryStore.currentDetail
      if (d) {
        formContent.value = d.content
        formConfidence.value = d.confidence
        formEntities.value = (d.entities || []).join(', ')
      }
    }
  },
  { immediate: true }
)

const detail = computed(() => memoryStore.currentDetail)

function fmtDate(iso: string) {
  if (!iso) return '—'
  return iso.length >= 16 ? iso.replace('T', ' ').slice(0, 19) : iso
}

function closeDrawer() {
  editing.value = false
  confirmDelete.value = false
  memoryStore.clearDetail()
  emit('close')
}

async function onSave() {
  if (!detail.value) return
  formError.value = null
  saving.value = true
  try {
    const entities = formEntities.value
      .split(/[,，、\s]+/)
      .map(s => s.trim())
      .filter(Boolean)
    await memoryStore.updateMemory(detail.value.key, {
      content: formContent.value.trim(),
      confidence: Number(formConfidence.value),
      entities,
    })
    editing.value = false
  } catch (e: any) {
    formError.value = e?.message || '保存失败'
  } finally {
    saving.value = false
  }
}

function onCancelEdit() {
  if (!detail.value) return
  formContent.value = detail.value.content
  formConfidence.value = detail.value.confidence
  formEntities.value = (detail.value.entities || []).join(', ')
  editing.value = false
  formError.value = null
}

async function onDelete() {
  if (!detail.value) return
  if (!confirmDelete.value) {
    confirmDelete.value = true
    return
  }
  deleting.value = true
  try {
    await memoryStore.deleteMemory(detail.value.key)
    closeDrawer()
  } catch (e: any) {
    formError.value = e?.message || '删除失败'
  } finally {
    deleting.value = false
  }
}

const TYPE_LABEL: Record<string, string> = {
  preference: '偏好', fact: '事实', entity: '实体', event: '事件',
}
const SOURCE_LABEL: Record<string, string> = {
  chat: 'Chat', mcp: 'MCP', web: 'Web',
}
function typeLabel(t: string) { return TYPE_LABEL[t] || t }
function sourceLabel(s: string | null) { return s ? (SOURCE_LABEL[s] || s) : '—' }
</script>

<template>
  <div v-if="open" class="drawer-mask" @click.self="closeDrawer">
    <aside class="drawer" role="dialog" aria-label="记忆详情">
      <header class="drawer-head">
        <h3>记忆详情</h3>
        <button class="close-btn" @click="closeDrawer" aria-label="关闭">✕</button>
      </header>

      <div v-if="memoryStore.detailLoading" class="drawer-body loading">
        <p>加载中…</p>
      </div>
      <div v-else-if="memoryStore.detailError" class="drawer-body err">
        <p>加载失败:{{ memoryStore.detailError }}</p>
      </div>
      <div v-else-if="detail" class="drawer-body">
        <!-- Read view -->
        <template v-if="!editing">
          <div class="row">
            <span class="type-pill" :data-type="detail.type">{{ typeLabel(detail.type) }}</span>
            <span class="meta">关键词: <em>{{ detail.keyword || '—' }}</em></span>
            <span class="meta conf">置信度 {{ Math.round(detail.confidence * 100) }}%</span>
          </div>

          <section class="block">
            <h4>内容</h4>
            <p class="content-text">{{ detail.content }}</p>
          </section>

          <section class="block grid">
            <div><span class="lbl">来源</span><span class="val">{{ sourceLabel(detail.source) }}</span></div>
            <div><span class="lbl">来源会话</span><span class="val mono">{{ detail.source_session || '—' }}</span></div>
            <div><span class="lbl">创建时间</span><span class="val">{{ fmtDate(detail.created_at) }}</span></div>
            <div><span class="lbl">更新时间</span><span class="val">{{ fmtDate(detail.updated_at) }}</span></div>
          </section>

          <section class="block" v-if="detail.entities && detail.entities.length">
            <h4>相关实体</h4>
            <div class="chips">
              <span v-for="e in detail.entities" :key="e" class="chip">{{ e }}</span>
            </div>
          </section>

          <section class="block" v-if="detail.metadata && Object.keys(detail.metadata).length">
            <h4>元数据</h4>
            <details class="meta-details">
              <summary>查看 JSON</summary>
              <pre class="json">{{ JSON.stringify(detail.metadata, null, 2) }}</pre>
            </details>
          </section>

          <div v-if="formError" class="form-err">{{ formError }}</div>

          <footer class="actions">
            <button class="sage-btn-primary" @click="editing = true">编辑</button>
            <button class="danger-btn" @click="onDelete">
              {{ confirmDelete ? '再次点击确认删除' : '删除' }}
            </button>
          </footer>
        </template>

        <!-- Edit view -->
        <template v-else>
          <section class="block">
            <h4>内容</h4>
            <textarea v-model="formContent" rows="4" class="ta"></textarea>
          </section>
          <section class="block grid">
            <label class="field">
              <span class="lbl">置信度 ({{ Math.round(formConfidence * 100) }}%)</span>
              <input type="range" min="0" max="1" step="0.05" v-model.number="formConfidence" />
            </label>
            <label class="field">
              <span class="lbl">相关实体 (逗号分隔)</span>
              <input type="text" v-model="formEntities" placeholder="e.g. Python, VS Code" />
            </label>
          </section>
          <div v-if="formError" class="form-err">{{ formError }}</div>
          <footer class="actions">
            <button class="sage-btn-primary" @click="onSave" :disabled="saving">
              {{ saving ? '保存中…' : '保存' }}
            </button>
            <button class="ghost-btn" @click="onCancelEdit" :disabled="saving">取消</button>
          </footer>
        </template>
      </div>
    </aside>
  </div>
</template>

<style lang="scss" scoped>
.drawer-mask {
  position: fixed; inset: 0; background: rgba(0, 0, 0, 0.45);
  display: flex; justify-content: flex-end; z-index: 1000;
}
.drawer {
  width: min(560px, 100vw); height: 100%;
  background: var(--sage-bg); border-left: 1px solid var(--sage-surface-active);
  display: flex; flex-direction: column;
  box-shadow: -8px 0 24px rgba(0, 0, 0, 0.18);
  animation: slide-in 0.18s ease-out;
}
@keyframes slide-in { from { transform: translateX(40px); opacity: 0; } to { transform: translateX(0); opacity: 1; } }

.drawer-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: var(--space-md) var(--space-lg);
  border-bottom: 1px solid var(--sage-surface-active);
  h3 { margin: 0; font-size: var(--text-lg); }
}
.close-btn {
  background: transparent; border: none; color: var(--sage-text-tertiary);
  font-size: var(--text-lg); cursor: pointer; padding: 4px 8px;
  &:hover { color: var(--sage-text-primary); }
}

.drawer-body {
  flex: 1; overflow-y: auto; padding: var(--space-lg);
  display: flex; flex-direction: column; gap: var(--space-md);
  &.loading, &.err {
    align-items: center; justify-content: center; color: var(--sage-text-tertiary);
  }
  &.err { color: var(--sage-error); }
}

.row {
  display: flex; align-items: center; gap: var(--space-sm); flex-wrap: wrap;
}
.type-pill {
  font-size: var(--text-xs); padding: 2px 8px; border-radius: var(--radius-full);
  background: var(--sage-surface-active); color: var(--sage-text-secondary);
  &[data-type="preference"] { background: rgba(139, 92, 246, 0.18); color: #8b5cf6; }
  &[data-type="fact"] { background: rgba(59, 130, 246, 0.18); color: #3b82f6; }
  &[data-type="entity"] { background: rgba(34, 197, 94, 0.18); color: #22c55e; }
  &[data-type="event"] { background: rgba(245, 158, 11, 0.18); color: #f59e0b; }
}
.meta { font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.conf { margin-left: auto; }

.block {
  background: var(--sage-surface); border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md); padding: var(--space-md);
  h4 { margin: 0 0 var(--space-xs); font-size: var(--text-sm); color: var(--sage-text-tertiary); font-weight: var(--font-medium); text-transform: uppercase; letter-spacing: 0.5px; }
}
.block.grid { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-md); }
.lbl { display: block; font-size: var(--text-xs); color: var(--sage-text-tertiary); margin-bottom: 2px; }
.val { color: var(--sage-text-primary); font-size: var(--text-sm); }
.val.mono { font-family: var(--font-mono); font-size: var(--text-xs); }

.content-text {
  margin: 0; line-height: 1.55; color: var(--sage-text-primary); font-size: var(--text-sm);
  white-space: pre-wrap; word-break: break-word;
}

.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip {
  font-size: var(--text-xs); padding: 2px 8px; border-radius: var(--radius-full);
  background: var(--sage-accent); color: white;
}

.meta-details summary { cursor: pointer; font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.json {
  font-family: var(--font-mono); font-size: 12px; line-height: 1.4;
  background: var(--sage-bg); border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-sm); padding: var(--space-sm);
  margin-top: var(--space-xs); overflow-x: auto;
  color: var(--sage-text-secondary);
}

.field { display: block; }
.field input[type="text"] {
  width: 100%; padding: 6px 10px; background: var(--sage-bg);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
  color: var(--sage-text-primary); font-size: var(--text-sm);
}
.field input[type="range"] { width: 100%; }
.ta {
  width: 100%; padding: var(--space-sm); background: var(--sage-bg);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-sm);
  color: var(--sage-text-primary); font-size: var(--text-sm);
  font-family: inherit; resize: vertical;
}

.form-err {
  font-size: var(--text-xs); padding: 8px 12px; border-radius: var(--radius-sm);
  background: rgba(239, 68, 68, 0.12); color: var(--sage-error);
}

.actions {
  display: flex; gap: var(--space-sm); justify-content: flex-end;
  padding-top: var(--space-sm); border-top: 1px solid var(--sage-surface-active);
}
.sage-btn-primary {
  padding: 8px 16px; background: var(--sage-accent); color: white;
  border-radius: var(--radius-md); font-size: var(--text-sm); cursor: pointer; border: none;
  &:hover:not(:disabled) { background: var(--sage-accent-light); }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}
.ghost-btn {
  padding: 8px 16px; background: transparent; color: var(--sage-text-secondary);
  border: 1px solid var(--sage-surface-active); border-radius: var(--radius-md);
  font-size: var(--text-sm); cursor: pointer;
  &:hover:not(:disabled) { color: var(--sage-text-primary); }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}
.danger-btn {
  padding: 8px 16px; background: transparent; color: var(--sage-error);
  border: 1px solid var(--sage-error); border-radius: var(--radius-md);
  font-size: var(--text-sm); cursor: pointer; margin-right: auto;
  &:hover { background: var(--sage-error); color: white; }
}
</style>
