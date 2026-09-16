<script setup lang="ts">
import { ref, nextTick } from 'vue'

export interface TabItem {
  value: string
  label: string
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

function select(value: string) {
  emit('update:modelValue', value)
}

function focusTab(index: number) {
  const el = tabRefs.value[index]
  if (el) el.focus()
}

async function onKeydown(e: KeyboardEvent, tab: TabItem, index: number) {
  const items = props.items
  const total = items.length

  switch (e.key) {
    case 'ArrowRight': {
      e.preventDefault()
      const next = (index + 1) % total
      select(items[next].value)
      await nextTick()
      focusTab(next)
      break
    }
    case 'ArrowLeft': {
      e.preventDefault()
      const prev = (index - 1 + total) % total
      select(items[prev].value)
      await nextTick()
      focusTab(prev)
      break
    }
    case 'Home': {
      e.preventDefault()
      select(items[0].value)
      await nextTick()
      focusTab(0)
      break
    }
    case 'End': {
      e.preventDefault()
      const last = total - 1
      select(items[last].value)
      await nextTick()
      focusTab(last)
      break
    }
    case 'Enter':
    case ' ': {
      e.preventDefault()
      select(tab.value)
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
      :tabindex="modelValue === item.value ? 0 : -1"
      :class="['sage-tabs__tab', { 'sage-tabs__tab--active': modelValue === item.value }]"
      @click="select(item.value)"
      @keydown="(e) => onKeydown(e, item, i)"
    >
      {{ item.label }}
    </button>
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
  padding: 6px var(--space-md);
  cursor: pointer;
  transition:
    color var(--transition-fast),
    border-color var(--transition-fast);
  position: relative;
  margin-bottom: -1px;

  &:hover {
    color: var(--color-text-primary);
  }

  &--active {
    color: var(--color-text-heading);
    border-bottom-color: var(--color-accent);
  }

}

</style>
