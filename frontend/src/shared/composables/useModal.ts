import { inject, type Ref } from 'vue'

/**
 * useModal — 类型化 Modal facade。
 *
 * 走 `inject('modal')` 拿现有 Modal 组件(沿用旧 key;Modal 组件 defineExpose
 * 暴露 confirm / prompt / form)。Phase 2-6 迁完后再统一改成 InjectionKey symbol。
 *
 * 用法:
 *   const modal = useModal()
 *   const ok = await modal.confirm('确定要删除?', '删除确认')
 *   if (ok) doDelete()
 *   const name = await modal.prompt('给这个 key 命名', 'laptop')
 */
export interface FormField {
  name: string
  label: string
  type: string
  placeholder?: string
  required?: boolean
  value?: string
  options?: Array<{ value: string; label: string }>
}

export interface FormConfig {
  title: string
  message?: string
  fields: FormField[]
  submitText?: string
  cancelText?: string
  size?: 'sm' | 'md' | 'lg'
}

export interface ConfirmOpts {
  size?: 'sm' | 'md' | 'lg'
  okLabel?: string
  cancelLabel?: string
  danger?: boolean
}

export interface ModalAPI {
  confirm: (msg: string, title?: string, opts?: ConfirmOpts) => Promise<boolean>
  prompt: (msg: string, title?: string, defaultVal?: string) => Promise<string | null>
  form: (cfg: FormConfig) => Promise<Record<string, string> | null>
}

const MODAL_KEY = 'modal' as const

export function useModal(): ModalAPI {
  const injected = inject<Ref<ModalAPI | null> | ModalAPI | null>(MODAL_KEY, null)
  if (!injected) return noopModal()
  if (typeof (injected as Ref<ModalAPI>).value !== 'undefined') {
    return (injected as Ref<ModalAPI>).value
  }
  return injected as ModalAPI
}

function noopModal(): ModalAPI {
  return {
    confirm: async () => false,
    prompt: async () => null,
    form: async () => null,
  }
}
