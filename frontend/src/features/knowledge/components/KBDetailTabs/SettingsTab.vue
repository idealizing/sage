<script setup lang="ts">
import { ref, computed, inject } from 'vue'
import { useRouter } from 'vue-router'
import { useKnowledgeStore } from '@/features/knowledge/store'

defineProps<{
  kbId: string
}>()

const store = useKnowledgeStore()
const modalRef = inject<any>('modal')
const toastRef = inject<any>('toast')
const router = useRouter()

const kb = computed(() => store.currentKB)
const canManage = computed(() => {
  const r = kb.value?.role
  return r === 'owner' || r === 'editor'
})
const canDelete = computed(() => kb.value?.role === 'owner')

const editingName = ref('')
const editingDesc = ref('')

function startEdit() {
  editingName.value = kb.value?.name || ''
  editingDesc.value = kb.value?.description || ''
}

async function save() {
  if (!kb.value) return
  if (!editingName.value.trim()) return
  try {
    await store.updateKnowledgeBase(kb.value.id, {
      name: editingName.value.trim(),
      description: editingDesc.value.trim()
    })
    toastRef?.value?.success('已保存')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '保存失败')
  }
}

async function archive() {
  if (!kb.value) return
  const ok = await modalRef?.value?.confirm(
    `确定归档「${kb.value.name}」?归档后默认列表不再显示。`,
    '归档知识库'
  )
  if (!ok) return
  try {
    await store.archiveKnowledgeBase(kb.value.id)
    toastRef?.value?.success('已归档')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '归档失败')
  }
}

async function unarchive() {
  if (!kb.value) return
  try {
    await store.unarchiveKnowledgeBase(kb.value.id)
    toastRef?.value?.success('已恢复')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '恢复失败')
  }
}

async function deleteKb() {
  if (!kb.value) return
  // 二步:让用户输入 KB 名称以确认(防误触,防脚本/快捷键误触)
  const ok = await modalRef?.value?.form({
    title: `删除「${kb.value.name}」`,
    fields: [
      {
        name: 'confirm_name', label: '请输入知识库名称以确认',
        type: 'text', required: true,
        placeholder: kb.value.name
      }
    ]
  })
  if (!ok?.confirm_name || ok.confirm_name.trim() !== kb.value.name) {
    if (ok) toastRef?.value?.error('名称不匹配,已取消')
    return
  }
  try {
    await store.deleteKnowledgeBase(kb.value.id)
    toastRef?.value?.success('已删除')
    router.push('/knowledge')
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '删除失败')
  }
}
</script>

<template>
  <div v-if="kb" class="settings-tab">
    <!-- 基本信息 -->
    <section class="settings-section">
      <header class="section-header">
        <h3>基本信息</h3>
        <p class="hint">名称和描述会显示在 KB 列表和详情头部。</p>
      </header>
      <form v-if="canManage" class="info-form" @submit.prevent="save">
        <label class="form-row">
          <span class="row-label">名称</span>
          <input v-model="editingName" type="text" class="form-input" required />
        </label>
        <label class="form-row">
          <span class="row-label">描述</span>
          <textarea v-model="editingDesc" rows="3" class="form-input" />
        </label>
        <div class="form-actions">
          <button class="sage-btn-primary" type="submit"
                  :disabled="!editingName.trim()">保存</button>
          <button class="sage-btn-secondary" type="button" @click="startEdit">重置</button>
        </div>
      </form>
      <div v-else class="readonly-block">
        <div class="row-label">名称</div>
        <div class="row-value">{{ kb.name }}</div>
        <div class="row-label">描述</div>
        <div class="row-value">{{ kb.description || '—' }}</div>
      </div>
    </section>

    <!-- 归档 / 恢复 -->
    <section v-if="canManage" class="settings-section">
      <header class="section-header">
        <h3>归档</h3>
        <p class="hint">归档后 KB 不会从列表中消失,只是默认筛选不再显示。</p>
      </header>
      <div class="row-actions">
        <button v-if="kb.status === 'active'" class="sage-btn-secondary" @click="archive">归档</button>
        <button v-else class="sage-btn-primary" @click="unarchive">取消归档</button>
        <span class="status-line">当前状态: <strong>{{ kb.status === 'active' ? '活跃' : '已归档' }}</strong></span>
      </div>
    </section>

    <!-- 危险区:删除 -->
    <section v-if="canDelete" class="settings-section danger-zone">
      <header class="section-header">
        <h3>危险区</h3>
        <p class="hint">删除知识库会同时清除其所有文档、分块、向量,不可恢复。</p>
      </header>
      <button class="sage-btn-danger" @click="deleteKb">删除知识库…</button>
    </section>
  </div>
  <div v-else class="empty">加载中…</div>
</template>

<style lang="scss" scoped>
.settings-tab { display: flex; flex-direction: column; gap: var(--space-xl); }
.settings-section {
  padding: var(--space-lg);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  display: flex; flex-direction: column; gap: var(--space-md);
  &.danger-zone { border-color: rgba(239, 68, 68, 0.3); }
}
.section-header h3 { margin: 0 0 4px; font-size: var(--text-lg); }
.hint { margin: 0; font-size: var(--text-xs); color: var(--sage-text-tertiary); }

.info-form { display: flex; flex-direction: column; gap: var(--space-md); }
.form-row { display: flex; flex-direction: column; gap: 4px; }
.row-label { font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.form-input {
  background: var(--sage-bg);
  border: 1px solid var(--sage-surface-active);
  color: var(--sage-text-primary);
  font-size: var(--text-sm);
  padding: 8px 10px; border-radius: var(--radius-sm); outline: none;
  &:focus { border-color: var(--sage-accent); }
}
.form-actions { display: flex; gap: var(--space-sm); }

.readonly-block { display: flex; flex-direction: column; gap: 4px; }
.row-value { color: var(--sage-text-primary); font-size: var(--text-sm); }

.row-actions { display: flex; align-items: center; gap: var(--space-md); }
.status-line { font-size: var(--text-sm); color: var(--sage-text-tertiary); }

.sage-btn-primary {
  padding: 6px 14px; background: var(--sage-accent); color: white;
  border: none; border-radius: var(--radius-sm); font-size: var(--text-sm); cursor: pointer;
  &:hover:not(:disabled) { background: var(--sage-accent-light); }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}
.sage-btn-secondary {
  padding: 6px 14px; background: var(--sage-surface-active); color: var(--sage-text-primary);
  border: none; border-radius: var(--radius-sm); font-size: var(--text-sm); cursor: pointer;
  &:hover { background: var(--sage-surface-hover); }
}
.sage-btn-danger {
  padding: 8px 18px; background: var(--sage-error); color: white;
  border: none; border-radius: var(--radius-sm); font-size: var(--text-sm); cursor: pointer;
  &:hover { opacity: 0.9; }
}

.empty { padding: var(--space-3xl); text-align: center; color: var(--sage-text-tertiary); }
</style>
