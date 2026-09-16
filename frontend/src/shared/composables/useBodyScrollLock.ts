import { onBeforeUnmount, watch, type Ref } from 'vue'

/** Centralizes body scroll locking for modal surfaces. */
export function useBodyScrollLock(active: Ref<boolean>) {
  let previousOverflow = ''
  let previousPaddingRight = ''
  let locked = false

  function lock() {
    if (locked || typeof document === 'undefined') return
    const scrollbarWidth = window.innerWidth - document.documentElement.clientWidth
    previousOverflow = document.body.style.overflow
    previousPaddingRight = document.body.style.paddingRight
    document.body.style.overflow = 'hidden'
    if (scrollbarWidth > 0) document.body.style.paddingRight = `${scrollbarWidth}px`
    locked = true
  }

  function unlock() {
    if (!locked || typeof document === 'undefined') return
    document.body.style.overflow = previousOverflow
    document.body.style.paddingRight = previousPaddingRight
    locked = false
  }

  watch(active, value => value ? lock() : unlock(), { immediate: true })
  onBeforeUnmount(unlock)
}
