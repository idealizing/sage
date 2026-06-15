<script setup lang="ts">
/**
 * Tabs — Sage tab primitive.
 *
 * a11y:role=tablist,方向键 ← → Home End 切换,Enter/Space 激活。
 * 用 v-model 管理当前值;tab 列表通过 props.items 传入。
 *
 * 用法:
 *   <Tabs v-model="current" :items="[{value:'docs',label:'文档'}]" />
 */
import { ref, nextTick } from 'vue'

export interface TabItem {
  value: string
  label: string
  disabled?: boolean
}

const props = defineProps<{
  modelValue: string
  items: TabItem[]
  ariaLabel?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

const tabRefs = ref<HTMLElement[]>([])

function select(value: string, disabled?: boolean) {
  if (disabled) return
  emit('update:modelValue', value)
}

function focusTab(index: number) {
  const el = tabRefs.value[index]
  if (el) el.focus()
}

async function onKeydown(e: KeyboardEvent, _tab: TabItem, index: number) {
  const items = props.items
  const total = items.length

  switch (e.key) {
    case 'ArrowRight': {
      e.preventDefault()
      const next = (index + 1) % total
      select(items[next].value, items[next].disabled)
      await nextTick()
      focusTab(next)
      break
    }
    case 'ArrowLeft': {
      e.preventDefault()
      const prev = (index - 1 + total) % total
      select(items[prev].value, items[prev].disabled)
      await nextTick()
      focusTab(prev)
      break
    }
    case 'Home': {
      e.preventDefault()
      select(items[0].value, items[0].disabled)
      await nextTick()
      focusTab(0)
      break
    }
    case 'End': {
      e.preventDefault()
      const last = total - 1
      select(items[last].value, items[last].disabled)
      await nextTick()
      focusTab(last)
      break
    }
    case 'Enter':
    case ' ': {
      e.preventDefault()
      select(_tab.value, _tab.disabled)
      break
    }
  }
}
</script>

<template>
  <div
    role="tablist"
    :aria-label="ariaLabel"
    class="sage-tabs"
  >
    <button
      v-for="(item, i) in items"
      :id="`sage-tab-${item.value}`"
      :key="item.value"
      :ref="(el) => { if (el) tabRefs[i] = el as HTMLElement }"
      type="button"
      role="tab"
      :aria-selected="modelValue === item.value"
      :aria-controls="`sage-tabpanel-${item.value}`"
      :tabindex="modelValue === item.value ? 0 : -1"
      :disabled="item.disabled"
      :class="['sage-tabs__tab', { 'sage-tabs__tab--active': modelValue === item.value, 'sage-tabs__tab--disabled': item.disabled }]"
      @click="select(item.value, item.disabled)"
      @keydown="(e) => onKeydown(e, item, i)"
    >
      {{ item.label }}
    </button>
  </div>
  <div
    v-for="item in items"
    v-show="modelValue === item.value"
    :id="`sage-tabpanel-${item.value}`"
    :key="`panel-${item.value}`"
    role="tabpanel"
    :aria-labelledby="`sage-tab-${item.value}`"
    class="sage-tabs__panel"
  >
    <slot :name="item.value" />
  </div>
</template>

<style lang="scss" scoped>
.sage-tabs {
  display: flex;
  gap: 0;
  border-bottom: 1px solid var(--color-hairline);
  transform: scaleY(1);
  /* the rgba-hairline color already reads as 0.5px-ish; no scaleY needed */
}

.sage-tabs__tab {
  appearance: none;
  background: transparent;
  border: none;
  border-bottom: 1px solid transparent;
  color: var(--color-text-tertiary);
  font-family: var(--font-body);
  font-size: var(--text-sm);
  font-weight: var(--font-medium);
  letter-spacing: var(--tracking-normal);
  padding: var(--space-sm) var(--space-lg);
  cursor: pointer;
  transition:
    color var(--transition-fast),
    border-color var(--transition-fast);
  position: relative;
  margin-bottom: -1px;

  &:hover:not(:disabled) {
    color: var(--color-text-primary);
  }

  &--active {
    color: var(--color-text-heading);
    border-bottom-color: var(--color-accent);
  }

  &--disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }
}

.sage-tabs__panel {
  padding-top: var(--space-lg);
}
</style>
