<script setup lang="ts">
import { ref } from 'vue'

const visible = ref(false)
const title = ref('')
const message = ref('')
const mode = ref<'confirm' | 'prompt' | 'form'>('confirm')
const inputValue = ref('')
const formFields = ref<Array<{ name: string; label: string; type: string; placeholder: string; required: boolean; options?: Array<{ value: string; label: string }> }>>([])
const formValues = ref<Record<string, string>>({})

let _resolve: ((value: string | boolean | Record<string, string> | null) => void) | null = null

function confirm(msg: string, ttl = '确认'): Promise<boolean> {
  mode.value = 'confirm'
  title.value = ttl
  message.value = msg
  visible.value = true
  return new Promise(resolve => { _resolve = resolve })
}

function prompt(msg: string, ttl = '输入', defaultVal = ''): Promise<string | null> {
  mode.value = 'prompt'
  title.value = ttl
  message.value = msg
  inputValue.value = defaultVal
  visible.value = true
  return new Promise(resolve => { _resolve = resolve })
}

function form(cfg: { title: string; fields: typeof formFields.value; submitText?: string }): Promise<Record<string, string> | null> {
  mode.value = 'form'
  title.value = cfg.title
  formFields.value = cfg.fields
  formValues.value = {}
  visible.value = true
  return new Promise(resolve => { _resolve = resolve })
}

function handleConfirm() {
  visible.value = false
  if (!_resolve) return
  if (mode.value === 'confirm') _resolve(true)
  else if (mode.value === 'prompt') _resolve(inputValue.value || null)
  else if (mode.value === 'form') _resolve({ ...formValues.value })
  _resolve = null
}

function handleCancel() {
  visible.value = false
  _resolve?.(null)
  _resolve = null
}

function handleOverlayClick() {
  handleCancel()
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && mode.value !== 'form') handleConfirm()
  if (e.key === 'Escape') handleCancel()
}

defineExpose({ confirm, prompt, form })
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="visible" class="sage-modal-overlay" @click="handleOverlayClick" @keydown="handleKeydown">
        <div class="sage-modal" @click.stop>
          <div class="sage-modal-title">{{ title }}</div>
          <div class="sage-modal-body">
            <p>{{ message }}</p>
            <input
              v-if="mode === 'prompt'"
              v-model="inputValue"
              class="sage-form-input"
              autofocus
              @keydown="handleKeydown"
            />
            <div v-if="mode === 'form'" class="sage-form">
              <div v-for="field in formFields" :key="field.name" class="sage-form-field">
                <label class="sage-form-label">{{ field.label }}{{ field.required ? ' *' : '' }}</label>
                <select v-if="field.type === 'select'" v-model="formValues[field.name]" class="sage-form-input">
                  <option v-for="opt in field.options" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
                </select>
                <textarea
                  v-else-if="field.type === 'textarea'"
                  v-model="formValues[field.name]"
                  class="sage-form-input"
                  :placeholder="field.placeholder"
                  rows="3"
                />
                <input
                  v-else
                  v-model="formValues[field.name]"
                  :type="field.type"
                  class="sage-form-input"
                  :placeholder="field.placeholder"
                />
              </div>
            </div>
          </div>
          <div class="sage-modal-actions">
            <button class="sage-btn sage-btn--secondary" @click="handleCancel">取消</button>
            <button class="sage-btn sage-btn--primary" @click="handleConfirm">确定</button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style lang="scss" scoped>
.sage-modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 9998;
}

.sage-modal {
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
  min-width: 360px;
  max-width: 500px;
  box-shadow: var(--shadow-lg);
}

.sage-modal-title {
  font-size: var(--text-lg);
  font-weight: var(--font-semibold);
  margin-bottom: var(--space-md);
}

.sage-modal-body {
  color: var(--sage-text-secondary);
  font-size: var(--text-sm);
  margin-bottom: var(--space-xl);
}

.sage-form-input {
  width: 100%;
  padding: var(--space-sm) var(--space-md);
  background: var(--sage-surface-hover);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  color: var(--sage-text-primary);
  font-family: inherit;
  font-size: var(--text-sm);
  margin-top: var(--space-sm);

  &:focus {
    outline: none;
    border-color: var(--sage-accent);
  }
}

.sage-form-field {
  margin-bottom: var(--space-md);

  .sage-form-label {
    display: block;
    font-size: var(--text-sm);
    color: var(--sage-text-secondary);
    margin-bottom: var(--space-xs);
  }
}

.sage-modal-actions {
  display: flex;
  gap: var(--space-sm);
  justify-content: flex-end;
}

.sage-btn {
  padding: var(--space-sm) var(--space-lg);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  cursor: pointer;
  transition: all var(--transition-fast);

  &--primary {
    background: var(--sage-accent);
    color: white;
    &:hover { background: var(--sage-accent-light); }
  }
  &--secondary {
    background: var(--sage-surface-active);
    color: var(--sage-text-primary);
    &:hover { background: var(--sage-surface-hover); }
  }
}

.modal-enter-active { transition: opacity 0.2s; }
.modal-leave-active { transition: opacity 0.15s; }
.modal-enter-from, .modal-leave-to { opacity: 0; }
</style>