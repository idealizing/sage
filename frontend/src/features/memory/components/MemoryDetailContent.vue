<script setup lang="ts">
/**
 * MemoryDetailContent — Drawer 内部业务内容(只读 / 编辑 / 2 步删除 / 生命周期操作)。
 *
 * Phase 4 改造:
 *  - 抽出独立组件,父级 Drawer 壳只管开关/焦点/a11y
 *  - 4 个独立 sage-btn-primary 块 → Button 变体
 *  - 8 色硬编码 type-pill → Tag variant 映射
 *  - TYPE_LABEL/SOURCE_LABEL/fmtDate 全部走 shared/utils/{labels,format}
 *  - `<form>` 包装编辑块,semantic + Enter 提交
 *  - Edit 块用 Input / Textarea / Switch 原语
 *  - 错误区改 Alert variant="error" role=alert
 *
 * rc.2 改造(生命周期):
 *  - 顶部 lifecycle 徽章(active/forgotten/pinned)
 *  - forget_policy 块展示(TTL 倒计时 / Goal 进度)
 *  - 操作按钮根据状态显示:
 *    * active 永久 → 编辑 / pin / forget / delete
 *    * active 带 TTL → 编辑 / pin / forget / delete
 *    * active 已 pinned → 编辑 / unpin / forget / delete
 *    * active goal 未完成 → 编辑 / pin / 标记完成 / delete
 *    * forgotten → revive / delete(不可编辑)
 *  - Revive 弹窗:TTL 类要选 expires_in_days / clear_policy / pin_after_revive 之一
 */
import { computed, ref, watch } from 'vue'
import { useMemoryStore } from '@/features/memory/store'
import type { MemoryReviveRequest } from '@/features/memory/api'
import { fmtDateTime, pct } from '@/shared/utils/format'
import { typeLabel, sourceLabel } from '@/shared/utils/labels'
import { Button, Tag, Input, Textarea, Alert, Modal, Select } from '@/shared/components'
import type { SelectOption } from '@/shared/components'
import { useClipboard } from '@/shared/composables/useClipboard'
import { useToast } from '@/shared/composables/useToast'
import { getApiErrorMessage } from '@/shared/utils/error'

const props = defineProps<{
  /** 抽屉里当前展示的记忆 key;null 表示没有选中 */
  memoryKey: string | null
}>()

const emit = defineEmits<{
  /** 内容已被删除 / 取消,通知父级关闭抽屉 */
  closed: []
}>()

const memoryStore = useMemoryStore()
const toast = useToast()
const clipboard = useClipboard()

// ===== Refs 必须先声明 =====
//
// 严格在 watch(immediate) 之前声明 —— watch 的 callback 在 setup 同步阶段
// 立刻执行一次,如果 callback 引用的 ref 尚未初始化,JS TDZ 会抛
// "Cannot access 'X' before initialization",组件挂载失败、整个抽屉显示
// "暂无数据"。这是首次 mount 时 props.memoryKey 已是 valid key 的场景下
// 暴露的产线 bug(props.memoryKey=null 时 watch 第一行就 `if(!key) return`,
// 不会触发 TDZ,所以之前侥幸跑过 immediate 那次没炸)。
const detail = computed(() => memoryStore.currentDetail)

const editing = ref(false)
const formContent = ref('')
const formConfidence = ref(0.8)
const formEntities = ref('')
const formError = ref<string | null>(null)
const saving = ref(false)

// 2-step delete confirmation(同 rc.1 行为):第一次点红,第二次真删
const confirmDelete = ref(false)
const deleting = ref(false)

// rc.2 lifecycle action state(避免和 saving / deleting 冲突)
const acting = ref(false)
const actionError = ref<string | null>(null)

// rc.2 revive modal state
const reviveModalOpen = ref(false)
const reviveStrategy = ref<'extend' | 'clear' | 'pin'>('extend')
const reviveDays = ref(7)

// ===== watch 必须在 ref 声明之后 =====
// 跟原 MemoryDetailDrawer 行为一致:抽屉打开 + key 变化 → loadDetail + 初始化表单
// rc.2:抽屉里要看 forgotten 详情,所以 loadDetail 用 lifecycle='all'
watch(
  () => props.memoryKey,
  async (key) => {
    if (!key) return
    editing.value = false
    confirmDelete.value = false
    formError.value = null
    actionError.value = null
    await memoryStore.loadDetail(key, 'all')
    const d = memoryStore.currentDetail
    if (d) {
      formContent.value = d.content
      formConfidence.value = d.confidence
      formEntities.value = (d.entities || []).join(', ')
    }
  },
  { immediate: true }
)

