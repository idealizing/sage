import { inject, type Ref } from 'vue'

/**
 * useToast — 类型化 Toast facade。
 *
 * 走 `inject('toast')` 拿现有 Toast 组件 ref(沿用旧 key 保 Phase 1 期间兼容);
 * Phase 2-6 迁完后再统一改成 InjectionKey symbol。
 *
 * 用法:
 *   const toast = useToast()
 *   toast.success('已保存')
 *   toast.error(errorMessage)
 *   toast.dismiss(id)
 */
export type ToastVariant = 'info' | 'success' | 'warning' | 'error'

export interface ToastOptions {
  /** 持续时间(ms),默认 4000 */
  duration?: number
  /** 是否可手动关闭 */
  closable?: boolean
  /** title 与 message 二选一,或都填 */
  title?: string
}

export interface ToastItem {
  id: string
  variant: ToastVariant
  message: string
  title?: string
  duration: number
  closable: boolean
}

export interface ToastAPI {
  /** 添加一条 toast,返回 id */
  show: (variant: ToastVariant, message: string, opts?: ToastOptions) => string
  info: (message: string, opts?: ToastOptions) => string
  success: (message: string, opts?: ToastOptions) => string
  warning: (message: string, opts?: ToastOptions) => string
  error: (message: string, opts?: ToastOptions) => string
  dismiss: (id: string) => void
  clear: () => void
  toasts: Ref<ToastItem[]>
}

const TOAST_KEY = 'toast' as const

/**
 * 获取 Toast API;如果未提供,返回一个 noop 实现(避免空指针)。
 * Toast 实际功能由 `shared/components/Toast.vue` 实现并 provide。
 */
export function useToast(): ToastAPI {
  const injected = inject<Ref<unknown> | ToastAPI | null>(TOAST_KEY, null)
  if (!injected) return noopToast()
  // 优先: 已是 API(直接 provide)
  if (typeof (injected as ToastAPI).info === 'function') {
    return injected as ToastAPI
  }
  // Ref<Component>: 取 ref.value,优先 __api 桥接
  const refVal = (injected as Ref<unknown>).value
  if (refVal && typeof refVal === 'object') {
    const candidate = refVal as { __api?: ToastAPI; info?: unknown; success?: unknown; warning?: unknown; error?: unknown }
    if (candidate.__api && typeof candidate.__api.info === 'function') {
      return candidate.__api
    }
    // 兼容旧 defineExpose({ info, success, error, warning }) 形式
    if (typeof candidate.info === 'function' && typeof candidate.success === 'function') {
      const c = candidate as unknown as {
        info: ToastAPI['info']
        success: ToastAPI['success']
        warning: ToastAPI['warning']
        error: ToastAPI['error']
      }
      return {
        show: (variant, message, opts) => {
          if (variant === 'success') return c.success(message, opts)
          if (variant === 'warning') return c.warning(message, opts)
          if (variant === 'error') return c.error(message, opts)
          return c.info(message, opts)
        },
        info: c.info,
        success: c.success,
        warning: c.warning,
        error: c.error,
        dismiss: () => {},
        clear: () => {},
        toasts: { value: [] as ToastItem[] } as unknown as Ref<ToastItem[]>,
      }
    }
  }
  return noopToast()
}

function noopToast(): ToastAPI {
  const noopRef = { value: [] as ToastItem[] } as Ref<ToastItem[]>
  return {
    show: () => '',
    info: () => '',
    success: () => '',
    warning: () => '',
    error: () => '',
    dismiss: () => {},
    clear: () => {},
    toasts: noopRef,
  }
}

export const TOAST_INJECTION_KEY = Symbol('sage:toast') as unknown as typeof TOAST_KEY
