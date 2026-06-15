import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'

/**
 * useBreakpoint — matchMedia 响应式断点。
 *
 * 用法:
 *   const isMobile = useBreakpoint('md') // true when viewport < 768px
 *   // 或 strict 模式: 显式判断 > 还是 <
 *   const isAtLeastLg = useBreakpoint('lg', 'up') // true when viewport >= 1024px
 */
export type Breakpoint = 'sm' | 'md' | 'lg' | 'xl'

const BREAKPOINTS: Record<Breakpoint, number> = {
  sm: 640,
  md: 768,
  lg: 1024,
  xl: 1280,
}

export function useBreakpoint(
  bp: Breakpoint,
  direction: 'up' | 'down' = 'down'
): Ref<boolean> {
  const value = ref(false)

  function query(): MediaQueryList {
    const q = direction === 'up'
      ? `(min-width: ${BREAKPOINTS[bp]}px)`
      : `(max-width: ${BREAKPOINTS[bp] - 1}px)`
    return window.matchMedia(q)
  }

  let mq: MediaQueryList | null = null

  function update() {
    if (mq) value.value = mq.matches
  }

  onMounted(() => {
    mq = query()
    value.value = mq.matches
    mq.addEventListener('change', update)
  })

  onBeforeUnmount(() => {
    mq?.removeEventListener('change', update)
  })

  return value
}
