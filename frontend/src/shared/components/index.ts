/**
 * Sage shared component barrel.
 *
 * 用法:
 *   import { Button, Modal, useToast } from '@/shared/components'
 *
 * 同时导出 composables 与类型,避免每个文件单独拼路径。
 */

// Components
export { default as Alert } from './Alert.vue'
export { default as Button } from './Button.vue'
export { default as Card } from './Card.vue'
export { default as Drawer } from './Drawer.vue'
export { default as EmptyState } from './EmptyState.vue'
export { default as Input } from './Input.vue'
export { default as Modal } from './Modal.vue'
export { default as Overlay } from './Overlay.vue'
export { default as Pagination } from './Pagination.vue'
export { default as Select } from './Select.vue'
export type { SelectOption } from './Select.vue'
export { default as Tabs } from './Tabs.vue'
export type { TabItem } from './Tabs.vue'
