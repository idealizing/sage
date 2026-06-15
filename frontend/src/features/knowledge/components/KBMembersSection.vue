<script setup lang="ts">
/**
 * KBMembersSection — KB 成员管理(列表 + 邀请 + 改角色 + 移除)。
 *
 * Phase 5 改造:
 *  - inject<any>('modal'|'toast') → useModal / useToast
 *  - role select 走 Select 原语
 *  - 邀请表单 Input + Select + Button
 *  - 移除按钮 Button variant=danger-ghost
 *  - roleLabel 集中(后续 Phase 6 复用)
 *  - getApiErrorMessage 统一错误归一
 *  - 自实现 .muted / .role-pill / .empty → token
 */
import { ref, onMounted } from 'vue'
import {
  fetchKBMembers,
  fetchInviteKBMember,
  fetchUpdateKBMember,
  fetchRemoveKBMember,
  type KBMember,
} from '@/features/knowledge/api'
import { Button, Input, Select, EmptyState } from '@/shared/components'
import type { SelectOption } from '@/shared/components'
import { fmtDate } from '@/shared/utils/format'
import { useModal, useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const props = defineProps<{
  kbId: string
  canManage: boolean
}>()

const members = ref<KBMember[]>([])
const loading = ref(false)
const inviteUsername = ref('')
const inviteRole = ref<'viewer' | 'editor' | 'owner'>('viewer')

const modal = useModal()
const toast = useToast()

const ROLE_OPTIONS: SelectOption[] = [
  { value: 'viewer', label: '查看者' },
  { value: 'editor', label: '编辑者' },
  { value: 'owner', label: '所有者' },
]

async function refresh() {
  loading.value = true
  try {
    members.value = await fetchKBMembers(props.kbId)
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '成员加载失败'))
  } finally {
    loading.value = false
  }
}

onMounted(refresh)

async function invite() {
  if (!inviteUsername.value.trim()) return
  try {
    await fetchInviteKBMember(props.kbId, inviteUsername.value.trim(), inviteRole.value)
    toast.success('已邀请')
    inviteUsername.value = ''
    await refresh()
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '邀请失败'))
  }
}

async function changeRole(m: KBMember, role: string | number) {
  try {
    await fetchUpdateKBMember(props.kbId, m.user_id, String(role))
    toast.success('已更新')
    await refresh()
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '更新失败'))
  }
}

async function remove(m: KBMember) {
  const ok = await modal.confirm(
    `确定从该知识库移除「${m.display_name || m.username}」?`,
    '移除成员',
    { okLabel: '移除', danger: true }
  )
  if (!ok) return
  try {
    await fetchRemoveKBMember(props.kbId, m.user_id)
    toast.success('已移除')
    await refresh()
  } catch (e: unknown) {
    toast.error(getApiErrorMessage(e, '移除失败'))
  }
}

function roleLabel(r: string): string {
  return ({ owner: '所有者', editor: '编辑者', viewer: '查看者' } as Record<string, string>)[r] || r
}
</script>

<template>
  <div class="members-section">
    <table
      v-if="members.length"
      class="members-table"
    >
      <thead>
        <tr>
          <th>成员</th>
          <th>用户名</th>
          <th>角色</th>
          <th>加入时间</th>
          <th
            v-if="canManage"
            class="col-actions"
          >
            操作
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="m in members"
          :key="m.user_id"
        >
          <td>{{ m.display_name || m.username }}</td>
          <td class="members-table__muted">
            @{{ m.username }}
          </td>
          <td>
            <Select
              v-if="canManage"
              :model-value="m.role"
              :options="ROLE_OPTIONS"
              size="sm"
              @update:model-value="(v) => changeRole(m, v)"
            />
            <span
              v-else
              class="role-pill"
            >{{ roleLabel(m.role) }}</span>
          </td>
          <td class="members-table__muted numeric">
            {{ fmtDate(m.created_at) }}
          </td>
          <td
            v-if="canManage"
            class="col-actions"
          >
            <Button
              variant="danger-ghost"
              size="sm"
              @click="remove(m)"
            >
              移除
            </Button>
          </td>
        </tr>
      </tbody>
    </table>

    <EmptyState
      v-else-if="!loading"
      title="该知识库还没有成员"
      description="通过下方表单邀请协作者"
    />

    <form
      v-if="canManage"
      class="invite-form"
      @submit.prevent="invite"
    >
      <Input
        v-model="inviteUsername"
        type="text"
        placeholder="用户名"
        class="invite-form__username"
      />
      <Select
        v-model="inviteRole"
        :options="ROLE_OPTIONS"
        size="md"
        class="invite-form__role"
      />
      <Button
        type="submit"
        variant="primary"
        size="md"
        :disabled="!inviteUsername.trim()"
      >
        邀请
      </Button>
    </form>
  </div>
</template>

<style lang="scss" scoped>
.members-section { display: flex; flex-direction: column; gap: var(--space-md); }
.members-table {
  width: 100%; border-collapse: collapse;
  background: var(--color-bg-surface);
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md); overflow: hidden;
  th, td { padding: 8px var(--space-md); text-align: left; font-size: var(--text-sm); }
  th {
    background: var(--color-bg-hover);
    color: var(--color-text-tertiary);
    font-size: var(--text-xs);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
  tbody tr { border-top: 1px solid var(--color-hairline); }
  &__muted { color: var(--color-text-tertiary); font-size: var(--text-xs); }
  .col-actions { text-align: right; width: 100px; }
}
.role-pill {
  display: inline-flex; padding: 1px 6px; border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  background: var(--color-bg-active);
  color: var(--color-text-secondary);
}

.invite-form {
  display: flex; gap: var(--space-sm);
  &__username { flex: 1; }
  &__role { width: 110px; flex: 0 0 auto; }
}
</style>
