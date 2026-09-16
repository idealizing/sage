import { nextTick, onScopeDispose, ref, watch, type Ref } from 'vue'

/** Follow new output only while the reader remains near the bottom. */
export function useChatScroll(container: Ref<HTMLElement | null>, content: () => string, session: () => string | null, thread: Ref<HTMLElement | null>) {
  const following = ref(true)
  let frame = 0
  function scrollToLatest() {
    following.value = true
    const element = container.value
    if (element) element.scrollTop = element.scrollHeight
  }
  function onScroll() {
    const element = container.value
    if (element) following.value = element.scrollHeight - element.scrollTop - element.clientHeight < 96
  }
  function schedule() {
    if (!following.value || frame) return
    frame = requestAnimationFrame(() => {
      frame = 0
      if (following.value) scrollToLatest()
    })
  }
  watch(content, schedule, { flush: 'post' })
  watch(session, async () => {
    following.value = true
    await nextTick()
    schedule()
  })
  // Markdown updates are throttled; resize follows the actual rendered height.
  let observer: ResizeObserver | undefined
  watch(thread, (element) => {
    observer?.disconnect()
    observer = undefined
    if (element) {
      observer = new ResizeObserver(schedule)
      observer.observe(element)
    }
  }, { flush: 'post' })
  onScopeDispose(() => {
    observer?.disconnect()
    cancelAnimationFrame(frame)
  })
  return { following, onScroll, scrollToLatest }
}
