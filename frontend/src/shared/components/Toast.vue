<script setup lang="ts">
import { ref } from 'vue'

export interface ToastItem {
  id: number
  message: string
  type: 'success' | 'error' | 'warning' | 'info'
}

const toasts = ref<ToastItem[]>([])
let nextId = 0

function show(message: string, type: ToastItem['type'] = 'info') {
  const id = ++nextId
  toasts.value.push({ id, message, type })
  setTimeout(() => remove(id), 3000)
}

function remove(id: number) {
  toasts.value = toasts.value.filter(t => t.id !== id)
}

function success(msg: string) { show(msg, 'success') }
function error(msg: string) { show(msg, 'error') }
function warning(msg: string) { show(msg, 'warning') }
function info(msg: string) { show(msg, 'info') }

defineExpose({ show, success, error, warning, info })
</script>

<template>
  <div class="sage-toast-container">
    <TransitionGroup name="toast">
      <div
        v-for="toast in toasts"
        :key="toast.id"
        class="sage-toast"
        :class="`sage-toast--${toast.type}`"
        @click="remove(toast.id)"
      >
        {{ toast.message }}
      </div>
    </TransitionGroup>
  </div>
</template>

<style lang="scss" scoped>
.sage-toast-container {
  position: fixed;
  top: 80px;
  right: 20px;
  z-index: 9999;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.sage-toast {
  padding: 10px 20px;
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  cursor: pointer;
  box-shadow: var(--shadow-md);
  animation: slideIn 0.3s var(--ease-out);

  &--success { background: var(--sage-success); color: white; }
  &--error { background: var(--sage-error); color: white; }
  &--warning { background: var(--sage-warning); color: #1a1a1f; }
  &--info { background: var(--sage-info); color: white; }
}

.toast-enter-active { transition: all 0.3s var(--ease-out); }
.toast-leave-active { transition: all 0.2s ease-in; }
.toast-enter-from { opacity: 0; transform: translateX(40px); }
.toast-leave-to { opacity: 0; transform: translateY(-10px); }

@keyframes slideIn {
  from { opacity: 0; transform: translateX(40px); }
  to { opacity: 1; transform: translateX(0); }
}
</style>