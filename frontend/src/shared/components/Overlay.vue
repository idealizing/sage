<script setup lang="ts">
/**
 * Overlay — Sage 浮层底座。
 *
 * 行为:
 *  - Teleport 到 body
 *  - scrim 半透明背景,token 控制
 *  - open=true 时锁 body scroll
 *  - 不提供 esc / focus trap / click outside —— 那些是 Modal/Drawer/Dropdown 自己的事
 *  - 默认响应: scrim click 触发 close
 *
 * 用法:
 *   <Overlay :open="open" @close="open = false">
 *     <div class="my-popover">...</div>
 *   </Overlay>
 */
import { watch, onBeforeUnmount } from 'vue'

const props = withDefaults(
  defineProps<{
    open: boolean
    transparent?: boolean
    scrim?: boolean
    lockScroll?: boolean
  }>(),
  {
    transparent: false,
    scrim: true,
    lockScroll: true,
  }
)

const emit = defineEmits<{
  close: []
}>()

let prevOverflow = ''
let prevPaddingRight = ''

function lockBody() {
  if (typeof document === 'undefined') return
  const scrollBarWidth = window.innerWidth - document.documentElement.clientWidth
  prevOverflow = document.body.style.overflow
  prevPaddingRight = document.body.style.paddingRight
  document.body.style.overflow = 'hidden'
  if (scrollBarWidth > 0) {
    document.body.style.paddingRight = `${scrollBarWidth}px`
  }
}

function unlockBody() {
  if (typeof document === 'undefined') return
  document.body.style.overflow = prevOverflow
  document.body.style.paddingRight = prevPaddingRight
}

watch(
  () => props.open,
  (open) => {
    if (open && props.lockScroll) {
      lockBody()
    } else {
      unlockBody()
    }
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  unlockBody()
})

function onScrimClick() {
  if (!props.scrim) return
  emit('close')
}
</script>

<template>
  <Teleport to="body">
    <Transition name="sage-overlay">
      <div
        v-if="open"
        :class="['sage-overlay', { 'sage-overlay--transparent': transparent }]"
        :aria-hidden="transparent || undefined"
        @click.self="onScrimClick"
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

.sage-overlay--transparent {
  background: transparent;
  pointer-events: none;

  /* The slotted child should accept pointer events */
  :slotted(*) {
    pointer-events: auto;
  }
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