const REVIVE_STRATEGY_OPTIONS: SelectOption[] = [
  { value: 'extend', label: '设新过期时间' },
  { value: 'clear', label: '清空 policy(变永久)' },
  { value: 'pin', label: '钉选保留(隐含清空 policy)' },
]

/** Memory type → Tag 语义变体(categorical,不是 status,不用 StatusPill) */
function memoryTypeVariant(t: string): 'accent' | 'info' | 'success' | 'warning' | 'neutral' {
  switch (t) {
    case 'preference': return 'accent'
    case 'fact': return 'info'
    case 'entity': return 'success'
    case 'event': return 'warning'
    case 'goal': return 'warning'
    default: return 'neutral'
  }
}

/** 是否可编辑:active 才能编辑;forgotten 必须先 revive 才能改内容(invariant) */
const canEdit = computed(() => detail.value?.lifecycle === 'active')

/** TTL 类记忆剩余时间字符串。 */
const ttlInfo = computed(() => {
  const d = detail.value
  if (!d || d.forget_policy?.kind !== 'ttl') return null
  const exp = new Date(d.forget_policy.expires_at).getTime()
  const ms = exp - Date.now()
  const days = Math.round(ms / 86_400_000)
  if (days < 0) return { label: `已过期 ${Math.abs(days)} 天`, danger: true }
  if (days < 7) return { label: `${days} 天后过期`, danger: true }
  return { label: `${days} 天后过期`, danger: false }
})

const contentStats = computed(() => {
  const content = detail.value?.content || ''
  const lines = content ? content.split(/\r?\n/).length : 0
  return {
    chars: content.length,
    lines,
  }
})

const lifecycleText = computed(() => {
  const d = detail.value
  if (!d) return '—'
  if (d.lifecycle === 'forgotten') return '已遗忘'
  if (d.is_pinned) return '活跃 · 已钉选'
  if (d.forget_policy?.kind === 'ttl') return '活跃 · TTL'
  if (d.forget_policy?.kind === 'goal') return '活跃 · 目标'
  return '活跃 · 永久'
})

const policySummary = computed(() => {
  const d = detail.value
  if (!d?.forget_policy) return '永久记忆'
  if (d.forget_policy.kind === 'ttl') {
    return ttlInfo.value?.label || 'TTL 自动遗忘'
  }
  return d.forget_policy.completed ? '目标已完成' : '目标进行中'
})

const forgottenReasonText = computed(() => {
  const reason = detail.value?.forgotten_reason
  if (!reason) return '—'
  const map: Record<string, string> = {
    ttl_expired: 'TTL 到期',
    goal_completed: '目标完成',
    goal_max_age: '目标超时',
    manual: '手动遗忘',
    superseded: '被新记忆取代',
  }
  return map[reason] || reason
})

const metadataEntries = computed(() => {
  const metadata = detail.value?.metadata || {}
  return Object.entries(metadata).filter(([, v]) => v !== undefined && v !== null && v !== '')
})

function metadataValue(v: unknown): string {
  if (typeof v === 'string') return v
  if (typeof v === 'number' || typeof v === 'boolean') return String(v)
  return JSON.stringify(v)
}

async function copyKey() {
  if (!detail.value) return
  const ok = await clipboard.copy(detail.value.key)
  if (ok) toast.success('Key 已复制')
}

function onEdit() {
  if (!detail.value) return
  formContent.value = detail.value.content
  formConfidence.value = detail.value.confidence
  formEntities.value = (detail.value.entities || []).join(', ')
  formError.value = null
  editing.value = true
}

function onCancelEdit() {
  editing.value = false
  formError.value = null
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
    toast.success('已保存')
  } catch (e: unknown) {
    formError.value = getApiErrorMessage(e, '保存失败')
  } finally {
    saving.value = false
  }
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
    toast.success('已永久删除')
    emit('closed')
  } catch (e: unknown) {
    formError.value = getApiErrorMessage(e, '删除失败')
  } finally {
    deleting.value = false
  }
}

