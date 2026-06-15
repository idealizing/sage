<script setup lang="ts">
/**
 * Button — Sage primary action primitive.
 *
 * 用 token 调色;不写 hex。状态变化语言: hover 改 background, 不改 border / color;
 * active 加 inset shadow; disabled 整体 opacity 0.42; focus 走全局 :focus-visible 双线书脊。
 *
 * 用法:
 *   <Button variant="primary" @click="…">保存</Button>
 *   <Button variant="ghost" size="sm" iconLeft=PlusIcon>新建</Button>
 *   <Button variant="danger" :loading="submitting">删除</Button>
 */
import { computed } from 'vue'

export type ButtonVariant =
  | 'primary'
  | 'secondary'
  | 'ghost'
  | 'danger'
  | 'danger-ghost'
  | 'link'

export type ButtonSize = 'xs' | 'sm' | 'md' | 'lg'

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
      class="sage-btn__icon sage-btn__icon--left"
    >
      <slot name="iconLeft" />
    </span>
    <span class="sage-btn__label"><slot /></span>
    <span
      v-if="$slots.iconRight && !loading"
      class="sage-btn__icon sage-btn__icon--right"
    >
      <slot name="iconRight" />
    </span>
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
.sage-btn--xs {
  height: 24px;
  padding: 0 var(--space-sm);
  font-size: var(--text-xs);
}
.sage-btn--sm {
  height: 30px;
  padding: 0 var(--space-md);
  font-size: var(--text-sm);
}
.sage-btn--md {
  height: 36px;
  padding: 0 var(--space-lg);
  font-size: var(--text-sm);
}
.sage-btn--lg {
  height: 44px;
  padding: 0 var(--space-xl);
  font-size: var(--text-md);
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

.sage-btn--ghost {
  background: transparent;
  color: var(--color-text-secondary);
  border-color: transparent;

  &:not(:disabled):hover {
    background: var(--color-bg-hover);
    color: var(--color-text-primary);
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

.sage-btn--link {
  background: transparent;
  color: var(--color-accent);
  border: none;
  height: auto;
  padding: 0;
  text-decoration: underline;
  text-underline-offset: 2px;
  text-decoration-color: transparent;
  transition: text-decoration-color var(--transition-fast);

  &:not(:disabled):hover {
    text-decoration-color: var(--color-accent);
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

.sage-btn--xs .sage-btn__icon > svg {
  width: 12px;
  height: 12px;
}
.sage-btn--lg .sage-btn__icon > svg {
  width: 18px;
  height: 18px;
}

/* Icon-only mode: visual-only hint; actual a11y label is the responsibility of
 * IconButton (which forces a required `label` prop). Button keeps label slot
 * for screen readers, but if no label slot is provided and the button reads
 * empty, callers should switch to IconButton. */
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
