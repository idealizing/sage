<script setup lang="ts">
/**
 * EmptyState — Sage 空态展示。
 *
 * 替代 8+ 处各写各的空态(空 / 没结果 / 错误 / 占位)。
 *
 * 用法:
 *   <EmptyState title="还没有会话" description="开始你的第一次对话">
 *     <Button>新建会话</Button>
 *   </EmptyState>
 */
import type { Component } from 'vue'

defineProps<{
  title: string
  description?: string
  icon?: Component | string
}>()
</script>

<template>
  <div class="sage-empty">
    <div
      v-if="icon || $slots.icon"
      class="sage-empty__icon"
      aria-hidden="true"
    >
      <slot name="icon">
        <component
          :is="icon"
          v-if="icon && typeof icon !== 'string'"
        />
        <span v-else-if="icon">{{ icon }}</span>
        <svg
          v-else
          width="48"
          height="48"
          viewBox="0 0 48 48"
          fill="none"
        >
          <circle
            cx="24"
            cy="24"
            r="20"
            stroke="currentColor"
            stroke-opacity="0.18"
            stroke-width="1"
          />
          <path
            d="M16 24h16M24 16v16"
            stroke="currentColor"
            stroke-opacity="0.4"
            stroke-width="1"
            stroke-linecap="round"
          />
        </svg>
      </slot>
    </div>
    <h3 class="sage-empty__title">
      {{ title }}
    </h3>
    <p
      v-if="description"
      class="sage-empty__description"
    >
      {{ description }}
    </p>
    <div
      v-if="$slots.default"
      class="sage-empty__actions"
    >
      <slot />
    </div>
  </div>
</template>

<style lang="scss" scoped>
.sage-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: var(--space-3xl) var(--space-xl);
  color: var(--color-text-secondary);
}

.sage-empty__icon {
  color: var(--color-text-tertiary);
  margin-bottom: var(--space-lg);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.sage-empty__title {
  font-family: var(--font-display);
  font-size: var(--text-lg);
  font-weight: var(--font-semibold);
  line-height: var(--lh-snug);
  letter-spacing: var(--tracking-tight);
  color: var(--color-text-heading);
  margin: 0 0 var(--space-sm);
}

.sage-empty__description {
  font-size: var(--text-sm);
  line-height: var(--lh-loose);
  color: var(--color-text-tertiary);
  max-width: 360px;
  margin: 0 0 var(--space-lg);
}

.sage-empty__actions {
  display: flex;
  gap: var(--space-sm);
  flex-wrap: wrap;
  justify-content: center;
}
</style>
