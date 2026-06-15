<script setup lang="ts">
/**
 * DropdownMenu — Sage 通用下拉菜单。
 *
 * 行为:
 *  - trigger slot 包一个触发器(通常是 Button/IconButton)
 *  - 点击 trigger 切换 open
 *  - open=true: popover 渲染,使用 Teleport to body,定位在 trigger 下方
 *  - useClickOutside + useEscape 关闭
 *  - 选中项触发 select(key)
 *
 * 用法:
 *   <DropdownMenu :items="[{key:'rename',label:'重命名'},{key:'delete',label:'删除',danger:true}]" @select="onAction">
 *     <template #trigger>
 *       <IconButton label="更多">…</IconButton>
 *     </template>
 *   </DropdownMenu>
 */
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useClickOutside } from '@/shared/composables/useClickOutside'
import { useEscape } from '@/shared/composables/useEscape'

export interface DropdownItem {
  key: string
  label: string
  icon?: string
  danger?: boolean
  disabled?: boolean
  divider?: boolean
}

const props = withDefaults(
  defineProps<{
    items: DropdownItem[]
    placement?: 'bottom-start' | 'bottom-end' | 'top-start' | 'top-end'
  }>(),
  {
    placement: 'bottom-end',
  }
)

const emit = defineEmits<{
  select: [key: string]
  openChange: [open: boolean]
}>()

const open = ref(false)
const triggerEl = ref<HTMLElement | null>(null)
const popoverEl = ref<HTMLElement | null>(null)

const popoverStyle = ref<Record<string, string>>({})

function updatePosition() {
  if (!triggerEl.value) return
  const rect = triggerEl.value.getBoundingClientRect()
  const placement = props.placement
  if (placement === 'bottom-start') {
    popoverStyle.value = {
      top: `${rect.bottom + 4}px`,
      left: `${rect.left}px`,
    }
  } else if (placement === 'bottom-end') {
    popoverStyle.value = {
      top: `${rect.bottom + 4}px`,
      right: `${window.innerWidth - rect.right}px`,
    }
  } else if (placement === 'top-start') {
    popoverStyle.value = {
      bottom: `${window.innerHeight - rect.top + 4}px`,
      left: `${rect.left}px`,
    }
  } else {
    popoverStyle.value = {
      bottom: `${window.innerHeight - rect.top + 4}px`,
      right: `${window.innerWidth - rect.right}px`,
    }
  }
}

async function toggle() {
  open.value = !open.value
  emit('openChange', open.value)
  if (open.value) {
    await nextTick()
    updatePosition()
  }
}

function close() {
  if (!open.value) return
  open.value = false
  emit('openChange', false)
}

function selectItem(item: DropdownItem) {
  if (item.disabled) return
  emit('select', item.key)
  close()
}

// 整个 dropdown 容器 ref 用来做 click-outside。
// 用 popoverEl 做 root——popover 被 Teleport 到 body 后不是 triggerEl 的子节点，
// 用 trigger 当 ignore，确保点 trigger 本身不关。
const rootEl = computed<HTMLElement | null>(() => popoverEl.value ?? triggerEl.value)
useClickOutside(rootEl, () => close(), { ignore: triggerEl })
useEscape(open, () => close())

function onResize() {
  if (open.value) updatePosition()
}

onMounted(() => {
  window.addEventListener('resize', onResize)
  window.addEventListener('scroll', onResize, true)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  window.removeEventListener('scroll', onResize, true)
})
</script>

<template>
  <span class="sage-dropdown">
    <span
      ref="triggerEl"
      class="sage-dropdown__trigger"
      @click="toggle"
    >
      <slot name="trigger" />
    </span>
    <Teleport to="body">
      <Transition name="sage-dropdown">
        <div
          v-if="open"
          ref="popoverEl"
          :style="popoverStyle"
          class="sage-dropdown__popover"
          role="menu"
        >
          <button
            v-for="item in items"
            :key="item.key"
            type="button"
            role="menuitem"
            :class="[
              'sage-dropdown__item',
              { 'sage-dropdown__item--danger': item.danger, 'sage-dropdown__item--disabled': item.disabled },
            ]"
            :disabled="item.disabled"
            @click="selectItem(item)"
          >
            <span
              v-if="item.icon"
              class="sage-dropdown__icon"
              aria-hidden="true"
            >
              {{ item.icon }}
            </span>
            <span class="sage-dropdown__label">{{ item.label }}</span>
          </button>
          <hr
            v-if="items.some((i) => i.divider)"
            class="sage-dropdown__divider"
          >
        </div>
      </Transition>
    </Teleport>
  </span>
</template>

<style lang="scss" scoped>
.sage-dropdown {
  display: inline-block;
  position: relative;
}

.sage-dropdown__trigger {
  display: inline-flex;
}

.sage-dropdown__popover {
  position: fixed;
  z-index: 1050;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-sm);
  min-width: 160px;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.sage-dropdown__item {
  appearance: none;
  background: transparent;
  border: none;
  color: var(--color-text-primary);
  font-family: var(--font-body);
  font-size: var(--text-sm);
  line-height: var(--lh-base);
  padding: 6px 10px;
  border-radius: var(--radius-xs);
  text-align: left;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  transition: background var(--transition-fast);

  &:hover:not(:disabled) {
    background: var(--color-bg-hover);
  }

  &--danger {
    color: var(--color-status-error-fg);

    &:hover:not(:disabled) {
      background: var(--color-status-error-bg);
    }
  }

  &--disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }
}

.sage-dropdown__divider {
  border: none;
  border-top: 1px solid var(--color-hairline);
  margin: 4px 0;
}

.sage-dropdown-enter-active,
.sage-dropdown-leave-active {
  transition: opacity var(--transition-fast), transform var(--transition-fast);
}

.sage-dropdown-enter-from,
.sage-dropdown-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
