<script setup lang="ts">
const props = withDefaults(
  defineProps<{
    interactive?: boolean
    padding?: 'md' | 'lg'
  }>(),
  {
    interactive: false,
    padding: 'md',
  }
)

defineEmits<{
  click: [event: MouseEvent]
}>()

function onKeydown(e: KeyboardEvent) {
  if (!props.interactive) return
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    ;(e.currentTarget as HTMLElement).click()
  }
}
</script>

<template>
  <div
    :class="[
      'sage-card',
      `sage-card--pad-${padding}`,
      { 'sage-card--interactive': interactive },
    ]"
    :role="interactive ? 'button' : undefined"
    :tabindex="interactive ? 0 : undefined"
    @click="(e: MouseEvent) => interactive && $emit('click', e)"
    @keydown="onKeydown"
  >
    <div
      v-if="$slots.header"
      class="sage-card__header"
    >
      <slot name="header" />
    </div>
    <div class="sage-card__body">
      <slot />
    </div>
    <div
      v-if="$slots.footer"
      class="sage-card__footer"
    >
      <slot name="footer" />
    </div>
  </div>
</template>

<style lang="scss" scoped>
.sage-card {
  display: flex;
  flex-direction: column;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
}

.sage-card--pad-md .sage-card__body {
  padding: var(--space-md);
}
.sage-card--pad-lg .sage-card__body {
  padding: var(--space-xl);
}

.sage-card__header {
  padding: var(--space-sm) var(--space-md);
  border-bottom: 1px solid var(--color-hairline);
  transform: scaleY(1);
  /* Note: scaleY(0.5) on the border alone isn't worth the layout cost; rely
   * on the 0.5px-ish visual via the rgba hairline color. */
}

.sage-card__footer {
  padding: var(--space-sm) var(--space-md);
  border-top: 1px solid var(--color-hairline);
}

.sage-card--interactive {
  cursor: pointer;
  user-select: none;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast);

  &:hover {
    background: var(--color-bg-hover);
    border-color: var(--color-border-strong);
  }

  &:active {
    background: var(--color-bg-active);
  }
}
</style>
