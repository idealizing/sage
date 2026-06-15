<script setup lang="ts">
/**
 * SettingsTab — KB 设置 tab(基本信息 / 归档 / 危险区删除)。
 *
 * Phase 5 改造:
 *  - inject<any>('modal'|'toast') → useModal / useToast
 *  - 4 处 sage-btn-{primary,secondary,danger} → Button variant
 *  - 自实现 .form-input / .form-row → Input / Textarea 原语 + label 关联
 *  - <form> @submit.prevent 保持(原行为)
 *  - 8 色 danger-zone border → status-error-border
 *  - getApiErrorMessage 统一错误归一
 */
import { ref, computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useKnowledgeStore } from '@/features/knowledge/store'
import { Button, Input, Textarea, Alert } from '@/shared/components'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

defineProps<{
  kbId: string
}>()

const store = useKnowledgeStore()
const modal = useModal()
const toast = useToast()
const router = useRouter()

const kb = computed(() => store.currentKB)
const canManage = computed(() => {
  const r = kb.value?.role
  return r === 'owner' || r === 'editor'
})
const canDelete = computed(() => kb.value?.role === 'owner')

const editingName = ref('')
const editingDesc = ref('')
const saveError = ref<string | null>(null)

// kb 切换时初始化(从 KB 详情页切到另一个 KB 时,editing* 应该跟新 KB 同步)
watch(kb, (k) => {
  if (k) {
    editingName.value = k.name
    editingDesc.value = k.description || ''
  }
}, { immediate: true })

async function save() {
  if (!kb.value) return
  if (!editingName.value.trim()) return
  saveError.value = null
  try {
    await store.updateKnowledgeBase(kb.value.id, {
      name: editingName.value.trim(),
      description: editingDesc.value.trim(),
    })
    toast.success('已保存')
  } catch (e: unknown) {
    saveError.value = getApiErrorMessage(e, '保存失败')
  }
}

function resetForm() {
  if (!kb.value) return
  editingName.value = kb.value.name
  editingDesc.value = kb.value.description || ''
  saveError.value = null
}

async function archive() {
  if (!kb.value) return
  const ok = await modal.confirm(
    `确定归档「${kb.value.name}」?归档后默认列表不再显示。`,
    '归档知识库'
  )
  if (!ok) return
  try {
    await store.archiveKnowledgeBase(kb.value.id)
    toast.success('已归档')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '归档失败'))
  }
}

async function unarchive() {
  if (!kb.value) return
  try {
    await store.unarchiveKnowledgeBase(kb.value.id)
    toast.success('已恢复')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '恢复失败'))
  }
}

async function deleteKb() {
  if (!kb.value) return
  const result = await modal.form({
    title: `删除「${kb.value.name}」`,
    fields: [
      {
        name: 'confirm_name',
        label: '请输入知识库名称以确认',
        type: 'text',
        required: true,
        placeholder: kb.value.name,
      },
    ],
  })
  if (!result?.confirm_name || result.confirm_name.trim() !== kb.value.name) {
    if (result) toast.error('名称不匹配,已取消')
    return
  }
  try {
    await store.deleteKnowledgeBase(kb.value.id)
    toast.success('已删除')
    router.push('/knowledge')
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '删除失败'))
  }
}
</script>

<template>
  <div
    v-if="kb"
    class="settings-tab"
  >
    <!-- 基本信息 -->
    <section class="settings-section">
      <header class="section-header">
        <h3>基本信息</h3>
        <p class="hint">
          名称和描述会显示在 KB 列表和详情头部。
        </p>
      </header>
      <form
        v-if="canManage"
        class="info-form"
        @submit.prevent="save"
      >
        <label class="form-row">
          <span class="row-label">名称</span>
          <Input
            v-model="editingName"
            type="text"
            :required="true"
          />
        </label>
        <label class="form-row">
          <span class="row-label">描述</span>
          <Textarea
            v-model="editingDesc"
            :rows="3"
          />
        </label>
        <Alert
          v-if="saveError"
          variant="error"
        >
          {{ saveError }}
        </Alert>
        <div class="form-actions">
          <Button
            type="submit"
            variant="primary"
            size="sm"
            :disabled="!editingName.trim()"
          >
            保存
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            @click="resetForm"
          >
            重置
          </Button>
        </div>
      </form>
      <div
        v-else
        class="readonly-block"
      >
        <div class="row-label">
          名称
        </div>
        <div class="row-value">
          {{ kb.name }}
        </div>
        <div class="row-label">
          描述
        </div>
        <div class="row-value">
          {{ kb.description || '—' }}
        </div>
      </div>
    </section>

    <!-- 归档 / 恢复 -->
    <section
      v-if="canManage"
      class="settings-section"
    >
      <header class="section-header">
        <h3>归档</h3>
        <p class="hint">
          归档后 KB 不会从列表中消失,只是默认筛选不再显示。
        </p>
      </header>
      <div class="row-actions">
        <Button
          v-if="kb.status === 'active'"
          variant="secondary"
          size="sm"
          @click="archive"
        >
          归档
        </Button>
        <Button
          v-else
          variant="primary"
          size="sm"
          @click="unarchive"
        >
          取消归档
        </Button>
        <span class="status-line">当前状态: <strong>{{ kb.status === 'active' ? '活跃' : '已归档' }}</strong></span>
      </div>
    </section>

    <!-- 危险区 -->
    <section
      v-if="canDelete"
      class="settings-section settings-section--danger"
    >
      <header class="section-header">
        <h3>危险区</h3>
        <p class="hint">
          删除知识库会同时清除其所有文档、分块、向量,不可恢复。
        </p>
      </header>
      <Button
        variant="danger"
        size="md"
        @click="deleteKb"
      >
        删除知识库…
      </Button>
    </section>
  </div>
  <div
    v-else
    class="empty"
  >
    加载中…
  </div>
</template>

<style lang="scss" scoped>
.settings-tab { display: flex; flex-direction: column; gap: var(--space-xl); }
.settings-section {
  padding: var(--space-lg);
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  display: flex; flex-direction: column; gap: var(--space-md);

  &--danger { border-color: var(--color-status-error-border); }
}
.section-header h3 {
  margin: 0 0 4px;
  font-family: var(--font-display);
  font-size: var(--text-lg);
  line-height: var(--lh-snug);
  color: var(--color-text-heading);
}
.hint { margin: 0; font-size: var(--text-xs); color: var(--color-text-tertiary); }

.info-form { display: flex; flex-direction: column; gap: var(--space-md); }
.form-row { display: flex; flex-direction: column; gap: 4px; }
.row-label { font-size: var(--text-xs); color: var(--color-text-tertiary); }
.form-actions { display: flex; gap: var(--space-sm); }

.readonly-block { display: flex; flex-direction: column; gap: 4px; }
.row-value { color: var(--color-text-primary); font-size: var(--text-sm); }

.row-actions { display: flex; align-items: center; gap: var(--space-md); }
.status-line { font-size: var(--text-sm); color: var(--color-text-tertiary); }

.empty { padding: var(--space-3xl); text-align: center; color: var(--color-text-tertiary); }
</style>
