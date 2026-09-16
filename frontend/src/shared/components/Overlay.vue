<script setup lang="ts">
import { toRef } from 'vue'
import { useBodyScrollLock } from '@/shared/composables/useBodyScrollLock'

const props = defineProps<{ open: boolean }>()

const emit = defineEmits<{
  close: []
}>()

useBodyScrollLock(toRef(props, 'open'))
</script>

<template>
  <Teleport to="body">
    <Transition name="sage-overlay">
      <div
        v-if="open"
        class="sage-overlay"
        @click.self="emit('close')"
      >
        <slot />
      </div>
    </Transition>
  </Teleport>
</template>

<style lang="scss" scoped>
.sage-overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-overlay);
  background: var(--color-overlay-scrim);
  display: flex;
  align-items: center;
  justify-content: center;
}

.sage-overlay-enter-active,
.sage-overlay-leave-active {
  transition: opacity var(--transition-base);
}

.sage-overlay-enter-from,
.sage-overlay-leave-to {
  opacity: 0;
}
</style>
