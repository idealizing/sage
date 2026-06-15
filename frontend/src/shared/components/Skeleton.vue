<script setup lang="ts">
/**
 * Skeleton — Sage 骨架占位。
 *
 * 默认 shimmer 用 accent-100 tint;支持 width/height/radius。
 *
 * 用法:
 *   <Skeleton :width="160" :height="14" />
 *   <Skeleton :width="240" :height="14" radius="4" />
 */
defineProps<{
  width?: string | number
  height?: string | number
  radius?: string
}>()
</script>

<template>
  <span
    :class="['sage-skeleton', { 'sage-skeleton--text': !height }]"
    :style="{
      width: typeof width === 'number' ? `${width}px` : (width ?? undefined),
      height: typeof height === 'number' ? `${height}px` : (height ?? undefined),
      borderRadius: radius,
    }"
    aria-hidden="true"
  />
</template>

<style lang="scss" scoped>
.sage-skeleton {
  display: inline-block;
  background: linear-gradient(
    90deg,
    var(--color-bg-active) 0%,
    var(--color-bg-hover) 50%,
    var(--color-bg-active) 100%
  );
  background-size: 200% 100%;
  animation: sage-skeleton-shimmer 1.4s var(--ease-in-out) infinite;
  height: 1em;
  width: 100%;
  border-radius: var(--radius-xs);
}

.sage-skeleton--text {
  height: 0.9em;
  margin: 0.2em 0;
}

@keyframes sage-skeleton-shimmer {
  0% {
    background-position: 100% 0;
  }
  100% {
    background-position: -100% 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .sage-skeleton {
    animation: none;
    opacity: 0.6;
  }
}
</style>