// ----- rc.2 lifecycle actions -----

async function onPin() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    await memoryStore.pinMemory(detail.value.key)
    toast.success('已钉选')
  } catch (e: unknown) {
    actionError.value = getApiErrorMessage(e, '钉选失败')
  } finally {
    acting.value = false
  }
}

async function onUnpin() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    const updated = await memoryStore.unpinMemory(detail.value.key)
    // unpin 可能立即触发 forgotten —— store 里同步;这里只 toast
    if (updated.lifecycle === 'forgotten') {
      toast.info('取消钉选 —— 因过期 TTL 立即遗忘,可在"已遗忘"中恢复')
    } else {
      toast.success('已取消钉选')
    }
  } catch (e: unknown) {
    actionError.value = getApiErrorMessage(e, '操作失败')
  } finally {
    acting.value = false
  }
}

async function onForget() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    await memoryStore.forgetMemory(detail.value.key)
    toast.success('已转为遗忘 —— 可恢复')
  } catch (e: unknown) {
    actionError.value = getApiErrorMessage(e, '操作失败')
  } finally {
    acting.value = false
  }
}

async function onComplete() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    await memoryStore.completeGoalMemory(detail.value.key)
    toast.success('目标已完成 —— 已移出检索池')
  } catch (e: unknown) {
    actionError.value = getApiErrorMessage(e, '标记失败')
  } finally {
    acting.value = false
  }
}

function openReviveModal() {
  if (!detail.value) return
  reviveStrategy.value = 'extend'
  reviveDays.value = 7
  reviveModalOpen.value = true
}

async function onRevive() {
  if (!detail.value) return
  acting.value = true
  actionError.value = null
  try {
    const isTTL = detail.value.forget_policy?.kind === 'ttl'
    const payload: MemoryReviveRequest = {}
    // Goal / 无 policy 的情况:任何 strategy 都行,后端会自动处理。
    // TTL 必须传 new_expires_in_days / clear_policy / pin_after_revive 之一。
    if (isTTL) {
      if (reviveStrategy.value === 'extend') {
        payload.new_expires_in_days = reviveDays.value
      } else if (reviveStrategy.value === 'clear') {
        payload.clear_policy = true
      } else {
        payload.pin_after_revive = true
      }
    } else if (reviveStrategy.value === 'pin') {
      payload.pin_after_revive = true
    }
    await memoryStore.reviveMemory(detail.value.key, payload)
    reviveModalOpen.value = false
    toast.success('已恢复')
  } catch (e: unknown) {
    actionError.value = getApiErrorMessage(e, '恢复失败')
  } finally {
    acting.value = false
  }
}
</script>

