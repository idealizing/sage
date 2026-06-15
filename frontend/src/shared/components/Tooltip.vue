<script setup lang="ts">
/**
 * Tooltip — Sage 纯 CSS 提示。
 *
 * 行为:无 JS visibility 控制;hover / focus 时显示,延迟 200ms,
 * 用 CSS-only 实现;无 arrow(克制)。
 *
 * 用法:
 *   <Tooltip content="保存为快捷键 Ctrl+S">
 *     <Button>保存</Button>
 *   </Tooltip>
 */
import { ref } from 'vue'

defineProps<{
  content: string
  placement?: 'top' | 'bottom' | 'left' | 'right'
}>()

const open = ref(false)
let timer: ReturnType<typeof setTimeout> | null = null

function show() {
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => { open.value = true }, 200)
}

function hide() {
  if (timer) clearTimeout(timer)
  open.value = false
}
</script>

<template>
  <span
    class="sage-tooltip"
    :class="[`sage-tooltip--${placement ?? 'top'}`, { 'sage-tooltip--open': open }]"
    @mouseenter="show"
    @mouseleave="hide"
    @focusin="show"
    @focusout="hide"
  >
    <span class="sage-tooltip__trigger"><slot /></span>
    <span
      class="sage-tooltip__content"
      role="tooltip"
      :aria-hidden="!open"
    >{{ content }}</span>
  </span>
</template>

<style lang="scss" scoped>
.sage-tooltip {
  position: relative;
  display: inline-flex;
}

.sage-tooltip__content {
  position: absolute;
  background: var(--color-bg-inverse);
  color: var(--color-text-inverse);
  font-family: var(--font-body);
  font-size: var(--text-xs);
  line-height: var(--lh-base);
  padding: 4px 8px;
  border-radius: var(--radius-md);
  white-space: nowrap;
  pointer-events: none;
  opacity: 0;
  transition: opacity var(--transition-fast);
  z-index: var(--z-tooltip);
  box-shadow: var(--shadow-sm);
  letter-spacing: var(--tracking-normal);
}

.sage-tooltip--top .sage-tooltip__content {
  bottom: calc(100% + 6px);
  left: 50%;
  transform: translateX(-50%);
}
.sage-tooltip--bottom .sage-tooltip__content {
  top: calc(100% + 6px);
  left: 50%;
  transform: translateX(-50%);
}
.sage-tooltip--left .sage-tooltip__content {
  right: calc(100% + 6px);
  top: 50%;
  transform: translateY(-50%);
}
.sage-tooltip--right .sage-tooltip__content {
  left: calc(100% + 6px);
  top: 50%;
  transform: translateY(-50%);
}

.sage-tooltip--open .sage-tooltip__content {
  opacity: 1;
}

@media (prefers-reduced-motion: reduce) {
  .sage-tooltip__content {
    transition: none;
  }
}
</style>
