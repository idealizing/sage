<script setup lang="ts">
import { useRouter } from 'vue-router'
import type { KnowledgeBase } from '@/features/knowledge/store'
import KBActionMenu from './KBActionMenu.vue'

const props = defineProps<{
  kb: KnowledgeBase
}>()

const emit = defineEmits<{
  (e: 'edit', kb: KnowledgeBase): void
  (e: 'archive', kb: KnowledgeBase): void
  (e: 'unarchive', kb: KnowledgeBase): void
  (e: 'delete', kb: KnowledgeBase): void
}>()

const router = useRouter()

function initials(name: string): string {
  return name.slice(0, 2).toUpperCase()
}

function open() { router.push(`/knowledge/${props.kb.id}`) }
</script>

<template>
  <article
    class="kb-card"
    @click="open"
    role="button"
    tabindex="0"
    @keydown.enter="open"
  >
    <div class="kb-avatar">{{ initials(kb.name) }}</div>
    <div class="kb-body">
      <h3 class="kb-name" :title="kb.name">{{ kb.name }}</h3>
      <p v-if="kb.description" class="kb-desc" :title="kb.description">{{ kb.description }}</p>
      <p v-else class="kb-desc muted">暂无描述</p>
      <div class="kb-stats">
        <span class="stat" :class="{ archived: kb.status === 'archived' }">
          {{ kb.status === 'archived' ? '已归档' : '活跃' }}
        </span>
        <span class="stat-divider">·</span>
        <span class="stat">📄 {{ kb.document_count ?? 0 }}</span>
        <template v-if="kb.failed_document_count">
          <span class="stat-divider">·</span>
          <span class="stat err">⚠ {{ kb.failed_document_count }}</span>
        </template>
      </div>
    </div>
    <div class="kb-actions" @click.stop>
      <KBActionMenu
        :kb="kb"
        @edit="(k: KnowledgeBase) => emit('edit', k)"
        @archive="(k: KnowledgeBase) => emit('archive', k)"
        @unarchive="(k: KnowledgeBase) => emit('unarchive', k)"
        @delete="(k: KnowledgeBase) => emit('delete', k)"
      />
    </div>
    <div class="kb-arrow">›</div>
  </article>
</template>

<style lang="scss" scoped>
.kb-card {
  position: relative;
  display: flex; align-items: center; gap: var(--space-md);
  padding: var(--space-md);
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  cursor: pointer;
  transition: all var(--transition-fast);
  &:hover {
    border-color: var(--sage-accent);
    background: var(--sage-surface-hover);
    transform: translateY(-1px);
  }
  &:focus-visible { outline: 2px solid var(--sage-accent); outline-offset: 2px; }
}
.kb-avatar {
  width: 48px; height: 48px; flex-shrink: 0;
  background: linear-gradient(135deg, var(--sage-accent), var(--sage-accent-light));
  color: white;
  border-radius: var(--radius-md);
  display: flex; align-items: center; justify-content: center;
  font-weight: var(--font-bold); font-size: var(--text-base);
}
.kb-body { flex: 1; min-width: 0; }
.kb-name {
  margin: 0 0 4px; font-size: var(--text-base);
  font-weight: var(--font-semibold); color: var(--sage-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.kb-desc {
  margin: 0 0 6px; font-size: var(--text-xs); color: var(--sage-text-tertiary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  max-width: 220px;
  &.muted { color: var(--sage-text-muted); font-style: italic; }
}
.kb-stats { display: flex; align-items: center; gap: 6px; font-size: var(--text-xs); color: var(--sage-text-tertiary); }
.stat {
  &.archived { color: var(--sage-text-muted); }
  &.err { color: var(--sage-error); }
}
.stat-divider { color: var(--sage-text-muted); }
.kb-actions { position: absolute; top: 8px; right: 32px; }
.kb-arrow {
  font-size: 24px; color: var(--sage-text-muted);
  transition: transform var(--transition-fast);
}
.kb-card:hover .kb-arrow { transform: translateX(2px); color: var(--sage-accent-light); }
</style>
