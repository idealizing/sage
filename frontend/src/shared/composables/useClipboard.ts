/**
 * useClipboard — 复制文本到剪贴板。
 *
 * 用法:
 *   const { copy, copied, error } = useClipboard()
 *   await copy('hello')
 *   // copied.value 会在 1.5s 内为 true
 */
import { ref } from 'vue'

export interface UseClipboardReturn {
  copy: (text: string) => Promise<boolean>
  copied: typeof copied
  error: typeof error
}

const copied = ref(false)
const error = ref<Error | null>(null)
let resetTimer: ReturnType<typeof setTimeout> | null = null

export function useClipboard(timeout = 1500): UseClipboardReturn {
  async function copy(text: string): Promise<boolean> {
    error.value = null
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard API is unavailable')
      await navigator.clipboard.writeText(text)
      copied.value = true
      if (resetTimer) clearTimeout(resetTimer)
      resetTimer = setTimeout(() => { copied.value = false }, timeout)
      return true
    } catch (e) {
      error.value = e instanceof Error ? e : new Error(String(e))
      return false
    }
  }

  return { copy, copied, error }
}
