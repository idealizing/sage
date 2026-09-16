<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CircleCheck, Pin, RotateCcw } from 'lucide-vue-next'
import { useMemoryStore } from '@/features/memory/store'
import type { MemoryReviveRequest } from '@/features/memory/api'
import { fmtDateTime } from '@/shared/utils/format'
import { typeLabel } from '@/shared/utils/labels'
import { Alert, Button, Select } from '@/shared/components'
import type { SelectOption } from '@/shared/components'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const props = defineProps<{
  memoryKey: string | null
}>()

const emit = defineEmits<{
  closed: []
}>()

const memoryStore = useMemoryStore()
const modal = useModal()
const toast = useToast()
const detail = computed(() => memoryStore.currentDetail)

const editing = ref(false)
const formContent = ref('')
const formError = ref<string | null>(null)
const saving = ref(false)
const deleting = ref(false)
const acting = ref(false)
const actionError = ref<string | null>(null)
const reviveFormOpen = ref(false)
const reviveStrategy = ref<'extend' | 'clear' | 'pin'>('extend')
const reviveDays = ref(7)

const reviveStrategyOptions: SelectOption[] = [
  { value: 'extend', label: '延长有效期' },
  { value: 'clear', label: '改为永久' },
  { value: 'pin', label: '恢复并钉选' },
]

const canEdit = computed(() => detail.value?.lifecycle === 'active')

const lifecycleText = computed(() => {
  const memory = detail.value
  if (!memory) return ''
  if (memory.lifecycle === 'forgotten') return '已遗忘'
  if (memory.is_pinned) return '已钉选'
  if (memory.forget_policy?.kind === 'ttl') return '定时记忆'
  if (memory.forget_policy?.kind === 'goal') return '目标记忆'
  return '永久'
})

const policyText = computed(() => {
  const memory = detail.value
  if (!memory) return null
  if (memory.lifecycle === 'forgotten') {
    const reasons: Record<string, string> = {
      ttl_expired: '到期遗忘',
      goal_completed: '目标已完成',
      goal_max_age: '目标超时',
      manual: '手动遗忘',
      superseded: '已被新记忆取代',
    }
    const reason = memory.forgotten_reason ? reasons[memory.forgotten_reason] ?? memory.forgotten_reason : '已遗忘'
    return `${reason} · ${fmtDateTime(memory.forgotten_at)}`
  }
  if (memory.is_pinned) return '已钉选，不会自动遗忘'
  if (memory.forget_policy?.kind === 'ttl') {
    return `${fmtDateTime(memory.forget_policy.expires_at)} 自动遗忘`
  }
  if (memory.forget_policy?.kind === 'goal') {
    return `完成条件：${memory.forget_policy.goal_description}`
  }
  return null
})

watch(
  () => props.memoryKey,
  async (key) => {
    if (!key) return
    editing.value = false
    reviveFormOpen.value = false
    formError.value = null
    actionError.value = null
    await memoryStore.loadDetail(key, 'all')
    formContent.value = memoryStore.currentDetail?.content ?? ''
  },
  { immediate: true },
)

function startEditing() {
  if (!detail.value) return
  formContent.value = detail.value.content
  formError.value = null
  editing.value = true
}

async function save() {
  if (!detail.value || !formContent.value.trim()) return
  saving.value = true
  formError.value = null
  try {
    await memoryStore.updateMemory(detail.value.key, { content: formContent.value.trim() })
    editing.value = false
    toast.success('已保存')
  } catch (error: unknown) {
    formError.value = getApiErrorMessage(error, '保存失败')
  } finally {
    saving.value = false
  }
}

async function remove() {
  if (!detail.value || !await modal.confirm('删除后无法恢复。', '永久删除', { danger: true })) return
  deleting.value = true
  actionError.value = null
  try {
    await memoryStore.deleteMemory(detail.value.key)
    toast.success('已永久删除')
    emit('closed')
  } catch (error: unknown) {
    actionError.value = getApiErrorMessage(error, '删除失败')
  } finally {
    deleting.value = false
  }
}

