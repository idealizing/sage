<script setup lang="ts">
import { useRouter } from 'vue-router'
import type { KnowledgeBase } from '@/features/knowledge/store'
import KBActionMenu from './KBActionMenu.vue'

const props = defineProps<{
  kbs: KnowledgeBase[]
}>()

const emit = defineEmits<{
  (e: 'edit', kb: KnowledgeBase): void
  (e: 'archive', kb: KnowledgeBase): void
  (e: 'unarchive', kb: KnowledgeBase): void
  (e: 'delete', kb: KnowledgeBase): void
}>()

const router = useRouter()

function open(kb: KnowledgeBase) {
  router.push(`/knowledge/${kb.id}`)
}

function statusLabel(s: string): string {
  return s === 'archived' ? '已归档' : '活跃'
}

function humanSize(bytes?: number): string {
  if (!bytes) return '-'
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  return `${(bytes / 1024 / 1024 / 1024).toFixed(2)} GB`
}

function roleLabel(role: string): string {
  return ({ owner: '所有者', editor: '编辑者', viewer: '查看者' } as Record<string, string>)[role] || role
}
</script>

<template>
  <div class="kb-table-wrap">
    <table class="kb-table">
      <thead>
        <tr>
          <th class="col-name">名称</th>
          <th class="col-status">状态</th>
          <th class="col-num">文档</th>
          <th class="col-num">分块</th>
          <th class="col-num">处理中</th>
          <th class="col-num">失败</th>
          <th class="col-num">关联 Agent</th>
          <th class="col-size">总大小</th>
          <th class="col-role">我的角色</th>
          <th class="col-time">更新</th>
          <th class="col-actions">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="kb in props.kbs" :key="kb.id" @click="open(kb)" class="kb-row">
          <td class="col-name">
            <div class="name-cell">
              <span class="name">{{ kb.name }}</span>
              <span v-if="kb.description" class="desc" :title="kb.description">{{ kb.description }}</span>
            </div>
          </td>
          <td class="col-status">
            <span class="status-pill" :class="`status-${kb.status}`">{{ statusLabel(kb.status) }}</span>
          </td>
          <td class="col-num">{{ kb.document_count ?? 0 }}</td>
          <td class="col-num">{{ kb.chunk_count ?? 0 }}</td>
          <td class="col-num">
            <span v-if="kb.processing_document_count" class="num-warn">
              {{ kb.processing_document_count }}
            </span>
            <span v-else>0</span>
          </td>
          <td class="col-num">
            <span v-if="kb.failed_document_count" class="num-err">
              {{ kb.failed_document_count }}
            </span>
            <span v-else>0</span>
          </td>
          <td class="col-num">{{ kb.agent_count ?? 0 }}</td>
          <td class="col-size">{{ humanSize(kb.total_size_bytes) }}</td>
          <td class="col-role">
            <span class="role-pill" :class="`role-${kb.role}`">{{ roleLabel(kb.role) }}</span>
          </td>
          <td class="col-time">{{ new Date(kb.updated_at || kb.created_at).toLocaleDateString() }}</td>
          <td class="col-actions" @click.stop>
            <KBActionMenu
              :kb="kb"
              @edit="(k: KnowledgeBase) => emit('edit', k)"
              @archive="(k: KnowledgeBase) => emit('archive', k)"
              @unarchive="(k: KnowledgeBase) => emit('unarchive', k)"
              @delete="(k: KnowledgeBase) => emit('delete', k)"
            />
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style lang="scss" scoped>
.kb-table-wrap { width: 100%; overflow-x: auto; }
.kb-table {
  width: 100%; border-collapse: collapse;
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md);
  overflow: hidden;
  th, td {
    padding: 10px var(--space-md);
    text-align: left;
    font-size: var(--text-sm);
    border-bottom: 1px solid var(--sage-surface-active);
  }
  th {
    background: var(--sage-surface-hover);
    color: var(--sage-text-tertiary);
    font-weight: var(--font-medium);
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    white-space: nowrap;
  }
  tbody tr {
    transition: background var(--transition-fast);
    cursor: pointer;
    &:hover { background: var(--sage-surface-hover); }
    &:last-child td { border-bottom: none; }
  }
}
.col-name { min-width: 220px; max-width: 320px; }
.col-status { width: 80px; }
.col-num { width: 70px; text-align: right; font-variant-numeric: tabular-nums; }
.col-size { width: 80px; color: var(--sage-text-tertiary); }
.col-role { width: 100px; }
.col-time { width: 110px; color: var(--sage-text-tertiary); font-size: var(--text-xs); }
.col-actions { width: 56px; text-align: right; }

.name-cell { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.name { color: var(--sage-text-primary); font-weight: var(--font-medium); }
.desc {
  color: var(--sage-text-tertiary);
  font-size: var(--text-xs);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.status-pill {
  display: inline-flex; align-items: center;
  padding: 2px 8px; border-radius: var(--radius-full);
  font-size: var(--text-xs); font-weight: var(--font-medium);
  &.status-active { background: rgba(34, 197, 94, 0.15); color: #22c55e; }
  &.status-archived { background: var(--sage-surface-active); color: var(--sage-text-tertiary); }
}
.num-warn { color: #f59e0b; font-weight: var(--font-semibold); }
.num-err { color: var(--sage-error); font-weight: var(--font-semibold); }

.role-pill {
  display: inline-flex; align-items: center;
  padding: 1px 6px; border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  background: var(--sage-surface-active); color: var(--sage-text-secondary);
  &.role-owner { color: #f59e0b; }
  &.role-editor { color: #3b82f6; }
}
</style>
