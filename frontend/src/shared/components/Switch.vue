<script setup lang="ts">
/**
 * Switch — Sage boolean toggle primitive.
 *
 * 用法:
 *   <Switch v-model="enabled" label="启用通知" description="…" />
 */
defineProps<{
  modelValue: boolean
  label?: string
  description?: string
  disabled?: boolean
  id?: string
  name?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()
</script>

<template>
  <label :class="['sage-switch', { 'sage-switch--disabled': disabled }]">
    <span
      v-if="label || description"
      class="sage-switch__text"
    >
      <span
        v-if="label"
        class="sage-switch__label"
      >{{ label }}</span>
      <span
        v-if="description"
        class="sage-switch__desc"
      >{{ description }}</span>
    </span>
    <span
      class="sage-switch__track"
      :aria-checked="modelValue"
      role="presentation"
    >
      <span class="sage-switch__thumb" />
    </span>
    <input
      :id="id"
      :name="name"
      type="checkbox"
      role="switch"
      :checked="modelValue"
      :disabled="disabled"
      class="sage-switch__input"
      @change="(e) => emit('update:modelValue', (e.target as HTMLInputElement).checked)"
    >
  </label>
</template>

<style lang="scss" scoped>
.sage-switch {
  display: inline-flex;
  align-items: center;
  gap: var(--space-md);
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

.sage-switch__input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
  width: 1px;
  height: 1px;
}

.sage-switch__track {
  flex: 0 0 32px;
  width: 32px;
  height: 18px;
  border-radius: var(--radius-full);
  background: var(--color-bg-active);
  position: relative;
  transition: background var(--transition-fast);
}

.sage-switch__thumb {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-hairline);
  transition: transform var(--transition-base);
}

.sage-switch__input:checked + .sage-switch__track,
.sage-switch__input:checked ~ .sage-switch__track {
  background: var(--color-accent);
}

.sage-switch__input:checked + .sage-switch__track .sage-switch__thumb,
.sage-switch__input:checked ~ .sage-switch__track .sage-switch__thumb {
  transform: translateX(14px);
}

.sage-switch__input:focus-visible ~ .sage-switch__track,
.sage-switch__input:focus-visible + .sage-switch__track {
  box-shadow: var(--ring-focus);
}

.sage-switch__text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sage-switch__label {
  color: var(--color-text-primary);
}

.sage-switch__desc {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
}
</style>
