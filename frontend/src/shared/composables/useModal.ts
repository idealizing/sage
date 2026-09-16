import { inject, isRef, type Ref } from 'vue'

export interface ConfirmOpts {
  size?: 'sm' | 'md' | 'lg'
  okLabel?: string
  cancelLabel?: string
  danger?: boolean
}

export interface ModalAPI {
  confirm: (message: string, title?: string, options?: ConfirmOpts) => Promise<boolean>
  prompt: (message: string, title?: string, defaultValue?: string) => Promise<string | null>
}

function isModalAPI(value: unknown): value is ModalAPI {
  if (!value || typeof value !== 'object') return false
  const api = value as Partial<ModalAPI>
  return typeof api.confirm === 'function' && typeof api.prompt === 'function'
}

export function useModal(): ModalAPI {
  const injected = inject<Ref<unknown> | ModalAPI | null>('modal', null)
  const resolve = (): ModalAPI | null => {
    const value = isRef(injected) ? injected.value : injected
    return isModalAPI(value) ? value : null
  }

  return {
    confirm: (message, title, options) =>
      resolve()?.confirm(message, title, options) ?? Promise.resolve(false),
    prompt: (message, title, defaultValue) =>
      resolve()?.prompt(message, title, defaultValue) ?? Promise.resolve(null),
  }
}
