<script setup lang="ts">
/**
 * Checkbox — Sage single checkbox primitive.
 *
 * 自带 label + description slot(可选);a11y 关联由 id + for 完成。
 */
defineProps<{
  modelValue: boolean
  label?: string
  description?: string
  disabled?: boolean
  indeterminate?: boolean
  id?: string
  name?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()
</script>

<template>
  <label :class="['sage-check', { 'sage-check--disabled': disabled }]">
    <input
      :id="id"
      :name="name"
      type="checkbox"
      :checked="modelValue"
      :indeterminate="indeterminate"
      :disabled="disabled"
      class="sage-check__input"
      @change="(e) => emit('update:modelValue', (e.target as HTMLInputElement).checked)"
    >
    <span
      class="sage-check__box"
      aria-hidden="true"
    >
      <svg
        v-if="indeterminate"
        width="10"
        height="10"
        viewBox="0 0 10 10"
        fill="none"
      >
        <line
          x1="2"
          y1="5"
          x2="8"
          y2="5"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
        />
      </svg>
      <svg
        v-else-if="modelValue"
        width="10"
        height="10"
        viewBox="0 0 10 10"
        fill="none"
      >
        <path
          d="M2 5.2L4 7.2L8 3"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </span>
    <span
      v-if="label || description || $slots.default"
      class="sage-check__text"
    >
      <span
        v-if="label"
        class="sage-check__label"
      >{{ label }}</span>
      <span
        v-if="description"
        class="sage-check__desc"
      >{{ description }}</span>
      <slot />
    </span>
  </label>
</template>

<style lang="scss" scoped>
.sage-check {
  display: inline-flex;
  align-items: flex-start;
  gap: var(--space-sm);
  cursor: pointer;
  user-select: none;
  font-size: var(--text-sm);
  line-height: var(--lh-base);
  color: var(--color-text-primary);

  &--disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }
}

.sage-check__input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.sage-check__box {
  flex: 0 0 16px;
  width: 16px;
  height: 16px;
  border-radius: var(--radius-xs);
  border: 1px solid var(--color-border-default);
  background: var(--color-bg-elevated);
  color: var(--color-accent-fg);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast);
  margin-top: 2px;
}

.sage-check__input:checked + .sage-check__box,
.sage-check__input:indeterminate + .sage-check__box {
  background: var(--color-accent);
  border-color: var(--color-accent);
}

.sage-check__input:focus-visible + .sage-check__box {
  box-shadow: var(--ring-focus);
}

.sage-check__text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.sage-check__label {
  color: var(--color-text-primary);
}

.sage-check__desc {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}
</style>
