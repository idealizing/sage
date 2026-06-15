<script setup lang="ts">
/**
 * Tag — Sage chip primitive.
 *
 * 圆角 999px pill;closable 时显示 X 按钮;variant 控制语义。
 * 用来代替 Sage 内部各处的"记忆类型 / 工具类型 / 实体标签"。
 *
 * 用法:
 *   <Tag>preference</Tag>
 *   <Tag variant="accent" closable @close="…">entity</Tag>
 */
defineProps<{
  variant?: 'neutral' | 'accent' | 'success' | 'warning' | 'error' | 'info'
  closable?: boolean
  size?: 'sm' | 'md'
}>()

defineEmits<{
  close: []
}>()
</script>

<template>
  <span :class="['sage-tag', `sage-tag--${variant ?? 'neutral'}`, `sage-tag--${size ?? 'md'}`]">
    <span class="sage-tag__label"><slot /></span>
    <button
      v-if="closable"
      type="button"
      :aria-label="'移除 ' + ($slots.default ? String($slots.default()) : '')"
      class="sage-tag__close"
      @click="$emit('close')"
    >
      <svg
        width="10"
        height="10"
        viewBox="0 0 10 10"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M2.5 2.5L7.5 7.5M7.5 2.5L2.5 7.5"
          stroke="currentColor"
          stroke-width="1.4"
          stroke-linecap="round"
        />
      </svg>
    </button>
  </span>
</template>

<style lang="scss" scoped>
.sage-tag {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  border-radius: var(--radius-full);
  font-family: var(--font-body);
  font-size: var(--text-xs);
  line-height: 1;
  letter-spacing: var(--tracking-normal);
  padding: 0 var(--space-sm);
  border: 1px solid transparent;
  white-space: nowrap;
  user-select: none;
}

.sage-tag--sm {
  height: 20px;
  padding: 0 var(--space-xs);
}
.sage-tag--md {
  height: 24px;
}

.sage-tag--neutral {
  background: var(--color-bg-active);
  color: var(--color-text-secondary);
  border-color: var(--color-hairline);
}

.sage-tag--accent {
  background: var(--color-accent-subtle);
  color: var(--color-accent);
  border-color: var(--color-accent-200);
}

.sage-tag--success {
  background: var(--color-status-success-bg);
  color: var(--color-status-success-fg);
  border-color: var(--color-status-success-border);
}
.sage-tag--warning {
  background: var(--color-status-warning-bg);
  color: var(--color-status-warning-fg);
  border-color: var(--color-status-warning-border);
}
.sage-tag--error {
  background: var(--color-status-error-bg);
  color: var(--color-status-error-fg);
  border-color: var(--color-status-error-border);
}
.sage-tag--info {
  background: var(--color-status-info-bg);
  color: var(--color-status-info-fg);
  border-color: var(--color-status-info-border);
}

.sage-tag__close {
  appearance: none;
  background: transparent;
  border: none;
  color: currentColor;
  cursor: pointer;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  opacity: 0.6;
  transition: opacity var(--transition-fast), background var(--transition-fast);

  &:hover {
    opacity: 1;
    background: rgba(0, 0, 0, 0.08);
  }
}
</style>