<template>
  <div class="mem-detail">
    <!-- Loading / Error / Empty 兜底 -->
    <div
      v-if="memoryStore.detailLoading"
      class="mem-detail__status"
    >
      加载中…
    </div>
    <Alert
      v-else-if="memoryStore.detailError"
      variant="error"
      :title="'加载失败'"
    >
      {{ memoryStore.detailError }}
    </Alert>
    <div
      v-else-if="!detail"
      class="mem-detail__status"
    >
      暂无数据
    </div>

    <!-- Read view -->
    <template v-else-if="!editing">
      <div class="mem-detail__row">
        <Tag :variant="memoryTypeVariant(detail.type)">
          {{ typeLabel(detail.type) }}
        </Tag>
        <!-- rc.2 lifecycle 徽章 -->
        <Tag
          v-if="detail.lifecycle === 'forgotten'"
          variant="neutral"
        >
          已遗忘
        </Tag>
        <Tag
          v-if="detail.is_pinned"
          variant="accent"
        >
          📌 已钉选
        </Tag>
        <span class="mem-detail__meta">关键词:<em>{{ detail.keyword || '—' }}</em></span>
        <span class="mem-detail__conf numeric">{{ pct(detail.confidence) }}</span>
      </div>

      <section class="mem-detail__block mem-detail__overview">
        <div class="mem-detail__metric">
          <span class="mem-detail__lbl">状态</span>
          <span class="mem-detail__val">{{ lifecycleText }}</span>
        </div>
        <div class="mem-detail__metric">
          <span class="mem-detail__lbl">策略</span>
          <span class="mem-detail__val">{{ policySummary }}</span>
        </div>
        <div class="mem-detail__metric">
          <span class="mem-detail__lbl">内容长度</span>
          <span class="mem-detail__val numeric">{{ contentStats.chars }} 字 · {{ contentStats.lines }} 行</span>
        </div>
        <div class="mem-detail__metric">
          <span class="mem-detail__lbl">Key</span>
          <span class="mem-detail__key">
            <code>{{ detail.key }}</code>
            <Button
              variant="secondary"
              size="sm"
              @click="copyKey"
            >
              复制
            </Button>
          </span>
        </div>
      </section>

      <section class="mem-detail__block">
        <h4>内容</h4>
        <p class="mem-detail__content">
          {{ detail.content }}
        </p>
      </section>

      <!-- rc.2 forget_policy 块 -->
      <section class="mem-detail__block">
        <h4>遗忘策略</h4>
        <div
          v-if="detail.forget_policy?.kind === 'ttl' && ttlInfo"
          class="mem-detail__policy"
        >
          <Tag :variant="ttlInfo.danger ? 'warning' : 'info'">
            ⏱ {{ ttlInfo.label }}
          </Tag>
          <span class="mem-detail__policy-detail">
            {{ fmtDateTime(detail.forget_policy.expires_at) }} 后自动遗忘
          </span>
        </div>
        <div
          v-else-if="detail.forget_policy?.kind === 'goal'"
          class="mem-detail__policy"
        >
          <Tag :variant="detail.forget_policy.completed ? 'success' : 'warning'">
            🎯 {{ detail.forget_policy.completed ? '已完成' : '进行中' }}
          </Tag>
          <span class="mem-detail__policy-detail">
            {{ detail.forget_policy.goal_description }}
            <template v-if="!detail.forget_policy.completed">
              · 兜底 {{ detail.forget_policy.max_age_days }} 天
            </template>
          </span>
        </div>
        <div
          v-else
          class="mem-detail__policy"
        >
          <Tag variant="neutral">
            永久
          </Tag>
          <span class="mem-detail__policy-detail">
            未设置 TTL 或目标完成条件
          </span>
        </div>
      </section>

      <!-- rc.2 forgotten 详情块 -->
      <section
        v-if="detail.lifecycle === 'forgotten'"
        class="mem-detail__block mem-detail__block--forgotten"
      >
        <h4>遗忘记录</h4>
        <div>
          <span class="mem-detail__lbl">原因</span>
          <span class="mem-detail__val">{{ forgottenReasonText }}</span>
        </div>
        <div>
          <span class="mem-detail__lbl">时间</span>
          <span class="mem-detail__val">{{ fmtDateTime(detail.forgotten_at || '') }}</span>
        </div>
        <div v-if="detail.superseded_by">
          <span class="mem-detail__lbl">替代记忆</span>
          <span class="mem-detail__val mem-detail__val--mono">{{ detail.superseded_by }}</span>
        </div>
      </section>

      <section class="mem-detail__block mem-detail__block--grid">
        <div>
          <span class="mem-detail__lbl">来源</span>
          <span class="mem-detail__val">{{ sourceLabel(detail.source) }}</span>
        </div>
        <div>
          <span class="mem-detail__lbl">来源会话</span>
          <span class="mem-detail__val mem-detail__val--mono">{{ detail.source_session || '—' }}</span>
        </div>
        <div>
          <span class="mem-detail__lbl">创建时间</span>
          <span class="mem-detail__val">{{ fmtDateTime(detail.created_at) }}</span>
        </div>
        <div>
          <span class="mem-detail__lbl">更新时间</span>
          <span class="mem-detail__val">{{ fmtDateTime(detail.updated_at) }}</span>
        </div>
        <div>
          <span class="mem-detail__lbl">恢复时间</span>
          <span class="mem-detail__val">{{ fmtDateTime(detail.revived_at) }}</span>
        </div>
        <div>
          <span class="mem-detail__lbl">遗忘时间</span>
          <span class="mem-detail__val">{{ fmtDateTime(detail.forgotten_at) }}</span>
        </div>
      </section>

      <section class="mem-detail__block">
        <h4>相关实体</h4>
        <div
          v-if="detail.entities && detail.entities.length"
          class="mem-detail__chips"
        >
          <Tag
            v-for="e in detail.entities"
            :key="e"
            variant="neutral"
            size="sm"
          >
            {{ e }}
          </Tag>
        </div>
        <p
          v-else
          class="mem-detail__empty"
        >
          未记录相关实体
        </p>
      </section>

      <section class="mem-detail__block">
        <h4>元数据</h4>
        <div
          v-if="metadataEntries.length"
          class="mem-detail__metadata"
        >
          <div
            v-for="[k, v] in metadataEntries"
            :key="k"
            class="mem-detail__metadata-row"
          >
            <span class="mem-detail__metadata-key">{{ k }}</span>
            <span class="mem-detail__metadata-value">{{ metadataValue(v) }}</span>
          </div>
        </div>
        <p
          v-else
          class="mem-detail__empty"
        >
          未记录额外元数据
        </p>
        <details class="mem-detail__json-wrap">
          <summary>查看 JSON</summary>
          <pre class="mem-detail__json">{{ JSON.stringify(detail.metadata, null, 2) }}</pre>
        </details>
      </section>

      <Alert
        v-if="formError || actionError"
        variant="error"
      >
        {{ formError || actionError }}
      </Alert>

      <!-- rc.2 操作按钮分两组:active 一组,forgotten 一组 -->
      <footer class="mem-detail__actions">
        <template v-if="canEdit">
          <Button
            variant="primary"
            size="sm"
            :disabled="acting"
            @click="onEdit"
          >
            编辑
          </Button>
          <Button
            v-if="!detail.is_pinned"
            variant="secondary"
            size="sm"
            :loading="acting"
            @click="onPin"
          >
            📌 钉选
          </Button>
          <Button
            v-else
            variant="secondary"
            size="sm"
            :loading="acting"
            @click="onUnpin"
          >
            取消钉选
          </Button>
          <Button
            v-if="detail.type === 'goal' && detail.forget_policy?.kind === 'goal' && !detail.forget_policy.completed"
            variant="secondary"
            size="sm"
            :loading="acting"
            @click="onComplete"
          >
            ✓ 标记完成
          </Button>
          <Button
            variant="secondary"
            size="sm"
            :loading="acting"
            @click="onForget"
          >
            遗忘(可恢复)
          </Button>
        </template>
        <template v-else>
          <Button
            variant="primary"
            size="sm"
            :loading="acting"
            @click="openReviveModal"
          >
            🔄 恢复
          </Button>
        </template>

        <Button
          variant="danger-ghost"
          size="sm"
          :loading="deleting"
          :disabled="acting"
          @click="onDelete"
        >
          {{ confirmDelete ? '再次点击确认永久删除' : '永久删除' }}
        </Button>
      </footer>
    </template>

    <!-- Edit view -->
    <form
      v-else
      class="mem-detail__form"
      @submit.prevent="onSave"
    >
      <section class="mem-detail__block">
        <h4>内容</h4>
        <Textarea
          v-model="formContent"
          :rows="4"
        />
      </section>

      <section class="mem-detail__block mem-detail__block--grid">
        <label class="mem-detail__field">
          <span class="mem-detail__lbl">置信度 ({{ Math.round(formConfidence * 100) }}%)</span>
          <input
            v-model.number="formConfidence"
            class="mem-detail__range"
            type="range"
            min="0"
            max="1"
            step="0.05"
          >
        </label>
        <label class="mem-detail__field">
          <span class="mem-detail__lbl">相关实体 (逗号分隔)</span>
          <Input
            v-model="formEntities"
            type="text"
            placeholder="e.g. Python, VS Code"
          />
        </label>
      </section>

      <Alert
        v-if="formError"
        variant="error"
      >
        {{ formError }}
      </Alert>

      <footer class="mem-detail__actions">
        <Button
          type="submit"
          variant="primary"
          size="sm"
          :loading="saving"
        >
          保存
        </Button>
        <Button
          variant="secondary"
          size="sm"
          :disabled="saving"
          @click="onCancelEdit"
        >
          取消
        </Button>
      </footer>
    </form>

    <!-- rc.2 Revive 弹窗 -->
    <Modal
      :open="reviveModalOpen"
      title="恢复记忆"
      @close="reviveModalOpen = false"
    >
      <div class="mem-detail__revive-modal">
        <p class="mem-detail__revive-hint">
          <template v-if="detail?.forget_policy?.kind === 'ttl'">
            该记忆有过期 TTL,必须选择恢复策略以避免立刻再次遗忘:
          </template>
          <template v-else>
            选择恢复方式:
          </template>
        </p>
        <Select
          v-model="reviveStrategy"
          :options="REVIVE_STRATEGY_OPTIONS"
        />
        <label
          v-if="reviveStrategy === 'extend'"
          class="mem-detail__field"
        >
          <span class="mem-detail__lbl">新有效期(天)</span>
          <input
            v-model.number="reviveDays"
            type="number"
            min="1"
            class="mem-detail__days-input"
          >
        </label>
        <Alert
          v-if="actionError"
          variant="error"
        >
          {{ actionError }}
        </Alert>
      </div>
      <template #footer>
        <Button
          variant="secondary"
          size="sm"
          :disabled="acting"
          @click="reviveModalOpen = false"
        >
          取消
        </Button>
        <Button
          variant="primary"
          size="sm"
          :loading="acting"
          @click="onRevive"
        >
          恢复
        </Button>
      </template>
    </Modal>
  </div>
