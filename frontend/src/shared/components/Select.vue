<script setup lang="ts">
/**
 * Select — Sage native <select> primitive, styled with tokens.
 *
 * 行为:原生 <select> 受控;options 为数组;v-model 双向绑定。
 * 不实现自定义 popover —— 原生 select 在所有平台 (含移动端) 都可访问性最高。
 *
 * 用法:
 *   <Select v-model="type" :options="[{value:'pdf',label:'PDF'}]" placeholder="选择类型" />
 */
export interface SelectOption {
  value: string | number
  label: string
  disabled?: boolean
}

defineProps<{
  modelValue?: string | number | null
  options: SelectOption[]
  size?: 'sm' | 'md'
  placeholder?: string
  disabled?: boolean
  invalid?: boolean
  id?: string
  name?: string
}>()

defineEmits<{
  'update:modelValue': [value: string | number]
  change: [event: Event]
}>()
</script>

<template>
  <div :class="['sage-select', `sage-select--${size ?? 'md'}`, { 'sage-select--invalid': invalid, 'sage-select--disabled': disabled }]">
    <select
      :id="id"
      :name="name"
      :value="modelValue ?? ''"
      :disabled="disabled"
      class="sage-select__native"
      @change="(e) => $emit('change', e)"
      @input="(e) => $emit('update:modelValue', (e.target as HTMLSelectElement).value)"
    >
      <option
        v-if="placeholder"
        value=""
        disabled
      >
        {{ placeholder }}
      </option>
      <option
        v-for="opt in options"
        :key="opt.value"
        :value="opt.value"
        :disabled="opt.disabled"
      >
        {{ opt.label }}
      </option>
    </select>
    <svg
      class="sage-select__chevron"
      width="12"
      height="12"
      viewBox="0 0 12 12"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M3 4.5L6 7.5L9 4.5"
        stroke="currentColor"
        stroke-width="1.2"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </svg>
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

  &:disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }
}

.sage-select--invalid .sage-select__native,
.sage-select--invalid .sage-select__native:hover,
.sage-select--invalid .sage-select__native:focus {
  border-color: var(--color-status-error-border);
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
