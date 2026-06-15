<script setup lang="ts">
/**
 * MemoryDetailContent — Drawer 内部业务内容(只读 / 编辑 / 2 步删除)。
 *
 * Phase 4 改造:
 *  - 抽出独立组件,父级 Drawer 壳只管开关/焦点/a11y
 *  - 4 个独立 sage-btn-primary 块 → Button 变体
 *  - 8 色硬编码 type-pill → Tag variant 映射(在 labels.ts 同源,变体集中在
 *    `memoryTypeVariant`)
 *  - TYPE_LABEL/SOURCE_LABEL/fmtDate 全部走 shared/utils/{labels,format}
 *  - `<form>` 包装编辑块,semantic + Enter 提交
 *  - Edit 块用 Input / Textarea / Switch 原语
 *  - 错误区改 Alert variant="error" role=alert
 */
import { computed, ref, watch } from 'vue'
import { useMemoryStore } from '@/features/memory/store'
import { fmtDateTime, pct } from '@/shared/utils/format'
import { typeLabel, sourceLabel } from '@/shared/utils/labels'
import { Button, Tag, Input, Textarea, Alert } from '@/shared/components'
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

// 跟原 MemoryDetailDrawer 行为一致:抽屉打开 + key 变化 → loadDetail + 初始化表单
watch(
  () => props.memoryKey,
  async (key) => {
    if (!key) return
    editing.value = false
    confirmDelete.value = false
    formError.value = null
    await memoryStore.loadDetail(key)
    const d = memoryStore.currentDetail
    if (d) {
      formContent.value = d.content
      formConfidence.value = d.confidence
      formEntities.value = (d.entities || []).join(', ')
    }
  },
  { immediate: true }
)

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

/** Memory type → Tag 语义变体(categorical,不是 status,不用 StatusPill) */
function memoryTypeVariant(t: string): 'accent' | 'info' | 'success' | 'warning' | 'neutral' {
  switch (t) {
    case 'preference': return 'accent'
    case 'fact': return 'info'
    case 'entity': return 'success'
    case 'event': return 'warning'
    default: return 'neutral'
  }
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
    toast.success('已删除')
    emit('closed')
  } catch (e: unknown) {
    formError.value = getApiErrorMessage(e, '删除失败')
  } finally {
    deleting.value = false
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
        <span class="mem-detail__meta">关键词:<em>{{ detail.keyword || '—' }}</em></span>
        <span class="mem-detail__conf numeric">{{ pct(detail.confidence) }}</span>
      </div>

      <section class="mem-detail__block">
        <h4>内容</h4>
        <p class="mem-detail__content">
          {{ detail.content }}
        </p>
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
      </section>

      <section
        v-if="detail.entities && detail.entities.length"
        class="mem-detail__block"
      >
        <h4>相关实体</h4>
        <div class="mem-detail__chips">
          <Tag
            v-for="e in detail.entities"
            :key="e"
            variant="neutral"
            size="sm"
          >
            {{ e }}
          </Tag>
        </div>
      </section>

      <section
        v-if="detail.metadata && Object.keys(detail.metadata).length"
        class="mem-detail__block"
      >
        <h4>元数据</h4>
        <details class="mem-detail__json-wrap">
          <summary>查看 JSON</summary>
          <pre class="mem-detail__json">{{ JSON.stringify(detail.metadata, null, 2) }}</pre>
        </details>
      </section>

      <Alert
        v-if="formError"
        variant="error"
      >
        {{ formError }}
      </Alert>

      <footer class="mem-detail__actions">
        <Button
          variant="primary"
          size="sm"
          @click="onEdit"
        >
          编辑
        </Button>
        <Button
          variant="danger-ghost"
          size="sm"
          :loading="deleting"
          @click="onDelete"
        >
          {{ confirmDelete ? '再次点击确认删除' : '删除' }}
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
  padding-top: var(--space-sm);
  border-top: 1px solid var(--color-hairline);
}
</style>