</template>

<style lang="scss" scoped>
.mem-detail {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.mem-detail__status {
  text-align: center;
  color: var(--color-text-tertiary);
  padding: var(--space-3xl) 0;
}

.mem-detail__row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  flex-wrap: wrap;
}
.mem-detail__meta {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  em { font-style: normal; color: var(--color-text-primary); }
}
.mem-detail__conf {
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  margin-left: auto;
}

.mem-detail__block {
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  padding: var(--space-md);

  h4 {
    margin: 0 0 var(--space-xs);
    font-family: var(--font-body);
    font-size: var(--text-xs);
    color: var(--color-text-tertiary);
    font-weight: var(--font-medium);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
}
.mem-detail__block--grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-md);
}
.mem-detail__block--forgotten {
  border-color: var(--color-warning, #f59e0b);
  background: var(--color-bg-app);
}

.mem-detail__overview {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-md);
}
.mem-detail__metric {
  min-width: 0;
}
.mem-detail__key {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
  min-width: 0;

  code {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-family: var(--font-mono);
    font-size: var(--text-xs);
    color: var(--color-text-secondary);
  }
}

.mem-detail__policy {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  flex-wrap: wrap;
}
.mem-detail__policy-detail {
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
}

.mem-detail__content {
  margin: 0;
  line-height: var(--lh-base);
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  white-space: pre-wrap;
  word-break: break-word;
}

