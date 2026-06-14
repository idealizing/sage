<script setup lang="ts">
import { ref, onBeforeUnmount } from 'vue'
import type { KnowledgeBase } from '@/features/knowledge/store'

const props = defineProps<{
  kb: KnowledgeBase
}>()

const emit = defineEmits<{
  (e: 'edit', kb: KnowledgeBase): void
  (e: 'archive', kb: KnowledgeBase): void
  (e: 'unarchive', kb: KnowledgeBase): void
  (e: 'delete', kb: KnowledgeBase): void
}>()

// Phase 1 #1: 卡片/表格通用的 ⋯ 菜单。点击空白处或 Esc 关闭,点项后自动关闭。
// 管理员权限不在这里做门控 — store.updateKnowledgeBase / deleteKnowledgeBase
// 会由后端 403 兜底;前端只决定显示哪些项,角色判定交由后端。
const open = ref(false)
const root = ref<HTMLElement>()

function toggle() { open.value = !open.value }
function close() { open.value = false }

function fire(name: 'edit' | 'archive' | 'unarchive' | 'delete') {
  // TS narrows a multi-overload ``emit`` to its last signature; dispatch by
  // an explicit switch so each call site is type-checked against the right
  // overload.
  switch (name) {
    case 'edit': emit('edit', props.kb); break
    case 'archive': emit('archive', props.kb); break
    case 'unarchive': emit('unarchive', props.kb); break
    case 'delete': emit('delete', props.kb); break
  }
  close()
}

function onDocClick(e: MouseEvent) {
  if (!root.value) return
  if (!root.value.contains(e.target as Node)) close()
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') close()
}
document.addEventListener('click', onDocClick)
document.addEventListener('keydown', onKey)
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onKey)
})
</script>

<template>
  <div ref="root" class="kb-action-menu" @click.stop>
    <button class="menu-trigger" :class="{ open }" @click="toggle" :aria-expanded="open">
      ⋯
    </button>
    <ul v-if="open" class="menu-list" role="menu">
      <li role="menuitem" @click="fire('edit')">编辑</li>
      <li v-if="kb.status === 'active'" role="menuitem" class="menu-warn"
          @click="fire('archive')">归档</li>
      <li v-else role="menuitem"
          @click="fire('unarchive')">取消归档</li>
      <li role="menuitem" class="menu-danger"
          @click="fire('delete')">删除</li>
    </ul>
  </div>
</template>

<style lang="scss" scoped>
.kb-action-menu { position: relative; display: inline-block; }
.menu-trigger {
  width: 28px; height: 28px; border-radius: var(--radius-sm);
  background: transparent; border: 1px solid transparent;
  color: var(--sage-text-secondary); cursor: pointer; font-size: 16px;
  line-height: 1; padding: 0;
  &:hover, &.open { background: var(--sage-surface-hover); border-color: var(--sage-surface-active); }
}
.menu-list {
  position: absolute; right: 0; top: 32px; min-width: 140px;
  list-style: none; margin: 0; padding: 4px;
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.22);
  z-index: 20;
  li {
    padding: 6px 10px; font-size: var(--text-sm); cursor: pointer;
    border-radius: var(--radius-sm); color: var(--sage-text-primary);
    &:hover { background: var(--sage-surface-hover); }
    &.menu-warn { color: #f59e0b; }
    &.menu-danger { color: var(--sage-error); }
  }
}
</style>
