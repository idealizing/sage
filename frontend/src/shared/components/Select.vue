<script setup lang="ts">
import { ChevronDown } from 'lucide-vue-next'

export interface SelectOption {
  value: string | number
  label: string
}

defineProps<{
  modelValue?: string | number | null
  options: SelectOption[]
  size?: 'sm' | 'md'
}>()

defineEmits<{
  'update:modelValue': [value: string | number]
}>()
</script>

<template>
  <div :class="['sage-select', `sage-select--${size ?? 'md'}`]">
    <select
      :value="modelValue ?? ''"
      class="sage-select__native"
      @input="(e) => $emit('update:modelValue', (e.target as HTMLSelectElement).value)"
    >
      <option
        v-for="opt in options"
        :key="opt.value"
        :value="opt.value"
      >
        {{ opt.label }}
      </option>
    </select>
    <ChevronDown
      class="sage-select__chevron"
      :size="12"
      aria-hidden="true"
    />
  </div>
</template>

<style lang="scss" scoped>
.sage-select {
  position: relative;
  display: inline-block;
  width: 100%;
}

.sage-select__native {
  appearance: none;
  -webkit-appearance: none;
  display: block;
  width: 100%;
  font-family: var(--font-body);
  font-size: var(--text-sm);
  line-height: var(--lh-base);
  color: var(--color-text-primary);
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-sm);
  padding: 0 var(--space-xl) 0 var(--space-md);
  cursor: pointer;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast);

  &:hover:not(:disabled) {
    border-color: var(--color-border-strong);
  }

  &:focus {
    border-color: var(--color-border-focus);
  }

}

.sage-select__chevron {
  position: absolute;
  right: var(--space-md);
  top: 50%;
  transform: translateY(-50%);
  color: var(--color-text-tertiary);
  pointer-events: none;
}

.sage-select--sm .sage-select__native {
  height: 30px;
  font-size: var(--text-xs);
}

.sage-select--md .sage-select__native {
  height: 36px;
}
</style>
