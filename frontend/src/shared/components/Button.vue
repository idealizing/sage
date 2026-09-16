<script setup lang="ts">
import { computed } from 'vue'

type ButtonVariant =
  | 'primary'
  | 'secondary'
  | 'danger'
  | 'danger-ghost'

type ButtonSize = 'sm' | 'md'

const props = withDefaults(
  defineProps<{
    variant?: ButtonVariant
    size?: ButtonSize
    type?: 'button' | 'submit' | 'reset'
    loading?: boolean
    disabled?: boolean
    block?: boolean
  }>(),
  {
    variant: 'primary',
    size: 'md',
    type: 'button',
    loading: false,
    disabled: false,
    block: false,
  }
)

defineEmits<{
  click: [event: MouseEvent]
}>()

const isDisabled = computed(() => props.disabled || props.loading)
</script>

<template>
  <button
    :type="type"
    :class="[
      'sage-btn',
      `sage-btn--${variant}`,
      `sage-btn--${size}`,
      { 'sage-btn--block': block, 'sage-btn--loading': loading },
    ]"
    :disabled="isDisabled"
    :aria-busy="loading || undefined"
    @click="(e) => $emit('click', e)"
  >
    <span
      v-if="loading"
      class="sage-btn__spinner"
      aria-hidden="true"
    />
    <span
      v-else-if="$slots.iconLeft"
      class="sage-btn__icon"
    >
      <slot name="iconLeft" />
    </span>
    <span class="sage-btn__label"><slot /></span>
  </button>
</template>

<style lang="scss" scoped>
.sage-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-sm);
  border-radius: var(--radius-xs);
  font-family: var(--font-body);
  font-weight: var(--font-medium);
  letter-spacing: var(--tracking-normal);
  white-space: nowrap;
  user-select: none;
  cursor: pointer;
  border: 1px solid transparent;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast),
    box-shadow var(--transition-fast);
  position: relative;

  &:disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }

  &:not(:disabled):active {
    box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.18);
  }
}

.sage-btn--block {
  display: flex;
  width: 100%;
}

/* === Sizes === */
.sage-btn--sm {
  height: 34px;
  padding: 0 var(--space-md);
  font-size: var(--text-sm);
}
.sage-btn--md {
  height: 42px;
  padding: 0 var(--space-lg);
  font-size: var(--text-sm);
}

/* === Variants === */
.sage-btn--primary {
  background: var(--color-accent);
  color: var(--color-accent-fg);
  border-color: var(--color-accent);

  &:not(:disabled):hover {
    background: var(--color-accent-hover);
    border-color: var(--color-accent-hover);
  }

  &:not(:disabled):active {
    background: var(--color-accent-pressed);
    border-color: var(--color-accent-pressed);
  }
}

.sage-btn--secondary {
  background: var(--color-bg-elevated);
  color: var(--color-text-primary);
  border-color: var(--color-border-default);

  &:not(:disabled):hover {
    background: var(--color-bg-hover);
  }

  &:not(:disabled):active {
    background: var(--color-bg-active);
  }
}

.sage-btn--danger {
  background: var(--color-status-error-fg);
  color: var(--color-text-on-accent);
  border-color: var(--color-status-error-fg);

  &:not(:disabled):hover {
    filter: brightness(0.92);
  }

  &:not(:disabled):active {
    filter: brightness(0.85);
  }
}

.sage-btn--danger-ghost {
  background: transparent;
  color: var(--color-status-error-fg);
  border-color: var(--color-status-error-border);

  &:not(:disabled):hover {
    background: var(--color-status-error-bg);
  }
}

/* === Spinner (loading state) === */
.sage-btn__spinner {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 1.5px solid currentColor;
  border-top-color: transparent;
  animation: sage-btn-spin 0.7s linear infinite;
}

@keyframes sage-btn-spin {
  to {
    transform: rotate(360deg);
  }
}

.sage-btn__icon {
  display: inline-flex;
  align-items: center;
  flex: 0 0 auto;
}

.sage-btn__icon > svg {
  width: 1em;
  height: 1em;
}

.sage-btn--loading .sage-btn__label,
.sage-btn--loading .sage-btn__icon {
  opacity: 0.5;
}

@media (prefers-reduced-motion: reduce) {
  .sage-btn__spinner {
    animation-duration: 2s;
  }
}
</style>
