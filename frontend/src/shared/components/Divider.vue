<script setup lang="ts">
/**
 * Divider — Sage hairline separator.
 *
 * 0.5px hairline(rgba),不是 border 1px 实线;vertical 用 scaleX(0.5) 实现细线。
 *
 * 用法:
 *   <Divider />
 *   <Divider orientation="vertical" inset="md" />
 */
defineProps<{
  orientation?: 'horizontal' | 'vertical'
  inset?: 'none' | 'sm' | 'md' | 'lg'
}>()
</script>

<template>
  <div
    role="separator"
    :aria-orientation="orientation ?? 'horizontal'"
    :class="[
      'sage-divider',
      `sage-divider--${orientation ?? 'horizontal'}`,
      `sage-divider--inset-${inset ?? 'none'}`,
    ]"
  />
</template>

<style lang="scss" scoped>
.sage-divider {
  background: var(--color-hairline);
  border: 0;
}

.sage-divider--horizontal {
  width: 100%;
  height: 1px;
  transform: scaleY(0.5);
  transform-origin: top;
}

.sage-divider--vertical {
  width: 1px;
  height: 100%;
  transform: scaleX(0.5);
  transform-origin: left;
  align-self: stretch;
}

.sage-divider--inset-sm.sage-divider--horizontal {
  margin: var(--space-sm) 0;
}
.sage-divider--inset-md.sage-divider--horizontal {
  margin: var(--space-lg) 0;
}
.sage-divider--inset-lg.sage-divider--horizontal {
  margin: var(--space-xl) 0;
}
.sage-divider--inset-sm.sage-divider--vertical {
  margin: 0 var(--space-sm);
}
.sage-divider--inset-md.sage-divider--vertical {
  margin: 0 var(--space-lg);
}
.sage-divider--inset-lg.sage-divider--vertical {
  margin: 0 var(--space-xl);
}
</style>
