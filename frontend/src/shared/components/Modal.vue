<script setup lang="ts">
/**
 * Modal — Sage accessible dialog primitive.
 *
 * 重写后(Phase 1.2d)行为:
 *  - role=dialog aria-modal=true + 标题 aria-labelledby
 *  - Overlay + useFocusTrap + useEscape + return-focus
 *  - 保留旧 imperative API: confirm(msg, title) / prompt(msg, title, default) / form(cfg)
 *    老调用方(`App.vue` 注入的 `useModal`)无须立刻改写;Phase 2-6 再换
 *
 * 用法一(imperative,via inject('modal') or useModal()):
 *   const modal = useModal()
 *   const ok = await modal.confirm('确定要删除这个知识库?')
 *
 * 用法二(声明式,直接放模板里):
 *   <Modal :open="open" title="…" @close="open = false" @confirm="onConfirm">…</Modal>
 */
import { ref, nextTick, watch } from 'vue'
import Overlay from './Overlay.vue'
import { useFocusTrap } from '@/shared/composables/useFocusTrap'
import { useEscape } from '@/shared/composables/useEscape'

type FormField = {
  name: string
  label: string
  type: string
  placeholder?: string
  required?: boolean
  value?: string
  options?: Array<{ value: string; label: string }>
}

type ConfirmOpts = {
  size?: 'sm' | 'md' | 'lg'
  okLabel?: string
  cancelLabel?: string
  danger?: boolean
}

const visible = ref(false)
const title = ref('')
const message = ref('')
const mode = ref<'confirm' | 'prompt' | 'form'>('confirm')
const inputValue = ref('')
const formFields = ref<FormField[]>([])
const formValues = ref<Record<string, string>>({})
const size = ref<'sm' | 'md' | 'lg'>('md')
const submitText = ref('确定')
const cancelText = ref('取消')

let _resolve: ((value: any) => void) | null = null

const modalRef = ref<HTMLElement | null>(null)
const activeRef = ref(false)
const titleId = `sage-modal-title-${Math.random().toString(36).slice(2, 8)}`

useFocusTrap(modalRef, activeRef)
useEscape(activeRef, () => handleCancel())

function confirm(msg: string, ttl = '确认', opts?: ConfirmOpts): Promise<boolean> {
  mode.value = 'confirm'
  title.value = ttl
  message.value = msg
  size.value = opts?.size ?? 'sm'
  submitText.value = opts?.okLabel ?? '确定'
  cancelText.value = opts?.cancelLabel ?? '取消'
  visible.value = true
  return new Promise((resolve) => { _resolve = resolve })
}

function prompt(msg: string, ttl = '输入', defaultVal = ''): Promise<string | null> {
  mode.value = 'prompt'
  title.value = ttl
  message.value = msg
  inputValue.value = defaultVal
  size.value = opts_default_size('prompt')
  submitText.value = '确定'
  cancelText.value = '取消'
  visible.value = true
  return new Promise((resolve) => { _resolve = resolve })
}

function form(cfg: { title: string; message?: string; fields: FormField[]; submitText?: string; cancelText?: string; size?: 'sm' | 'md' | 'lg' }): Promise<Record<string, string> | null> {
  mode.value = 'form'
  title.value = cfg.title
  message.value = cfg.message ?? ''
  formFields.value = cfg.fields
  formValues.value = {}
  size.value = cfg.size ?? 'md'
  submitText.value = cfg.submitText ?? '提交'
  cancelText.value = cfg.cancelText ?? '取消'
  visible.value = true
  return new Promise((resolve) => { _resolve = resolve })
}

// 内部小工具 —— prompt 默认小尺寸
function opts_default_size(_: 'prompt') { return 'sm' as const }

watch(visible, async (v) => {
  activeRef.value = v
  if (v) {
    await nextTick()
    if (mode.value === 'prompt') {
      const input = modalRef.value?.querySelector<HTMLInputElement>('.sage-modal-prompt-input')
      input?.focus()
      input?.select()
    }
  }
})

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

function handleScrimClick() {
  handleCancel()
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && mode.value !== 'form') {
    e.preventDefault()
    handleConfirm()
  }
}

defineExpose({ confirm, prompt, form })
</script>

<template>
  <Overlay
    :open="visible"
    :scrim="true"
    @close="handleScrimClick"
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
        <input
          v-if="mode === 'prompt'"
          v-model="inputValue"
          class="sage-modal-prompt-input sage-input sage-input--md"
          @keydown="handleKeydown"
        >
        <div
          v-if="mode === 'form'"
          class="sage-modal-form"
        >
          <div
            v-for="field in formFields"
            :key="field.name"
            class="sage-modal-form__field"
          >
            <label class="sage-modal-form__label">
              {{ field.label }}{{ field.required ? ' *' : '' }}
            </label>
            <select
              v-if="field.type === 'select'"
              v-model="formValues[field.name]"
              class="sage-input sage-input--md"
            >
              <option
                v-for="opt in field.options"
                :key="opt.value"
                :value="opt.value"
              >
                {{ opt.label }}
              </option>
            </select>
            <textarea
              v-else-if="field.type === 'textarea'"
              v-model="formValues[field.name]"
              :placeholder="field.placeholder"
              rows="3"
              class="sage-textarea sage-textarea--md"
            />
            <input
              v-else
              v-model="formValues[field.name]"
              :type="field.type"
              :placeholder="field.placeholder"
              class="sage-input sage-input--md"
            >
          </div>
        </div>
      </div>
      <footer class="sage-modal__footer">
        <button
          type="button"
          class="sage-btn sage-btn--ghost sage-btn--md"
          @click="handleCancel"
        >
          {{ cancelText }}
        </button>
        <button
          type="button"
          class="sage-btn sage-btn--primary sage-btn--md"
          @click="handleConfirm"
        >
          {{ submitText }}
        </button>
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
  width: 360px;
}
.sage-modal--md {
  width: 480px;
}
.sage-modal--lg {
  width: 720px;
}

.sage-modal__header {
  padding: var(--space-xl) var(--space-xl) var(--space-md);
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
  padding: var(--space-lg) var(--space-xl);
  overflow-y: auto;
  flex: 1;
  font-size: var(--text-sm);
  line-height: var(--lh-loose);
  color: var(--color-text-primary);
}

.sage-modal__message {
  margin: 0 0 var(--space-md);
  color: var(--color-text-primary);
}

.sage-modal-prompt-input {
  margin-top: var(--space-sm);
}

.sage-modal-form__field {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
  margin-bottom: var(--space-md);
}

.sage-modal-form__label {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  font-weight: var(--font-medium);
}

.sage-modal__footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-sm);
  padding: var(--space-md) var(--space-xl) var(--space-xl);
  border-top: 1px solid var(--color-hairline);
}
</style>
