<script setup lang="ts">
import { nextTick, ref, toRef, watch } from 'vue'
import { X } from 'lucide-vue-next'
import Overlay from './Overlay.vue'
import { useFocusTrap } from '@/shared/composables/useFocusTrap'
import { useEscape } from '@/shared/composables/useEscape'

const props = defineProps<{
  open: boolean
  title: string
}>()

const emit = defineEmits<{
  close: []
}>()

const drawerRef = ref<HTMLElement | null>(null)
const titleId = `sage-drawer-title-${Math.random().toString(36).slice(2, 8)}`

useFocusTrap(drawerRef, toRef(props, 'open'))
useEscape(toRef(props, 'open'), () => emit('close'))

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
    @close="emit('close')"
  >
    <div
      ref="drawerRef"
      class="sage-drawer"
      role="dialog"
      aria-modal="true"
      :aria-labelledby="titleId"
      tabindex="-1"
      @click.stop
    >
      <header class="sage-drawer__header">
        <h2
          :id="titleId"
          class="sage-drawer__title"
        >
          {{ title }}
        </h2>
        <button
          type="button"
          class="sage-drawer__close"
          aria-label="关闭"
          @click="$emit('close')"
        >
          <X
            :size="14"
            aria-hidden="true"
          />
        </button>
      </header>
      <div class="sage-drawer__body">
        <slot />
      </div>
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
  width: min(520px, 100vw);
  right: 0;
  border-left: 1px solid var(--color-border-default);
  border-right: none;
  border-top: none;
  border-bottom: none;
  border-radius: var(--radius-lg) 0 0 var(--radius-lg);
  box-shadow: var(--shadow-md);
}

.sage-drawer__header {
  display: flex;
  align-items: center;
  gap: var(--space-md);
  padding: var(--space-sm) var(--space-md);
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
  padding: var(--space-md);
  font-size: var(--text-sm);
  line-height: var(--lh-base);
  color: var(--color-text-primary);
}

</style>
