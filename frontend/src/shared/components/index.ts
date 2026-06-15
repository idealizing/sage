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
export { default as Avatar } from './Avatar.vue'
export { default as Badge } from './Badge.vue'
export { default as Breadcrumb } from './Breadcrumb.vue'
export { default as Button } from './Button.vue'
export type { ButtonVariant, ButtonSize } from './Button.vue'
export { default as Card } from './Card.vue'
export { default as Checkbox } from './Checkbox.vue'
export { default as Divider } from './Divider.vue'
export { default as Drawer } from './Drawer.vue'
export { default as DropdownMenu } from './DropdownMenu.vue'
export type { DropdownItem } from './DropdownMenu.vue'
export { default as EmptyState } from './EmptyState.vue'
export { default as IconButton } from './IconButton.vue'
export { default as Input } from './Input.vue'
export { default as KbPicker } from './KbPicker.vue'
export type { KbItem } from './KbPicker.vue'
export { default as LoadingDots } from './LoadingDots.vue'
export { default as Modal } from './Modal.vue'
export { default as Overlay } from './Overlay.vue'
export { default as Pagination } from './Pagination.vue'
export { default as RadioGroup } from './RadioGroup.vue'
export type { RadioOption } from './RadioGroup.vue'
export { default as Select } from './Select.vue'
export type { SelectOption } from './Select.vue'
export { default as Skeleton } from './Skeleton.vue'
export { default as Spinner } from './Spinner.vue'
export { default as StatusPill } from './StatusPill.vue'
export type {
  StatusPillStatus,
  KbDocStatus,
  AgentStatus,
  McpStatus,
  GenericStatus,
} from './StatusPill.vue'
export { default as Switch } from './Switch.vue'
export { default as Tabs } from './Tabs.vue'
export type { TabItem } from './Tabs.vue'
export { default as Tag } from './Tag.vue'
export { default as Textarea } from './Textarea.vue'
export { default as Tooltip } from './Tooltip.vue'