async function pin() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    await memoryStore.pinMemory(detail.value.key)
    toast.success('已钉选')
  } catch (error: unknown) {
    actionError.value = getApiErrorMessage(error, '钉选失败')
  } finally {
    acting.value = false
  }
}

async function unpin() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    const updated = await memoryStore.unpinMemory(detail.value.key)
    toast.info(updated.lifecycle === 'forgotten' ? '已取消钉选并遗忘' : '已取消钉选')
  } catch (error: unknown) {
    actionError.value = getApiErrorMessage(error, '操作失败')
  } finally {
    acting.value = false
  }
}

async function forget() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    await memoryStore.forgetMemory(detail.value.key)
    toast.success('已遗忘')
  } catch (error: unknown) {
    actionError.value = getApiErrorMessage(error, '操作失败')
  } finally {
    acting.value = false
  }
}

async function completeGoal() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    await memoryStore.completeGoalMemory(detail.value.key)
    toast.success('目标已完成')
  } catch (error: unknown) {
    actionError.value = getApiErrorMessage(error, '标记失败')
  } finally {
    acting.value = false
  }
}

function requestRevive() {
  if (detail.value?.forget_policy?.kind === 'ttl') {
    reviveStrategy.value = 'extend'
    reviveDays.value = 7
    reviveFormOpen.value = true
    return
  }
  void revive()
}

async function revive() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    const payload: MemoryReviveRequest = {}
    if (detail.value.forget_policy?.kind === 'ttl') {
      if (reviveStrategy.value === 'extend') payload.new_expires_in_days = reviveDays.value
      else if (reviveStrategy.value === 'clear') payload.clear_policy = true
      else payload.pin_after_revive = true
    }
    await memoryStore.reviveMemory(detail.value.key, payload)
    reviveFormOpen.value = false
    toast.success('已恢复')
  } catch (error: unknown) {
    actionError.value = getApiErrorMessage(error, '恢复失败')
  } finally {
    acting.value = false
  }
}
</script>