.mem-detail__lbl {
  display: block;
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  margin-bottom: 2px;
}
.mem-detail__val {
  color: var(--color-text-primary);
  font-size: var(--text-sm);
}
.mem-detail__val--mono {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.mem-detail__chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.mem-detail__empty {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-sm);
}

.mem-detail__metadata {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
}
.mem-detail__metadata-row {
  display: grid;
  grid-template-columns: minmax(90px, 0.35fr) minmax(0, 1fr);
  gap: var(--space-sm);
  align-items: baseline;
}
.mem-detail__metadata-key {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  font-family: var(--font-mono);
}
.mem-detail__metadata-value {
  min-width: 0;
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  word-break: break-word;
}

.mem-detail__json-wrap summary {
  cursor: pointer;
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}
.mem-detail__json {
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: var(--lh-base);
  background: var(--color-bg-app);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-sm);
  padding: var(--space-sm);
  margin-top: var(--space-xs);
  overflow-x: auto;
  color: var(--color-text-secondary);
}

.mem-detail__field {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
}
.mem-detail__range {
  width: 100%;
}

.mem-detail__actions {
  display: flex;
  gap: var(--space-sm);
  justify-content: flex-end;
  flex-wrap: wrap;
  padding-top: var(--space-sm);
  border-top: 1px solid var(--color-hairline);
}

.mem-detail__revive-modal {
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  min-width: 320px;
}
.mem-detail__revive-hint {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}
.mem-detail__days-input {
  padding: var(--space-xs) var(--space-sm);
  background: var(--color-bg-app);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-sm);
  color: var(--color-text-primary);
  font-size: var(--text-sm);
  font-family: inherit;
  width: 100%;
}
</style>
