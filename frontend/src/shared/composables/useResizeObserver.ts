import { onBeforeUnmount, onMounted, watch, type Ref } from 'vue'

/**
 * useResizeObserver — 监听元素尺寸变化,rAF 节流。
 *
 * 用法:
 *   const elRef = ref<HTMLElement | null>(null)
 *   useResizeObserver(elRef, (entry) => {
 *     console.log(entry.contentRect.width)
 *   })
 */
export function useResizeObserver(
  target: Ref<HTMLElement | null>,
  callback: (entry: ResizeObserverEntry) => void
) {
  let observer: ResizeObserver | null = null
  let frame = 0

  function detach() {
    if (observer) {
      observer.disconnect()
      observer = null
    }
  }

  function attach() {
    if (!target.value) return
    detach()
    observer = new ResizeObserver((entries) => {
      if (frame) cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const entry = entries[entries.length - 1]
        if (entry) callback(entry)
      })
    })
    observer.observe(target.value)
  }

  onMounted(() => {
    if (target.value) attach()
  })

  watch(target, (el) => {
    if (el) attach()
    else detach()
  })

  onBeforeUnmount(() => {
    if (frame) cancelAnimationFrame(frame)
    detach()
  })
}
