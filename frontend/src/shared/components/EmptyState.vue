<script setup lang="ts">
defineProps<{ title: string }>()
</script>

<template>
  <div class="sage-empty">
    <h3 class="sage-empty__title">
      {{ title }}
    </h3>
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
  padding: var(--space-2xl) var(--space-xl);
  color: var(--color-text-secondary);
}

.sage-empty__title {
  font-family: var(--font-display);
  font-size: var(--text-md);
  font-weight: var(--font-semibold);
  line-height: var(--lh-snug);
  letter-spacing: var(--tracking-tight);
  color: var(--color-text-heading);
  margin: 0;
}

.sage-empty__actions {
  display: flex;
  gap: var(--space-sm);
  flex-wrap: wrap;
  justify-content: center;
  margin-top: var(--space-md);
}
</style>
