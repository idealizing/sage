<script setup lang="ts">
/**
 * IconButton — Sage icon-only action primitive.
 *
 * 强制要求 `label` prop(给 a11y aria-label),避免 icon-only 按钮无标签。
 * 复用 Button 的视觉变体;只控制圆度统一为 full pill,便于纯图标聚焦。
 *
 * 用法:
 *   <IconButton label="新建会话" variant="primary" @click="…">
 *     <PlusIcon />
 *   </IconButton>
 *   <IconButton label="删除" variant="danger-ghost" size="sm" @click="…">
 *     <TrashIcon />
 *   </IconButton>
 */
import { computed } from 'vue'
import type { ButtonVariant, ButtonSize } from './Button.vue'

const props = withDefaults(
  defineProps<{
    label: string
    variant?: Exclude<ButtonVariant, 'link'>
    size?: ButtonSize
    type?: 'button' | 'submit' | 'reset'
    loading?: boolean
    disabled?: boolean
  }>(),
  {
    variant: 'ghost',
    size: 'md',
    type: 'button',
    loading: false,
    disabled: false,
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
      'sage-icon-btn',
      `sage-icon-btn--${variant}`,
      `sage-icon-btn--${size}`,
      { 'sage-icon-btn--loading': loading },
    ]"
    :disabled="isDisabled"
    :aria-label="label"
    :title="label"
    :aria-busy="loading || undefined"
    @click="(e) => $emit('click', e)"
  >
    <span
      v-if="loading"
      class="sage-icon-btn__spinner"
      aria-hidden="true"
    />
    <span
      v-else
      class="sage-icon-btn__icon"
    ><slot /></span>
  </button>
</template>

<style lang="scss" scoped>
.sage-icon-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-xs);
  font-family: var(--font-body);
  cursor: pointer;
  border: 1px solid transparent;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast),
    color var(--transition-fast),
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

/* === Sizes (square hit area) === */
.sage-icon-btn--xs {
  width: 22px;
  height: 22px;
  font-size: 12px;
}
.sage-icon-btn--sm {
  width: 28px;
  height: 28px;
  font-size: 14px;
}
.sage-icon-btn--md {
  width: 36px;
  height: 36px;
  font-size: 16px;
}
.sage-icon-btn--lg {
  width: 44px;
  height: 44px;
  font-size: 20px;
}

.sage-icon-btn__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  line-height: 0;
}
.sage-icon-btn__icon > svg {
  width: 1em;
  height: 1em;
  flex: 0 0 auto;
}

/* === Variants — same as Button, but kept inline because @apply is not used
 * (Vue scoped styles disallow that with custom properties on hover transitions
 * we use) === */
.sage-icon-btn--primary {
  background: var(--color-accent);
  color: var(--color-accent-fg);
  border-color: var(--color-accent);

  &:not(:disabled):hover {
    background: var(--color-accent-hover);
  }
}

.sage-icon-btn--secondary {
  background: var(--color-bg-elevated);
  color: var(--color-text-secondary);
  border-color: var(--color-border-default);

  &:not(:disabled):hover {
    background: var(--color-bg-hover);
    color: var(--color-text-primary);
  }
}

.sage-icon-btn--ghost {
  background: transparent;
  color: var(--color-text-secondary);
  border-color: transparent;

  &:not(:disabled):hover {
    background: var(--color-bg-hover);
    color: var(--color-text-primary);
  }
}

.sage-icon-btn--danger {
  background: var(--color-status-error-fg);
  color: var(--color-text-on-accent);
  border-color: var(--color-status-error-fg);

  &:not(:disabled):hover {
    filter: brightness(0.92);
  }
}

.sage-icon-btn--danger-ghost {
  background: transparent;
  color: var(--color-status-error-fg);
  border-color: var(--color-status-error-border);

  &:not(:disabled):hover {
    background: var(--color-status-error-bg);
  }
}

/* Spinner */
.sage-icon-btn__spinner {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: 1.5px solid currentColor;
  border-top-color: transparent;
  animation: sage-icon-btn-spin 0.7s linear infinite;
}

@keyframes sage-icon-btn-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .sage-icon-btn__spinner {
    animation-duration: 2s;
  }
}
</style>
