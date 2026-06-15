import { onBeforeUnmount, watch, type Ref } from 'vue'

/**
 * useFocusTrap — active=true 时把焦点圈在 container 内;
 * 关闭时把焦点还回 previously focused element。
 *
 * 处理 Tab / Shift+Tab 越界;以及 focus 离开 container(通过 shift+tab 进
 * 地址栏等)的兜底。
 *
 * 用法:
 *   const elRef = ref<HTMLElement | null>(null)
 *   const open = ref(false)
 *   useFocusTrap(elRef, open)
 */
const FOCUSABLE_SELECTOR = [
  'a[href]',
  'area[href]',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  'button:not([disabled])',
  'iframe',
  'object',
  'embed',
  '[tabindex]:not([tabindex="-1"])',
  '[contenteditable="true"]',
].join(',')

function getFocusable(container: HTMLElement): HTMLElement[] {
  return Array.from(
    container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)
  ).filter(
    (el) => !el.hasAttribute('disabled') && el.tabIndex !== -1 && isVisible(el)
  )
}

function isVisible(el: HTMLElement): boolean {
  return !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)
}

export function useFocusTrap(
  container: Ref<HTMLElement | null>,
  active: Ref<boolean>
) {
  let previouslyFocused: HTMLElement | null = null
  let sentinelStart: HTMLElement | null = null
  let sentinelEnd: HTMLElement | null = null

  function attach() {
    const el = container.value
    if (!el) return
    previouslyFocused = (document.activeElement as HTMLElement | null) ?? null

    // Inject focus sentinels for when focus escapes the container.
    if (!sentinelStart) {
      sentinelStart = document.createElement('div')
      sentinelStart.tabIndex = 0
      sentinelStart.setAttribute('aria-hidden', 'true')
      sentinelStart.style.cssText =
        'position:absolute;width:0;height:0;overflow:hidden;outline:none;'
      sentinelStart.addEventListener('focus', () => focusFirstIn(el))
    }
    if (!sentinelEnd) {
      sentinelEnd = document.createElement('div')
      sentinelEnd.tabIndex = 0
      sentinelEnd.setAttribute('aria-hidden', 'true')
      sentinelEnd.style.cssText =
        'position:absolute;width:0;height:0;overflow:hidden;outline:none;'
      sentinelEnd.addEventListener('focus', () => focusLastIn(el))
    }
    el.prepend(sentinelStart)
    el.append(sentinelEnd)

    // Move initial focus
    focusFirstIn(el)
  }

  function detach() {
    if (sentinelStart?.parentNode) sentinelStart.parentNode.removeChild(sentinelStart)
    if (sentinelEnd?.parentNode) sentinelEnd.parentNode.removeChild(sentinelEnd)
    if (previouslyFocused && typeof previouslyFocused.focus === 'function') {
      previouslyFocused.focus()
    }
  }

  function focusFirstIn(el: HTMLElement) {
    const list = getFocusable(el)
    ;(list[0] ?? el).focus()
  }

  function focusLastIn(el: HTMLElement) {
    const list = getFocusable(el)
    ;(list[list.length - 1] ?? el).focus()
  }

  function onKeydown(e: KeyboardEvent) {
    if (e.key !== 'Tab') return
    const el = container.value
    if (!el) return
    const list = getFocusable(el)
    if (list.length === 0) {
      e.preventDefault()
      return
    }
    const first = list[0]
    const last = list[list.length - 1]
    const current = document.activeElement as HTMLElement | null
    if (e.shiftKey) {
      if (current === first || !el.contains(current)) {
        e.preventDefault()
        last.focus()
      }
    } else {
      if (current === last || !el.contains(current)) {
        e.preventDefault()
        first.focus()
      }
    }
  }

  watch(
    active,
    (a) => {
      if (a) {
        // Wait for the next tick so the element exists in the DOM.
        queueMicrotask(attach)
        document.addEventListener('keydown', onKeydown, true)
      } else {
        detach()
        document.removeEventListener('keydown', onKeydown, true)
      }
    },
    { immediate: true }
  )

  onBeforeUnmount(() => {
    if (active.value) {
      detach()
      document.removeEventListener('keydown', onKeydown, true)
    }
  })
}
