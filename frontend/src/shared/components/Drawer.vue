<script setup lang="ts">
/**
 * Drawer — Sage side panel primitive.
 *
 * 行为:
 *  - 用 Overlay 做 scrim + scroll lock
 *  - side=right|left,默认 right
 *  - useFocusTrap 锁焦点 + return-focus
 *  - useEscape 关闭
 *  - scrim click 关闭
 *
 * 用法:
 *   <Drawer :open="open" title="记忆详情" @close="open = false">
 *     <p>... 详情 ...</p>
 *   </Drawer>
 */
import { ref, watch, nextTick } from 'vue'
import Overlay from './Overlay.vue'
import { useFocusTrap } from '@/shared/composables/useFocusTrap'
import { useEscape } from '@/shared/composables/useEscape'

const props = withDefaults(
  defineProps<{
    open: boolean
    title?: string
    description?: string
    side?: 'right' | 'left'
    width?: string
    closeOnScrim?: boolean
  }>(),
  {
    side: 'right',
    width: 'min(560px, 100vw)',
    closeOnScrim: true,
  }
)

const emit = defineEmits<{
  close: []
}>()

const drawerRef = ref<HTMLElement | null>(null)
const activeRef = ref(props.open)
const titleId = `sage-drawer-title-${Math.random().toString(36).slice(2, 8)}`

watch(() => props.open, (v) => { activeRef.value = v }, { immediate: true })

useFocusTrap(drawerRef, activeRef)
useEscape(activeRef, () => emit('close'))

function onScrimClick() {
  if (props.closeOnScrim) emit('close')
}

watch(() => props.open, async (open) => {
  if (open) {
    await nextTick()
    drawerRef.value?.focus()
  }
})
</script>

<template>
  <Overlay
    :open="open"
    :scrim="true"
    :transparent="false"
    @close="onScrimClick"
  >
    <div
      ref="drawerRef"
      :class="[
        'sage-drawer',
        `sage-drawer--${side}`,
      ]"
      role="dialog"
      aria-modal="true"
      :aria-labelledby="title ? titleId : undefined"
      tabindex="-1"
      :style="{ width }"
      @click.stop
    >
      <header
        v-if="title || $slots.header"
        class="sage-drawer__header"
      >
        <slot name="header">
          <h2
            :id="titleId"
            class="sage-drawer__title"
          >
            {{ title }}
          </h2>
        </slot>
        <button
          type="button"
          class="sage-drawer__close"
          aria-label="关闭"
          @click="$emit('close')"
        >
          <svg
            width="14"
            height="14"
            viewBox="0 0 14 14"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M3 3L11 11M11 3L3 11"
              stroke="currentColor"
              stroke-width="1.4"
              stroke-linecap="round"
            />
          </svg>
        </button>
      </header>
      <div class="sage-drawer__body">
        <slot />
      </div>
      <footer
        v-if="$slots.footer"
        class="sage-drawer__footer"
      >
        <slot name="footer" />
      </footer>
    </div>
  </Overlay>
</template>

<style lang="scss" scoped>
.sage-drawer {
  position: fixed;
  top: 0;
  bottom: 0;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  display: flex;
  flex-direction: column;
  outline: none;
  z-index: var(--z-modal);
  max-width: 100vw;
}

.sage-drawer--right {
  right: 0;
  border-left: 1px solid var(--color-border-default);
  border-right: none;
  border-top: none;
  border-bottom: none;
  border-radius: var(--radius-lg) 0 0 var(--radius-lg);
  box-shadow: var(--shadow-md);
}

.sage-drawer--left {
  left: 0;
  border-right: 1px solid var(--color-border-default);
  border-left: none;
  border-top: none;
  border-bottom: none;
  border-radius: 0 var(--radius-lg) var(--radius-lg) 0;
  box-shadow: var(--shadow-md);
}

.sage-drawer__header {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding: var(--space-md) var(--space-lg);
  border-bottom: 1px solid var(--color-hairline);
  flex: 0 0 auto;
}

.sage-drawer__title {
  flex: 1;
  font-family: var(--font-display);
  font-size: var(--text-lg);
  font-weight: var(--font-semibold);
  line-height: var(--lh-snug);
  letter-spacing: var(--tracking-tight);
  color: var(--color-text-heading);
  margin: 0;
}

.sage-drawer__close {
  appearance: none;
  background: transparent;
  border: 1px solid transparent;
  color: var(--color-text-tertiary);
  width: 28px;
  height: 28px;
  border-radius: var(--radius-xs);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: background var(--transition-fast), color var(--transition-fast);

  &:hover {
    background: var(--color-bg-hover);
    color: var(--color-text-primary);
  }
}

.sage-drawer__body {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-lg);
  font-size: var(--text-sm);
  line-height: var(--lh-loose);
  color: var(--color-text-primary);
}

.sage-drawer__footer {
  padding: var(--space-md) var(--space-lg);
  border-top: 1px solid var(--color-hairline);
  display: flex;
  justify-content: flex-end;
  gap: var(--space-sm);
}
</style>
