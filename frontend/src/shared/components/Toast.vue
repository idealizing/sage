<script setup lang="ts">
import { ref } from 'vue'
import { X } from 'lucide-vue-next'
import type { ToastAPI } from '@/shared/composables/useToast'

type ToastVariant = 'info' | 'success' | 'warning' | 'error'

interface ToastItem {
  id: string
  variant: ToastVariant
  message: string
}

const toasts = ref<ToastItem[]>([])
let nextId = 0

function dismiss(id: string) {
  toasts.value = toasts.value.filter((t) => t.id !== id)
}

function show(variant: ToastVariant, message: string, duration: number): string {
  const id = `sage-toast-${++nextId}`
  const item: ToastItem = {
    id,
    variant,
    message,
  }
  toasts.value.push(item)
  setTimeout(() => dismiss(id), duration)
  return id
}

const api: ToastAPI = {
  info: (message) => show('info', message, 3000),
  success: (message) => show('success', message, 3000),
  warning: (message) => show('warning', message, 3500),
  error: (message) => show('error', message, 4000),
}

defineExpose({
  info: api.info,
  success: api.success,
  warning: api.warning,
  error: api.error,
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
          <span class="sage-toast__message">{{ t.message }}</span>
          <button
            type="button"
            class="sage-toast__close"
            aria-label="关闭通知"
            @click="dismiss(t.id)"
          >
            <X
              :size="12"
              aria-hidden="true"
            />
          </button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style lang="scss" scoped>
.sage-toast-container {
  position: fixed;
  top: var(--space-lg);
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
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  border-left-width: 2px;
  font-size: var(--text-sm);
  line-height: var(--lh-base);
  background: var(--color-bg-elevated);
  color: var(--color-text-primary);
  box-shadow: var(--shadow-sm);
  min-width: 240px;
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
