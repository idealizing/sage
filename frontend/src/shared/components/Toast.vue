<script setup lang="ts">
/**
 * Toast — Sage 顶部通知条。
 *
 * 提供语义化变体;支持 title + message;info/success 用 polite,
 * warning/error 用 assertive;显式 X 关闭,body click 不再吞噬点击。
 *
 * 兼容旧 imperative API(通过 defineExpose)。
 */
import { ref } from 'vue'
import type { ToastAPI, ToastItem, ToastVariant } from '@/shared/composables/useToast'

const toasts = ref<ToastItem[]>([])
let nextId = 0

function dismiss(id: string) {
  toasts.value = toasts.value.filter((t) => t.id !== id)
}

function clear() {
  toasts.value = []
}

function show(variant: ToastVariant, message: string, opts?: { duration?: number; title?: string; closable?: boolean }): string {
  const id = `sage-toast-${++nextId}`
  const item: ToastItem = {
    id,
    variant,
    message,
    title: opts?.title,
    duration: opts?.duration ?? 4000,
    closable: opts?.closable ?? true,
  }
  toasts.value.push(item)
  if (item.duration > 0) {
    setTimeout(() => dismiss(id), item.duration)
  }
  return id
}

const api: ToastAPI = {
  show,
  info: (msg, opts) => show('info', msg, opts),
  success: (msg, opts) => show('success', msg, opts),
  warning: (msg, opts) => show('warning', msg, opts),
  error: (msg, opts) => show('error', msg, opts),
  dismiss,
  clear,
  toasts,
}

// Old imperative API 兼容(直接传字符串 success/error 等)
function _legacyShow(message: string, type: ToastVariant = 'info') {
  show(type, message, { duration: 3000 })
}

defineExpose({
  show: _legacyShow,
  info: (m: string) => show('info', m, { duration: 3000 }),
  success: (m: string) => show('success', m, { duration: 3000 }),
  error: (m: string) => show('error', m, { duration: 4000 }),
  warning: (m: string) => show('warning', m, { duration: 3000 }),
  __api: api,
})
</script>

<template>
  <Teleport to="body">
    <div
      class="sage-toast-container"
      aria-live="polite"
      aria-atomic="true"
    >
      <TransitionGroup name="sage-toast">
        <div
          v-for="t in toasts"
          :key="t.id"
          :class="['sage-toast', `sage-toast--${t.variant}`]"
          :role="(t.variant === 'warning' || t.variant === 'error') ? 'alert' : 'status'"
          :aria-live="(t.variant === 'warning' || t.variant === 'error') ? 'assertive' : 'polite'"
        >
          <span
            v-if="t.title"
            class="sage-toast__title"
          >{{ t.title }}</span>
          <span class="sage-toast__message">{{ t.message }}</span>
          <button
            v-if="t.closable"
            type="button"
            class="sage-toast__close"
            aria-label="关闭通知"
            @click="dismiss(t.id)"
          >
            <svg
              width="12"
              height="12"
              viewBox="0 0 12 12"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M3 3l6 6M9 3L3 9"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
              />
            </svg>
          </button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style lang="scss" scoped>
.sage-toast-container {
  position: fixed;
  top: var(--header-height);
  right: var(--space-lg);
  z-index: var(--z-toast);
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
  pointer-events: none;
  max-width: 360px;
}

.sage-toast {
  pointer-events: auto;
  display: flex;
  align-items: flex-start;
  gap: var(--space-md);
  padding: var(--space-md) var(--space-lg);
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  border-left-width: 2px;
  font-size: var(--text-sm);
  line-height: var(--lh-loose);
  background: var(--color-bg-elevated);
  color: var(--color-text-primary);
  box-shadow: var(--shadow-sm);
  min-width: 280px;
}

.sage-toast--info {
  background: var(--color-status-info-bg);
  color: var(--color-status-info-fg);
  border-color: var(--color-status-info-border);
}
.sage-toast--success {
  background: var(--color-status-success-bg);
  color: var(--color-status-success-fg);
  border-color: var(--color-status-success-border);
}
.sage-toast--warning {
  background: var(--color-status-warning-bg);
  color: var(--color-status-warning-fg);
  border-color: var(--color-status-warning-border);
}
.sage-toast--error {
  background: var(--color-status-error-bg);
  color: var(--color-status-error-fg);
  border-color: var(--color-status-error-border);
}

.sage-toast__title {
  font-weight: var(--font-semibold);
  flex: 0 0 auto;
  max-width: 50%;
}

.sage-toast__message {
  flex: 1;
  min-width: 0;
}

.sage-toast__close {
  appearance: none;
  background: transparent;
  border: none;
  color: currentColor;
  cursor: pointer;
  padding: 0;
  width: 20px;
  height: 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-xs);
  opacity: 0.6;
  transition: opacity var(--transition-fast), background var(--transition-fast);
  flex: 0 0 auto;

  &:hover {
    opacity: 1;
    background: rgba(0, 0, 0, 0.08);
  }
}

.sage-toast-enter-active {
  transition: transform var(--transition-base), opacity var(--transition-base);
}
.sage-toast-leave-active {
  transition: transform var(--transition-fast), opacity var(--transition-fast);
}
.sage-toast-enter-from {
  opacity: 0;
  transform: translateX(40px);
}
.sage-toast-leave-to {
  opacity: 0;
  transform: translateY(-10px);
}
</style>
