<script setup lang="ts">
/**
 * Input — Sage text input primitive.
 *
 * 行为:原生 <input> 受控;v-model 双向绑定;可带 invalid 状态;
 * 配套 `<label :for="id">` 由 caller 在外部提供(可访问性要求)。
 *
 * 用法:
 *   <label :for="id">用户名</label>
 *   <Input v-model="name" :id="id" autocomplete="username" />
 */
defineProps<{
  modelValue?: string | number | null
  type?: string
  placeholder?: string
  autocomplete?: string
  invalid?: boolean
  id?: string
  inputmode?: 'text' | 'numeric' | 'decimal' | 'email' | 'tel' | 'url' | 'search'
}>()

defineEmits<{
  'update:modelValue': [value: string | number]
}>()
</script>

<template>
  <input
    :id="id"
    :type="type ?? 'text'"
    :value="modelValue ?? ''"
    :placeholder="placeholder"
    :autocomplete="autocomplete"
    :inputmode="inputmode"
    :class="['sage-input', { 'sage-input--invalid': invalid }]"
    @input="(e) => $emit('update:modelValue', (e.target as HTMLInputElement).value)"
  >
</template>

<style lang="scss" scoped>
.sage-input {
  display: block;
  width: 100%;
  height: 42px;
  font-family: var(--font-body);
  font-size: var(--text-sm);
  line-height: var(--lh-base);
  letter-spacing: var(--tracking-normal);
  color: var(--color-text-primary);
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-sm);
  padding: 0 var(--space-md);
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast);
  font-feature-settings: 'kern' 1, 'liga' 1;

  &::placeholder {
    color: var(--color-text-muted);
  }

  &:hover:not(:disabled):not(:read-only) {
    border-color: var(--color-border-strong);
  }

  &:focus {
    border-color: var(--color-border-focus);
  }

  &:disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }

  &--invalid,
  &--invalid:hover,
  &--invalid:focus {
    border-color: var(--color-status-error-border);
  }
}

</style>
