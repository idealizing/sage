<script setup lang="ts">
/**
 * Alert / NoticeBanner — Sage 内联通知横幅。
 *
 * 4 variant: info | success | warning | error
 * 替代 4 处近相同的"border-left 横幅"重复实现。
 * role 与 aria-live 走语义:
 *   - info / success: role=status aria-live=polite
 *   - warning / error: role=alert aria-live=assertive
 *
 * 用法:
 *   <Alert variant="warning" title="未关联工作区">…</Alert>
 *   <Alert variant="error" closable @close="…">…</Alert>
 */
defineProps<{
  variant?: 'info' | 'success' | 'warning' | 'error'
  title?: string
  closable?: boolean
}>()

defineEmits<{
  close: []
}>()
</script>

<template>
  <div
    :class="['sage-alert', `sage-alert--${variant ?? 'info'}`]"
    :role="(variant === 'warning' || variant === 'error') ? 'alert' : 'status'"
    :aria-live="(variant === 'warning' || variant === 'error') ? 'assertive' : 'polite'"
  >
    <span
      class="sage-alert__icon"
      aria-hidden="true"
    >
      <svg
        v-if="variant === 'success'"
        width="14"
        height="14"
        viewBox="0 0 14 14"
        fill="none"
      >
        <path
          d="M3 7.2L5.5 9.5L11 4"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
      <svg
        v-else-if="variant === 'warning'"
        width="14"
        height="14"
        viewBox="0 0 14 14"
        fill="none"
      >
        <path
          d="M7 3v4M7 9.5v.5"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
        />
        <circle
          cx="7"
          cy="7"
          r="5.5"
          stroke="currentColor"
          stroke-width="1.2"
        />
      </svg>
      <svg
        v-else-if="variant === 'error'"
        width="14"
        height="14"
        viewBox="0 0 14 14"
        fill="none"
      >
        <circle
          cx="7"
          cy="7"
          r="5.5"
          stroke="currentColor"
          stroke-width="1.2"
        />
        <path
          d="M5 5L9 9M9 5L5 9"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
        />
      </svg>
      <svg
        v-else
        width="14"
        height="14"
        viewBox="0 0 14 14"
        fill="none"
      >
        <circle
          cx="7"
          cy="7"
          r="5.5"
          stroke="currentColor"
          stroke-width="1.2"
        />
        <path
          d="M7 6v3.5"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
        />
        <circle
          cx="7"
          cy="4"
          r="0.7"
          fill="currentColor"
        />
      </svg>
    </span>
    <div class="sage-alert__body">
      <div
        v-if="title"
        class="sage-alert__title"
      >
        {{ title }}
      </div>
      <div class="sage-alert__content">
        <slot />
      </div>
    </div>
    <button
      v-if="closable"
      type="button"
      class="sage-alert__close"
      aria-label="关闭通知"
      @click="$emit('close')"
    >
      <svg
        width="12"
        height="12"
        viewBox="0 0 12 12"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M3 3l6 6M9 3L3 9"
          stroke="currentColor"
          stroke-width="1.4"
          stroke-linecap="round"
        />
      </svg>
    </button>
  </div>
</template>

<style lang="scss" scoped>
.sage-alert {
  display: flex;
  align-items: flex-start;
  gap: var(--space-md);
  padding: var(--space-md) var(--space-lg);
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  border-left-width: 2px;
  font-size: var(--text-sm);
  line-height: var(--lh-loose);
}

.sage-alert--info {
  background: var(--color-status-info-bg);
  color: var(--color-status-info-fg);
  border-color: var(--color-status-info-border);
}
.sage-alert--success {
  background: var(--color-status-success-bg);
  color: var(--color-status-success-fg);
  border-color: var(--color-status-success-border);
}
.sage-alert--warning {
  background: var(--color-status-warning-bg);
  color: var(--color-status-warning-fg);
  border-color: var(--color-status-warning-border);
}
.sage-alert--error {
  background: var(--color-status-error-bg);
  color: var(--color-status-error-fg);
  border-color: var(--color-status-error-border);
}

.sage-alert__icon {
  flex: 0 0 14px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-top: 3px;
}

.sage-alert__body {
  flex: 1;
  min-width: 0;
}

.sage-alert__title {
  font-weight: var(--font-semibold);
  margin-bottom: 2px;
}

.sage-alert__content {
  color: inherit;
  opacity: 0.9;
}

.sage-alert__close {
  appearance: none;
  background: transparent;
  border: none;
  color: currentColor;
  cursor: pointer;
  padding: 0;
  width: 20px;
  height: 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-xs);
  opacity: 0.6;
  transition: opacity var(--transition-fast), background var(--transition-fast);

  &:hover {
    opacity: 1;
    background: rgba(0, 0, 0, 0.08);
  }
}
</style>