<template>
  <div class="memory-detail">
    <div
      v-if="memoryStore.detailLoading"
      class="memory-detail__status"
    >
      加载中…
    </div>
    <Alert
      v-else-if="memoryStore.detailError"
      variant="error"
      title="加载失败"
    >
      {{ memoryStore.detailError }}
    </Alert>
    <div
      v-else-if="!detail"
      class="memory-detail__status"
    >
      暂无数据
    </div>

    <template v-else-if="!editing">
      <details class="disclosure">
        <summary>记忆详情</summary><div class="memory-detail__meta">
          <span>{{ typeLabel(detail.type) }}</span>
          <span>{{ lifecycleText }}</span>
          <time :datetime="detail.updated_at">更新于 {{ fmtDateTime(detail.updated_at) }}</time>
        </div>
      </details>

      <p class="memory-detail__content">
        {{ detail.content }}
      </p>

      <p
        v-if="policyText"
        class="memory-detail__policy"
      >
        {{ policyText }}
      </p>

      <Alert
        v-if="formError || actionError"
        variant="error"
      >
        {{ formError || actionError }}
      </Alert>

      <form
        v-if="reviveFormOpen"
        class="memory-detail__revive"
        @submit.prevent="revive"
      >
        <Select
          v-model="reviveStrategy"
          class="memory-detail__revive-select"
          :options="reviveStrategyOptions"
        />
        <input
          v-if="reviveStrategy === 'extend'"
          v-model.number="reviveDays"
          type="number"
          min="1"
          aria-label="有效天数"
        >
        <Button
          variant="secondary"
          size="sm"
          :disabled="acting"
          @click="reviveFormOpen = false"
        >
          取消
        </Button>
        <Button
          type="submit"
          size="sm"
          :loading="acting"
        >
          恢复
        </Button>
      </form>

      <footer class="memory-detail__actions">
        <template v-if="canEdit">
          <Button
            size="sm"
            :disabled="acting"
            @click="startEditing"
          >
            编辑
          </Button>
          <Button
            v-if="!detail.is_pinned"
            variant="secondary"
            size="sm"
            :loading="acting"
            @click="pin"
          >
            <template #iconLeft>
              <Pin
                :size="14"
                aria-hidden="true"
              />
            </template>
            钉选
          </Button>
          <Button
            v-else
            variant="secondary"
            size="sm"
            :loading="acting"
            @click="unpin"
          >
            取消钉选
          </Button>
          <Button
            v-if="detail.type === 'goal' && detail.forget_policy?.kind === 'goal' && !detail.forget_policy.completed"
            variant="secondary"
            size="sm"
            :loading="acting"
            @click="completeGoal"
          >
            <template #iconLeft>
              <CircleCheck
                :size="14"
                aria-hidden="true"
              />
            </template>
            完成
          </Button>
          <Button
            variant="secondary"
            size="sm"
            :loading="acting"
            @click="forget"
          >
            遗忘
          </Button>
        </template>
        <Button
          v-else-if="!reviveFormOpen"
          size="sm"
          :loading="acting"
          @click="requestRevive"
        >
          <template #iconLeft>
            <RotateCcw
              :size="14"
              aria-hidden="true"
            />
          </template>
          恢复
        </Button>
        <Button
          variant="danger-ghost"
          size="sm"
          :loading="deleting"
          :disabled="acting"
          @click="remove"
        >
          删除
        </Button>
      </footer>
    </template>

    <form
      v-else
      class="memory-detail__edit"
      @submit.prevent="save"
    >
      <textarea
        v-model="formContent"
        rows="7"
        aria-label="记忆内容"
      />
      <Alert
        v-if="formError"
        variant="error"
      >
        {{ formError }}
      </Alert>
      <footer class="memory-detail__actions">
        <Button
          type="submit"
          size="sm"
          :loading="saving"
          :disabled="!formContent.trim()"
        >
          保存
        </Button>
        <Button
          variant="secondary"
          size="sm"
          :disabled="saving"
          @click="editing = false"
        >
          取消
        </Button>
      </footer>
    </form>
  </div>
</template>

<style scoped>
.memory-detail { display: flex; flex-direction: column; gap: var(--space-lg); }
.memory-detail__status { padding: var(--space-3xl) 0; color: var(--color-text-muted); text-align: center; }
.memory-detail__meta { display: flex; flex-wrap: wrap; gap: var(--space-md); color: var(--color-text-muted); font-size: var(--text-xs); }
.memory-detail__meta time { margin-left: auto; }
.memory-detail__content { margin: 0; color: var(--color-text-primary); line-height: var(--lh-loose); white-space: pre-wrap; }
.memory-detail__policy { margin: 0; padding: var(--space-sm) var(--space-md); border-radius: var(--radius-sm); color: var(--color-text-secondary); background: var(--color-bg-surface); font-size: var(--text-sm); }
.memory-detail__actions { display: flex; flex-wrap: wrap; gap: var(--space-sm); padding-top: var(--space-sm); border-top: 1px solid var(--color-border-subtle); }
.memory-detail__actions > :last-child { margin-left: auto; }
.memory-detail__edit { display: flex; flex-direction: column; gap: var(--space-md); }
.memory-detail__edit textarea { width: 100%; padding: 10px 12px; border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); color: var(--color-text-primary); background: var(--color-bg-app); resize: vertical; }
.memory-detail__revive { display: flex; flex-wrap: wrap; gap: var(--space-sm); align-items: center; padding: var(--space-md); border-radius: var(--radius-sm); background: var(--color-bg-surface); }
.memory-detail__revive-select { min-width: 180px; flex: 1; }
.memory-detail__revive input { width: 96px; height: 36px; padding: 0 var(--space-sm); border: 1px solid var(--color-border-default); border-radius: var(--radius-sm); background: var(--color-bg-app); }
</style>
