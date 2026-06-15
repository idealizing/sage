<script setup lang="ts">
/**
 * KbPicker — Sage 知识库多选面板。
 *
 * 原本在 Phase 6 之前,AgentCreateView(step 2)和 AgentDetailView(权限 tab)
 * 各自重复实现 60 行 `.kb-picker / .kb-picker__item / .kb-picker__empty`。
 * 这里集中为一个原语。
 *
 * 行为:
 *  - 多选(checkbox)
 *  - 模型 v-model 是 `string[]`(已选 KB id)
 *  - 列表为空时显示占位提示(可在 #empty 槽覆盖)
 *  - 接收一个 `kbs` 数组(典型来源:knowledge store 的 KB 列表),
 *    可选 :filter 自动剔除归档 KB
 *
 * 用法:
 *   <KbPicker v-model="selectedKbIds" :kbs="kbs" />
 *   <KbPicker v-model="ids" :kbs="kbs" empty-message="没有可选知识库" />
 */
import { computed } from 'vue'

export interface KbItem {
  id: string
  name: string
  description?: string | null
  status?: string
}

const props = withDefaults(
  defineProps<{
    modelValue: string[]
    kbs: KbItem[]
    /** 自动剔除 status='archived' 的 KB(默认开) */
    filterArchived?: boolean
    /** 空态文案 */
    emptyMessage?: string
    /** 整个面板的 aria-label(给读屏器一个简洁说明) */
    ariaLabel?: string
  }>(),
  {
    filterArchived: true,
    emptyMessage: '当前工作空间没有可选的知识库。',
    ariaLabel: '选择知识库',
  },
)

const emit = defineEmits<{
  'update:modelValue': [ids: string[]]
}>()

const list = computed(() =>
  props.filterArchived ? props.kbs.filter((k) => k.status !== 'archived') : props.kbs,
)

function isChecked(id: string) {
  return props.modelValue.includes(id)
}

function toggle(id: string) {
  const next = isChecked(id)
    ? props.modelValue.filter((x) => x !== id)
    : [...props.modelValue, id]
  emit('update:modelValue', next)
}
</script>

<template>
  <div
    class="sage-kb-picker"
    role="group"
    :aria-label="ariaLabel"
  >
    <div
      v-if="list.length === 0"
      class="sage-kb-picker__empty"
    >
      <slot name="empty">
        {{ emptyMessage }}
      </slot>
    </div>
    <label
      v-for="kb in list"
      :key="kb.id"
      class="sage-kb-picker__item"
    >
      <input
        type="checkbox"
        class="sage-kb-picker__input"
        :checked="isChecked(kb.id)"
        :aria-label="kb.name"
        @change="toggle(kb.id)"
      >
      <span class="sage-kb-picker__name">{{ kb.name }}</span>
      <span
        v-if="kb.description"
        class="sage-kb-picker__desc"
      >{{ kb.description }}</span>
    </label>
  </div>
</template>

<style lang="scss" scoped>
.sage-kb-picker {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  padding: var(--space-md);
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  max-height: 240px;
  overflow-y: auto;
}

.sage-kb-picker__item {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-xs) var(--space-xs);
  border-radius: var(--radius-xs);
  cursor: pointer;
  user-select: none;
  font-size: var(--text-sm);
  color: var(--color-text-primary);
  transition: background var(--transition-fast);

  &:hover {
    background: var(--color-bg-hover);
  }
}

.sage-kb-picker__input {
  flex: 0 0 auto;
  width: 14px;
  height: 14px;
  margin: 0;
  accent-color: var(--color-accent);
}

.sage-kb-picker__name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sage-kb-picker__desc {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 50%;
}

.sage-kb-picker__empty {
  color: var(--color-text-tertiary);
  text-align: center;
  padding: var(--space-md);
  font-size: var(--text-sm);
}
</style>
