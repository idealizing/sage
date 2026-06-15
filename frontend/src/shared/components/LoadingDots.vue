<script setup lang="ts">
/**
 * LoadingDots — Sage inline 三点跳动,用于 chat 流式指示器。
 *
 * 区别于 Spinner:三粒小点,低关注度,适合 chat message 末尾。
 * 区别于 filament-scan:filament-scan 整容器加载指示,这是消息内的小提示。
 */
defineProps<{
  label?: string
  size?: 'sm' | 'md'
}>()
</script>

<template>
  <span
    :class="['sage-dots', `sage-dots--${size ?? 'md'}`]"
    :aria-label="label ?? '正在输入'"
    role="status"
  >
    <span class="sage-dots__dot" />
    <span class="sage-dots__dot" />
    <span class="sage-dots__dot" />
  </span>
</template>

<style lang="scss" scoped>
.sage-dots {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--color-text-tertiary);
}

.sage-dots__dot {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
  animation: sage-dots-bounce 1.2s var(--ease-in-out) infinite;

  &:nth-child(2) {
    animation-delay: 0.15s;
  }
  &:nth-child(3) {
    animation-delay: 0.3s;
  }
}

@keyframes sage-dots-bounce {
  0%, 60%, 100% {
    opacity: 0.3;
    transform: translateY(0);
  }
  30% {
    opacity: 1;
    transform: translateY(-2px);
  }
}

@media (prefers-reduced-motion: reduce) {
  .sage-dots__dot {
    animation-duration: 3s;
  }
}
</style>
