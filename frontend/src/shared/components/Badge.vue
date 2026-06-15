<script setup lang="ts">
/**
 * Badge — Sage small status label.
 *
 * 静态 label(无 status 枚举映射);比 Tag 更小,比 StatusPill 更通用。
 * 用于标识"角色" / "分类" 等不映射状态的标签。
 */
defineProps<{
  variant?: 'neutral' | 'accent' | 'success' | 'warning' | 'error' | 'info'
}>()
</script>

<template>
  <span :class="['sage-badge', `sage-badge--${variant ?? 'neutral'}`]">
    <slot />
  </span>
</template>

<style lang="scss" scoped>
.sage-badge {
  display: inline-flex;
  align-items: center;
  font-family: var(--font-body);
  font-size: var(--text-2xs);
  font-weight: var(--font-medium);
  letter-spacing: var(--tracking-marginalia);
  text-transform: uppercase;
  line-height: 1;
  padding: 3px 6px;
  border-radius: var(--radius-xs);
  border: 1px solid transparent;
  white-space: nowrap;
  user-select: none;
}

.sage-badge--neutral {
  background: var(--color-bg-active);
  color: var(--color-text-secondary);
  border-color: var(--color-hairline);
}
.sage-badge--accent {
  background: var(--color-accent-subtle);
  color: var(--color-accent);
  border-color: var(--color-accent-200);
}
.sage-badge--success {
  background: var(--color-status-success-bg);
  color: var(--color-status-success-fg);
  border-color: var(--color-status-success-border);
}
.sage-badge--warning {
  background: var(--color-status-warning-bg);
  color: var(--color-status-warning-fg);
  border-color: var(--color-status-warning-border);
}
.sage-badge--error {
  background: var(--color-status-error-bg);
  color: var(--color-status-error-fg);
  border-color: var(--color-status-error-border);
}
.sage-badge--info {
  background: var(--color-status-info-bg);
  color: var(--color-status-info-fg);
  border-color: var(--color-status-info-border);
}
</style>
