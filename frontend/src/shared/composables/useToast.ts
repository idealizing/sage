import { inject, isRef, type Ref } from 'vue'

type ToastMethod = (message: string) => string

export interface ToastAPI {
  info: ToastMethod
  success: ToastMethod
  warning: ToastMethod
  error: ToastMethod
}

function isToastAPI(value: unknown): value is ToastAPI {
  if (!value || typeof value !== 'object') return false
  const api = value as Partial<ToastAPI>
  return typeof api.info === 'function'
    && typeof api.success === 'function'
    && typeof api.warning === 'function'
    && typeof api.error === 'function'
}

export function useToast(): ToastAPI {
  const injected = inject<Ref<unknown> | ToastAPI | null>('toast', null)
  const resolve = (): ToastAPI | null => {
    const value = isRef(injected) ? injected.value : injected
    return isToastAPI(value) ? value : null
  }
  const call = (method: keyof ToastAPI, message: string) => resolve()?.[method](message) ?? ''

  return {
    info: (message) => call('info', message),
    success: (message) => call('success', message),
    warning: (message) => call('warning', message),
    error: (message) => call('error', message),
  }
}
