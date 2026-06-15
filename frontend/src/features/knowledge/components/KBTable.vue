<script setup lang="ts">
/**
 * KBTable — 知识库列表的表格视图。
 *
 * Phase 5 改造:
 *  - 8 色 status-pill / role-pill → 统一 statusLabel / roleLabel + token
 *  - KBActionMenu 替换为 DropdownMenu + IconButton
 *  - humanSize 走 shared/utils/format
 *  - roleLabel 走 shared/utils/labels(后续可扩)
 */
import { useRouter } from 'vue-router'
import { computed } from 'vue'
import type { KnowledgeBase } from '@/features/knowledge/store'
import { humanBytes } from '@/shared/utils/format'
import { IconButton, DropdownMenu } from '@/shared/components'
import type { DropdownItem } from '@/shared/components'

const props = defineProps<{
  kbs: KnowledgeBase[]
}>()

const emit = defineEmits<{
  edit: [kb: KnowledgeBase]
  archive: [kb: KnowledgeBase]
  unarchive: [kb: KnowledgeBase]
  delete: [kb: KnowledgeBase]
}>()

const router = useRouter()

function open(kb: KnowledgeBase) {
  router.push(`/knowledge/${kb.id}`)
}

function statusLabel(s: string): string {
  return s === 'archived' ? '已归档' : '活跃'
}

function roleLabel(role: string): string {
  return ({ owner: '所有者', editor: '编辑者', viewer: '查看者' } as Record<string, string>)[role] || role
}

function fmtDate(s?: string): string {
  if (!s) return '—'
  return s.length >= 10 ? s.slice(0, 10) : s
}

function menuItems(kb: KnowledgeBase): DropdownItem[] {
  return [
    { key: 'edit', label: '编辑' },
    {
      key: 'archive',
      label: '归档',
      disabled: kb.status !== 'active',
    },
    {
      key: 'unarchive',
      label: '取消归档',
      disabled: kb.status !== 'archived',
    },
    { key: 'delete', label: '删除', danger: true },
  ]
}

function onMenuSelect(kb: KnowledgeBase, key: string) {
  switch (key) {
    case 'edit': emit('edit', kb); break
    case 'archive': emit('archive', kb); break
    case 'unarchive': emit('unarchive', kb); break
    case 'delete': emit('delete', kb); break
  }
}

const rows = computed(() => props.kbs)
</script>

<template>
  <div class="kb-table-wrap">
    <table class="kb-table">
      <thead>
        <tr>
          <th class="col-name">
            名称
          </th>
          <th class="col-status">
            状态
          </th>
          <th class="col-num">
            文档
          </th>
          <th class="col-num">
            分块
          </th>
          <th class="col-num">
            处理中
          </th>
          <th class="col-num">
            失败
          </th>
          <th class="col-num">
            关联 Agent
          </th>
          <th class="col-size">
            总大小
          </th>
          <th class="col-role">
            我的角色
          </th>
          <th class="col-time">
            更新
          </th>
          <th class="col-actions">
            操作
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="kb in rows"
          :key="kb.id"
          class="kb-row"
          @click="open(kb)"
        >
          <td class="col-name">
            <div class="name-cell">
              <span class="name">{{ kb.name }}</span>
              <span
                v-if="kb.description"
                class="desc"
                :title="kb.description"
              >{{ kb.description }}</span>
            </div>
          </td>
          <td class="col-status">
            <span
              class="status-pill"
              :class="`status-pill--${kb.status}`"
            >{{ statusLabel(kb.status) }}</span>
          </td>
          <td class="col-num numeric">
            {{ kb.document_count ?? 0 }}
          </td>
          <td class="col-num numeric">
            {{ kb.chunk_count ?? 0 }}
          </td>
          <td class="col-num">
            <span
              v-if="kb.processing_document_count"
              class="num-warn numeric"
            >{{ kb.processing_document_count }}</span>
            <span
              v-else
              class="numeric"
            >0</span>
          </td>
          <td class="col-num">
            <span
              v-if="kb.failed_document_count"
              class="num-err numeric"
            >{{ kb.failed_document_count }}</span>
            <span
              v-else
              class="numeric"
            >0</span>
          </td>
          <td class="col-num numeric">
            {{ kb.agent_count ?? 0 }}
          </td>
          <td class="col-size">
            {{ humanBytes(kb.total_size_bytes) }}
          </td>
          <td class="col-role">
            <span
              class="role-pill"
              :class="`role-pill--${kb.role}`"
            >{{ roleLabel(kb.role) }}</span>
          </td>
          <td class="col-time numeric">
            {{ fmtDate(kb.updated_at || kb.created_at) }}
          </td>
          <td
            class="col-actions"
            @click.stop
          >
            <DropdownMenu
              :items="menuItems(kb)"
              placement="bottom-end"
              @select="(k) => onMenuSelect(kb, k)"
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
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  overflow: hidden;
  th, td {
    padding: 10px var(--space-md);
    text-align: left;
    font-size: var(--text-sm);
    border-bottom: 1px solid var(--color-hairline);
  }
  th {
    background: var(--color-bg-hover);
    color: var(--color-text-tertiary);
    font-weight: var(--font-medium);
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    white-space: nowrap;
  }
  tbody tr {
    transition: background var(--transition-fast);
    cursor: pointer;
    &:hover { background: var(--color-bg-hover); }
    &:last-child td { border-bottom: none; }
  }
}
.col-name { min-width: 220px; max-width: 320px; }
.col-status { width: 80px; }
.col-num { width: 70px; text-align: right; }
.col-size { width: 90px; color: var(--color-text-tertiary); }
.col-role { width: 100px; }
.col-time { width: 110px; color: var(--color-text-tertiary); font-size: var(--text-xs); }
.col-actions { width: 56px; text-align: right; }

.name-cell { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.name { color: var(--color-text-primary); font-weight: var(--font-medium); }
.desc {
  color: var(--color-text-tertiary);
  font-size: var(--text-xs);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}

.status-pill {
  display: inline-flex; align-items: center;
  padding: 2px 8px; border-radius: var(--radius-full);
  font-size: var(--text-xs); font-weight: var(--font-medium);
  background: var(--color-bg-active);
  color: var(--color-text-secondary);
  &--active {
    background: var(--color-status-success-bg);
    color: var(--color-status-success-fg);
  }
  &--archived {
    background: var(--color-bg-active);
    color: var(--color-text-tertiary);
  }
}
.num-warn { color: var(--color-status-warning-fg); font-weight: var(--font-semibold); }
.num-err { color: var(--color-status-error-fg); font-weight: var(--font-semibold); }

.role-pill {
  display: inline-flex; align-items: center;
  padding: 1px 6px; border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  background: var(--color-bg-active);
  color: var(--color-text-secondary);
  &--owner { color: var(--color-status-warning-fg); }
  &--editor { color: var(--color-status-info-fg); }
}
</style>
