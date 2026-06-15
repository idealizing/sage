<script setup lang="ts">
/**
 * KBCard — 知识库列表卡片。
 *
 * Phase 5 改造:
 *  - 卡片交互逻辑用 Card interactive(自带 role=button + 键盘)
 *  - 右侧 ⋯ 菜单改 DropdownMenu + IconButton,删除 KBActionMenu
 *  - 4 个 event (edit/archive/unarchive/delete) → DropdownMenu 的 select(key)
 *  - 8 色 stat err → var(--color-status-error-fg)
 *  - 内部"已归档"颜色走 token
 */
import { useRouter } from 'vue-router'
import { computed } from 'vue'
import type { KnowledgeBase } from '@/features/knowledge/store'
import { Card, IconButton, DropdownMenu } from '@/shared/components'
import type { DropdownItem } from '@/shared/components'

const props = defineProps<{
  kb: KnowledgeBase
}>()

const emit = defineEmits<{
  edit: [kb: KnowledgeBase]
  archive: [kb: KnowledgeBase]
  unarchive: [kb: KnowledgeBase]
  delete: [kb: KnowledgeBase]
}>()

const router = useRouter()

const menuItems = computed<DropdownItem[]>(() => [
  { key: 'edit', label: '编辑' },
  {
    key: 'archive',
    label: '归档',
    ...(props.kb.status === 'active' ? {} : { disabled: true }),
  },
  {
    key: 'unarchive',
    label: '取消归档',
    ...(props.kb.status === 'archived' ? {} : { disabled: true }),
  },
  { key: 'delete', label: '删除', danger: true },
])

function initials(name: string): string {
  return name.slice(0, 2).toUpperCase()
}

function open() { router.push(`/knowledge/${props.kb.id}`) }

function onMenuSelect(key: string) {
  switch (key) {
    case 'edit': emit('edit', props.kb); break
    case 'archive': emit('archive', props.kb); break
    case 'unarchive': emit('unarchive', props.kb); break
    case 'delete': emit('delete', props.kb); break
  }
}
</script>

<template>
  <Card
    interactive
    padding="md"
    class="kb-card"
    @click="open"
  >
    <div class="kb-card__inner">
      <div
        class="kb-avatar"
        aria-hidden="true"
      >
        {{ initials(kb.name) }}
      </div>
      <div class="kb-body">
        <h3
          class="kb-name"
          :title="kb.name"
        >
          {{ kb.name }}
        </h3>
        <p
          v-if="kb.description"
          class="kb-desc"
          :title="kb.description"
        >
          {{ kb.description }}
        </p>
        <p
          v-else
          class="kb-desc kb-desc--muted"
        >
          暂无描述
        </p>
        <div class="kb-stats">
          <span
            class="kb-stats__item"
            :class="{ 'kb-stats__item--archived': kb.status === 'archived' }"
          >
            {{ kb.status === 'archived' ? '已归档' : '活跃' }}
          </span>
          <span
            class="kb-stats__divider"
            aria-hidden="true"
          >·</span>
          <span class="kb-stats__item">📄 {{ kb.document_count ?? 0 }}</span>
          <template v-if="kb.failed_document_count">
            <span
              class="kb-stats__divider"
              aria-hidden="true"
            >·</span>
            <span class="kb-stats__item kb-stats__item--err">⚠ {{ kb.failed_document_count }}</span>
          </template>
        </div>
      </div>
      <div
        class="kb-actions"
        @click.stop
      >
        <DropdownMenu
          :items="menuItems"
          placement="bottom-end"
          @select="onMenuSelect"
        >
          <template #trigger>
            <IconButton
              label="知识库操作"
              variant="ghost"
              size="sm"
            >
              ⋯
            </IconButton>
          </template>
        </DropdownMenu>
      </div>
      <div
        class="kb-arrow"
        aria-hidden="true"
      >
        ›
      </div>
    </div>
  </Card>
</template>

<style lang="scss" scoped>
.kb-card :deep(.sage-card__body) {
  padding: 0;
}

.kb-card__inner {
  display: flex; align-items: center; gap: var(--space-md);
  padding: var(--space-md);
  position: relative;
}
.kb-avatar {
  width: 48px; height: 48px; flex-shrink: 0;
  background: linear-gradient(135deg, var(--color-accent-500), var(--color-accent-400));
  color: var(--color-text-on-accent);
  border-radius: var(--radius-md);
  display: flex; align-items: center; justify-content: center;
  font-family: var(--font-display);
  font-weight: var(--font-bold);
  font-size: var(--text-base);
}
.kb-body { flex: 1; min-width: 0; }
.kb-name {
  margin: 0 0 4px;
  font-size: var(--text-base);
  font-weight: var(--font-semibold);
  color: var(--color-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.kb-desc {
  margin: 0 0 6px;
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  max-width: 220px;
  &--muted { color: var(--color-text-muted); font-style: italic; }
}
.kb-stats {
  display: flex; align-items: center; gap: 6px;
  font-size: var(--text-xs);
  color: var(--color-text-tertiary);
}
.kb-stats__item {
  &--archived { color: var(--color-text-muted); }
  &--err { color: var(--color-status-error-fg); }
}
.kb-stats__divider { color: var(--color-text-muted); }
.kb-actions { position: absolute; top: 8px; right: 32px; }
.kb-arrow {
  font-size: 24px; color: var(--color-text-muted);
  transition: transform var(--transition-fast), color var(--transition-fast);
}
.kb-card:hover .kb-arrow {
  transform: translateX(2px);
  color: var(--color-accent);
}
</style>
