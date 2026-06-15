<script setup lang="ts">
/**
 * Spinner — Sage inline spinner(只在 IconButton 内部兜底用,大块 loading
 * 应该用 filament scan)。
 *
 * 用法:
 *   <Spinner size="sm" label="加载中" />
 */
defineProps<{
  size?: 'xs' | 'sm' | 'md' | 'lg'
  label?: string
}>()
</script>

<template>
  <span
    :class="['sage-spinner', `sage-spinner--${size ?? 'md'}`]"
    :aria-label="label ?? '加载中'"
    role="status"
  >
    <svg
      width="1em"
      height="1em"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <circle
        cx="12"
        cy="12"
        r="9"
        stroke="currentColor"
        stroke-opacity="0.25"
        stroke-width="2"
      />
      <path
        d="M21 12a9 9 0 0 0-9-9"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
      />
    </svg>
  </span>
</template>

<style lang="scss" scoped>
.sage-spinner {
  display: inline-flex;
  color: var(--color-accent);
  line-height: 0;
}

.sage-spinner--xs {
  font-size: 12px;
}
.sage-spinner--sm {
  font-size: 14px;
}
.sage-spinner--md {
  font-size: 18px;
}
.sage-spinner--lg {
  font-size: 24px;
}

.sage-spinner svg {
  animation: sage-spinner-rotate 0.8s linear infinite;
}

@keyframes sage-spinner-rotate {
  to {
    transform: rotate(360deg);
  }
}

@media (prefers-reduced-motion: reduce) {
  .sage-spinner svg {
    animation-duration: 2s;
  }
}
</style>
