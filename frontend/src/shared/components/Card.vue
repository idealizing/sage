<script setup lang="ts">
/**
 * Card — Sage container primitive.
 *
 * 默认:无圆角阴影,只有 1px hairline 边框;
 * interactive 模式: role=button tabindex=0 + Enter/Space + hover bg 变化;
 * padding 4 档:none / sm / md / lg。
 *
 * 用法:
 *   <Card>...</Card>
 *   <Card interactive @click="open">...</Card>
 *   <Card padding="sm"><template #header>...</template>...</Card>
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    as?: string
    interactive?: boolean
    padding?: 'none' | 'sm' | 'md' | 'lg'
    bordered?: boolean
  }>(),
  {
    as: 'div',
    interactive: false,
    padding: 'md',
    bordered: true,
  }
)

defineEmits<{
  click: [event: MouseEvent]
  keydown: [event: KeyboardEvent]
}>()

const tag = computed(() => (props.interactive ? 'div' : props.as))

function onKeydown(e: KeyboardEvent) {
  if (!props.interactive) return
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    ;(e.currentTarget as HTMLElement).click()
  }
}
</script>

<template>
  <component
    :is="tag"
    :class="[
      'sage-card',
      `sage-card--pad-${padding}`,
      { 'sage-card--bordered': bordered, 'sage-card--interactive': interactive },
    ]"
    :role="interactive ? 'button' : undefined"
    :tabindex="interactive ? 0 : undefined"
    @click="(e: MouseEvent) => interactive && $emit('click', e)"
    @keydown="(e: KeyboardEvent) => interactive && ($emit('keydown', e), onKeydown(e))"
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
  </component>
</template>

<style lang="scss" scoped>
.sage-card {
  display: flex;
  flex-direction: column;
  background: var(--color-bg-elevated);
  border-radius: var(--radius-lg);

  &--bordered {
    border: 1px solid var(--color-border-default);
  }
}

.sage-card--pad-none .sage-card__body,
.sage-card--pad-none .sage-card__header,
.sage-card--pad-none .sage-card__footer {
  padding: 0;
}
.sage-card--pad-sm .sage-card__body {
  padding: var(--space-md);
}
.sage-card--pad-md .sage-card__body {
  padding: var(--space-lg);
}
.sage-card--pad-lg .sage-card__body {
  padding: var(--space-xl);
}

.sage-card__header {
  padding: var(--space-md) var(--space-lg);
  border-bottom: 1px solid var(--color-hairline);
  transform: scaleY(1);
  /* Note: scaleY(0.5) on the border alone isn't worth the layout cost; rely
   * on the 0.5px-ish visual via the rgba hairline color. */
}

.sage-card__footer {
  padding: var(--space-md) var(--space-lg);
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
