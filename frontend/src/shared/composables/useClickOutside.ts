import { onBeforeUnmount, onMounted, type Ref } from 'vue'

/**
 * useClickOutside — 当 click 发生在 ref 元素外时触发 handler。
 *
 * 用 `pointerdown` 而不是 `click`,在拖动 / 滑动场景中也能即时收起。
 * `ignore` 是触发器 ref(下拉菜单的触发按钮);点它不算 "outside"。
 *
 * 用法:
 *   const elRef = ref<HTMLElement | null>(null)
 *   useClickOutside(elRef, () => { open.value = false })
 */
export function useClickOutside(
  target: Ref<HTMLElement | null>,
  handler: (e: PointerEvent) => void,
  options: { ignore?: Ref<HTMLElement | null> } = {}
) {
  function onPointerDown(e: PointerEvent) {
    const el = target.value
    if (!el) return
    if (el.contains(e.target as Node)) return
    if (options.ignore?.value && options.ignore.value.contains(e.target as Node)) return
    handler(e)
  }

  onMounted(() => {
    document.addEventListener('pointerdown', onPointerDown, true)
  })

  onBeforeUnmount(() => {
    document.removeEventListener('pointerdown', onPointerDown, true)
  })
}
