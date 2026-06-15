<script setup lang="ts">
/**
 * Textarea — Sage multi-line input primitive.
 *
 * 行为:原生 <textarea> 受控;可指定行数或 autosize。
 * autosize 模式用 onMounted 一次性挂 ResizeObserver(Phase 1.3 之后可
 * 改用 useResizeObserver composable)。
 */
import { ref, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'

const props = withDefaults(
  defineProps<{
    modelValue?: string | null
    size?: 'sm' | 'md'
    placeholder?: string
    invalid?: boolean
    disabled?: boolean
    readonly?: boolean
    autosize?: boolean
    rows?: number
    id?: string
    name?: string
    maxlength?: number
  }>(),
  {
    size: 'md',
    autosize: false,
    rows: 3,
  }
)

defineEmits<{
  'update:modelValue': [value: string]
  focus: [event: FocusEvent]
  blur: [event: FocusEvent]
}>()

const textareaRef = ref<HTMLTextAreaElement | null>(null)
let observer: ResizeObserver | null = null

function autoResize() {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${el.scrollHeight}px`
}

onMounted(() => {
  if (props.autosize && textareaRef.value) {
    autoResize()
    observer = new ResizeObserver(() => autoResize())
    observer.observe(textareaRef.value)
  }
})

onBeforeUnmount(() => {
  if (observer) {
    observer.disconnect()
    observer = null
  }
})

watch(
  () => props.modelValue,
  async () => {
    if (props.autosize) {
      await nextTick()
      autoResize()
    }
  }
)
</script>

<template>
  <textarea
    :id="id"
    ref="textareaRef"
    :name="name"
    :value="modelValue ?? ''"
    :placeholder="placeholder"
    :disabled="disabled"
    :readonly="readonly"
    :rows="autosize ? 1 : rows"
    :maxlength="maxlength"
    :class="[
      'sage-textarea',
      `sage-textarea--${size}`,
      { 'sage-textarea--invalid': invalid, 'sage-textarea--autosize': autosize },
    ]"
    @input="(e) => $emit('update:modelValue', (e.target as HTMLTextAreaElement).value)"
    @focus="(e) => $emit('focus', e)"
    @blur="(e) => $emit('blur', e)"
  />
</template>

<style lang="scss" scoped>
.sage-textarea {
  display: block;
  width: 100%;
  font-family: var(--font-body);
  font-size: var(--text-sm);
  line-height: var(--lh-base);
  letter-spacing: var(--tracking-normal);
  color: var(--color-text-primary);
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-sm);
  padding: var(--space-sm) var(--space-md);
  resize: vertical;
  min-height: 64px;
  transition:
    background var(--transition-fast),
    border-color var(--transition-fast);

  &::placeholder {
    color: var(--color-text-muted);
  }

  &:hover:not(:disabled):not(:read-only) {
    border-color: var(--color-border-strong);
  }

  &:focus {
    border-color: var(--color-border-focus);
  }

  &:disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }

  &--invalid,
  &--invalid:hover,
  &--invalid:focus {
    border-color: var(--color-status-error-border);
  }
}

.sage-textarea--autosize {
  resize: none;
  overflow: hidden;
}

.sage-textarea--sm {
  font-size: var(--text-xs);
}
</style>
