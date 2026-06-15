import { onBeforeUnmount, onMounted, watch, type Ref } from 'vue'

/**
 * useEscape — active=true 时挂在 document keydown,Esc 触发 handler。
 *
 * 用法:
 *   const open = ref(false)
 *   useEscape(open, () => { open.value = false })
 */
export function useEscape(
  active: Ref<boolean>,
  handler: (e: KeyboardEvent) => void
) {
  function onKeydown(e: KeyboardEvent) {
    if (e.key === 'Escape' || e.key === 'Esc') {
      handler(e)
    }
  }

  watch(
    active,
    (a) => {
      if (a) {
        document.addEventListener('keydown', onKeydown)
      } else {
        document.removeEventListener('keydown', onKeydown)
      }
    },
    { immediate: true }
  )

  onMounted(() => {
    if (active.value) {
      document.addEventListener('keydown', onKeydown)
    }
  })

  onBeforeUnmount(() => {
    document.removeEventListener('keydown', onKeydown)
  })
}
