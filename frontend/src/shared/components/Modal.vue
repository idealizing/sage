<script setup lang="ts">
import { ref } from 'vue'
import Overlay from './Overlay.vue'
import Button from './Button.vue'
import Input from './Input.vue'
import { useFocusTrap } from '@/shared/composables/useFocusTrap'
import { useEscape } from '@/shared/composables/useEscape'
import type { ConfirmOpts } from '@/shared/composables/useModal'

const visible = ref(false)
const title = ref('')
const message = ref('')
const mode = ref<'confirm' | 'prompt'>('confirm')
const inputValue = ref('')
const size = ref<'sm' | 'md' | 'lg'>('md')
const submitText = ref('确定')
const cancelText = ref('取消')
const danger = ref(false)

let confirmResolve: ((value: boolean) => void) | null = null
let promptResolve: ((value: string | null) => void) | null = null

const modalRef = ref<HTMLElement | null>(null)
const titleId = `sage-modal-title-${Math.random().toString(36).slice(2, 8)}`

useFocusTrap(modalRef, visible)
useEscape(visible, () => handleCancel())

function confirm(msg: string, ttl = '确认', opts?: ConfirmOpts): Promise<boolean> {
  mode.value = 'confirm'
  title.value = ttl
  message.value = msg
  size.value = opts?.size ?? 'sm'
  submitText.value = opts?.okLabel ?? '确定'
  cancelText.value = opts?.cancelLabel ?? '取消'
  danger.value = opts?.danger ?? false
  visible.value = true
  return new Promise((resolve) => { confirmResolve = resolve })
}

function prompt(msg: string, ttl = '输入', defaultVal = ''): Promise<string | null> {
  mode.value = 'prompt'
  title.value = ttl
  message.value = msg
  inputValue.value = defaultVal
  size.value = 'sm'
  submitText.value = '确定'
  cancelText.value = '取消'
  danger.value = false
  visible.value = true
  return new Promise((resolve) => { promptResolve = resolve })
}

function clearResolvers() {
  confirmResolve = null
  promptResolve = null
}

function handleConfirm() {
  visible.value = false
  if (mode.value === 'confirm') confirmResolve?.(true)
  else promptResolve?.(inputValue.value || null)
  clearResolvers()
}

function handleCancel() {
  visible.value = false
  if (mode.value === 'confirm') confirmResolve?.(false)
  else promptResolve?.(null)
  clearResolvers()
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter') {
    e.preventDefault()
    handleConfirm()
  }
}

defineExpose({ confirm, prompt })
</script>

<template>
  <Overlay
    :open="visible"
    @close="handleCancel"
  >
    <div
      ref="modalRef"
      :class="['sage-modal', `sage-modal--${size}`]"
      role="dialog"
      aria-modal="true"
      :aria-labelledby="titleId"
      tabindex="-1"
      @click.stop
      @keydown="handleKeydown"
    >
      <header class="sage-modal__header">
        <h2
          :id="titleId"
          class="sage-modal__title"
        >
          {{ title }}
        </h2>
      </header>
      <div class="sage-modal__body">
        <p
          v-if="message"
          class="sage-modal__message"
        >
          {{ message }}
        </p>
        <Input
          v-if="mode === 'prompt'"
          v-model="inputValue"
          class="sage-modal-prompt-input"
          autofocus
        />
      </div>
      <footer class="sage-modal__footer">
        <Button
          variant="secondary"
          @click="handleCancel"
        >
          {{ cancelText }}
        </Button>
        <Button
          :variant="danger ? 'danger' : 'primary'"
          @click="handleConfirm"
        >
          {{ submitText }}
        </Button>
      </footer>
    </div>
  </Overlay>
</template>

<style lang="scss" scoped>
.sage-modal {
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-md);
  max-height: calc(100vh - var(--space-3xl));
  max-width: calc(100vw - var(--space-2xl));
  display: flex;
  flex-direction: column;
  width: 100%;
  outline: none;
}

.sage-modal--sm {
  width: 340px;
}
.sage-modal--md {
  width: 440px;
}
.sage-modal--lg {
  width: 640px;
}

.sage-modal__header {
  padding: var(--space-lg) var(--space-lg) var(--space-sm);
  border-bottom: 1px solid var(--color-hairline);
}

.sage-modal__title {
  font-family: var(--font-display);
  font-size: var(--text-xl);
  font-weight: var(--font-semibold);
  line-height: var(--lh-snug);
  letter-spacing: var(--tracking-tight);
  color: var(--color-text-heading);
  margin: 0;
}

.sage-modal__body {
  padding: var(--space-md) var(--space-lg);
  overflow-y: auto;
  flex: 1;
  font-size: var(--text-sm);
  line-height: var(--lh-base);
  color: var(--color-text-primary);
}

.sage-modal__message {
  margin: 0 0 var(--space-md);
  color: var(--color-text-primary);
}

.sage-modal-prompt-input {
  margin-top: var(--space-sm);
}

.sage-modal__footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-lg) var(--space-lg);
  border-top: 1px solid var(--color-hairline);
}
</style>
