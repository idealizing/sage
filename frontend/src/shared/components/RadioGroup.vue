<script setup lang="ts">
/**
 * Radio + RadioGroup — Sage radio primitive.
 *
 * RadioGroup 是一组 Radio 的容器,负责 v-model 和 a11y name 共享。
 * Radio 单独使用时也可独立工作(但要传入 name)。
 *
 * 用法:
 *   <RadioGroup v-model="format" :options="[{value:'pdf',label:'PDF'},…]" />
 *   或
 *   <RadioGroup v-model="format" name="format">
 *     <Radio v-for="o in opts" :key="o.value" :value="o.value" :label="o.label" />
 *   </RadioGroup>
 */
import { computed } from 'vue'

export interface RadioOption {
  value: string | number
  label: string
  description?: string
  disabled?: boolean
}

const props = defineProps<{
  modelValue?: string | number | null
  options?: RadioOption[]
  name?: string
  orientation?: 'stack' | 'inline'
  disabled?: boolean
  id?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string | number]
}>()

const groupName = computed(() => props.name ?? `sage-radio-${Math.random().toString(36).slice(2, 8)}`)
</script>

<template>
  <div
    :id="id"
    :class="['sage-radio-group', `sage-radio-group--${orientation ?? 'stack'}`, { 'sage-radio-group--disabled': disabled }]"
    role="radiogroup"
  >
    <template v-if="options">
      <label
        v-for="opt in options"
        :key="opt.value"
        :class="['sage-radio', { 'sage-radio--disabled': opt.disabled || disabled }]"
      >
        <input
          type="radio"
          :name="groupName"
          :value="opt.value"
          :checked="modelValue === opt.value"
          :disabled="opt.disabled || disabled"
          class="sage-radio__input"
          @change="emit('update:modelValue', opt.value)"
        >
        <span
          class="sage-radio__dot"
          aria-hidden="true"
        />
        <span class="sage-radio__text">
          <span class="sage-radio__label">{{ opt.label }}</span>
          <span
            v-if="opt.description"
            class="sage-radio__desc"
          >{{ opt.description }}</span>
        </span>
      </label>
    </template>
    <slot v-else />
  </div>
</template>

<style lang="scss" scoped>
.sage-radio-group {
  display: flex;
  gap: var(--space-sm);

  &--stack {
    flex-direction: column;
    gap: var(--space-sm);
  }

  &--inline {
    flex-direction: row;
    flex-wrap: wrap;
    gap: var(--space-lg);
  }

  &--disabled {
    opacity: var(--opacity-disabled);
  }
}

.sage-radio {
  display: inline-flex;
  align-items: flex-start;
  gap: var(--space-sm);
  cursor: pointer;
  user-select: none;
  font-size: var(--text-sm);
  line-height: var(--lh-base);
  color: var(--color-text-primary);
  padding: var(--space-xs) 0;

  &--disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }
}

.sage-radio__input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.sage-radio__dot {
  flex: 0 0 16px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  border: 1px solid var(--color-border-default);
  background: var(--color-bg-elevated);
  position: relative;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast);
  margin-top: 2px;
}

.sage-radio__input:checked + .sage-radio__dot {
  border-color: var(--color-accent);
}

.sage-radio__input:checked + .sage-radio__dot::after {
  content: '';
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-accent);
}

.sage-radio__input:focus-visible + .sage-radio__dot {
  box-shadow: var(--ring-focus);
}

.sage-radio__text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sage-radio__label {
  color: var(--color-text-primary);
}

.sage-radio__desc {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}
</style>
