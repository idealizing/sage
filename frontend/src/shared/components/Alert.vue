<script setup lang="ts">
import { CircleX, Info, TriangleAlert } from 'lucide-vue-next'

defineProps<{
  variant?: 'info' | 'warning' | 'error'
  title?: string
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
      <TriangleAlert
        v-if="variant === 'warning'"
        :size="14"
      />
      <CircleX
        v-else-if="variant === 'error'"
        :size="14"
      />
      <Info
        v-else
        :size="14"
      />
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
  </div>
</template>

<style lang="scss" scoped>
.sage-alert {
  display: flex;
  align-items: flex-start;
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  border-left-width: 2px;
  font-size: var(--text-sm);
  line-height: var(--lh-base);
}

.sage-alert--info {
  background: var(--color-status-info-bg);
  color: var(--color-status-info-fg);
  border-color: var(--color-status-info-border);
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

</style>
