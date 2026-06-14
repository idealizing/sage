<script setup lang="ts">
import { ref, onMounted } from 'vue'
import {
  fetchKBMembers,
  fetchInviteKBMember,
  fetchUpdateKBMember,
  fetchRemoveKBMember,
  type KBMember
} from '@/features/knowledge/api'
import { inject } from 'vue'

const props = defineProps<{
  kbId: string
  canManage: boolean   // KB role ∈ {owner, editor}
}>()

const members = ref<KBMember[]>([])
const loading = ref(false)
const inviteUsername = ref('')
const inviteRole = ref<'viewer' | 'editor' | 'owner'>('viewer')

const modalRef = inject<any>('modal')
const toastRef = inject<any>('toast')

async function refresh() {
  loading.value = true
  try {
    members.value = await fetchKBMembers(props.kbId)
  } finally {
    loading.value = false
  }
}

onMounted(refresh)

async function invite() {
  if (!inviteUsername.value.trim()) return
  try {
    await fetchInviteKBMember(props.kbId, inviteUsername.value.trim(), inviteRole.value)
    toastRef?.value?.success('已邀请')
    inviteUsername.value = ''
    await refresh()
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '邀请失败')
  }
}

async function changeRole(m: KBMember, role: string) {
  try {
    await fetchUpdateKBMember(props.kbId, m.user_id, role)
    toastRef?.value?.success('已更新')
    await refresh()
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '更新失败')
  }
}

async function remove(m: KBMember) {
  const ok = await modalRef?.value?.confirm(
    `确定从该知识库移除「${m.display_name || m.username}」?`,
    '移除成员',
    { okLabel: '移除', danger: true }
  )
  if (!ok) return
  try {
    await fetchRemoveKBMember(props.kbId, m.user_id)
    toastRef?.value?.success('已移除')
    await refresh()
  } catch (e: any) {
    toastRef?.value?.error(e?.message || '移除失败')
  }
}

function roleLabel(r: string): string {
  return ({ owner: '所有者', editor: '编辑者', viewer: '查看者' } as Record<string, string>)[r] || r
}
</script>

<template>
  <div class="members-section">
    <table v-if="members.length" class="members-table">
      <thead>
        <tr>
          <th>成员</th>
          <th>用户名</th>
          <th>角色</th>
          <th>加入时间</th>
          <th v-if="canManage" class="col-actions">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="m in members" :key="m.user_id">
          <td>{{ m.display_name || m.username }}</td>
          <td class="muted">@{{ m.username }}</td>
          <td>
            <select v-if="canManage" :value="m.role"
                    @change="(e: any) => changeRole(m, e.target.value)" class="role-select">
              <option value="viewer">查看者</option>
              <option value="editor">编辑者</option>
              <option value="owner">所有者</option>
            </select>
            <span v-else class="role-pill">{{ roleLabel(m.role) }}</span>
          </td>
          <td class="muted">{{ new Date(m.created_at).toLocaleDateString() }}</td>
          <td v-if="canManage" class="col-actions">
            <button class="row-btn danger" @click="remove(m)">移除</button>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-else-if="!loading" class="empty">
      <p>该知识库还没有成员</p>
    </div>

    <form v-if="canManage" class="invite-form" @submit.prevent="invite">
      <input v-model="inviteUsername" type="text" placeholder="用户名" class="invite-input" />
      <select v-model="inviteRole" class="invite-select">
        <option value="viewer">查看者</option>
        <option value="editor">编辑者</option>
        <option value="owner">所有者</option>
      </select>
      <button class="sage-btn-primary" type="submit" :disabled="!inviteUsername.trim()">
        邀请
      </button>
    </form>
  </div>
</template>

<style lang="scss" scoped>
.members-section { display: flex; flex-direction: column; gap: var(--space-md); }
.members-table {
  width: 100%; border-collapse: collapse;
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  border-radius: var(--radius-md); overflow: hidden;
  th, td { padding: 8px var(--space-md); text-align: left; font-size: var(--text-sm); }
  th { background: var(--sage-surface-hover); color: var(--sage-text-tertiary); font-size: var(--text-xs); text-transform: uppercase; }
  tbody tr { border-top: 1px solid var(--sage-surface-active); }
  .muted { color: var(--sage-text-tertiary); font-size: var(--text-xs); }
  .col-actions { text-align: right; width: 100px; }
}
.role-pill {
  display: inline-flex; padding: 1px 6px; border-radius: var(--radius-sm);
  font-size: var(--text-xs); background: var(--sage-surface-active); color: var(--sage-text-secondary);
}
.role-select {
  background: var(--sage-surface-hover); border: 1px solid var(--sage-surface-active);
  color: var(--sage-text-primary); font-size: var(--text-xs);
  padding: 2px 6px; border-radius: var(--radius-sm); outline: none; cursor: pointer;
}
.empty { padding: var(--space-xl); text-align: center; color: var(--sage-text-tertiary); font-size: var(--text-sm); }
.invite-form { display: flex; gap: var(--space-sm); }
.invite-input, .invite-select {
  background: var(--sage-surface);
  border: 1px solid var(--sage-surface-active);
  color: var(--sage-text-primary);
  font-size: var(--text-sm);
  padding: 6px 10px; border-radius: var(--radius-sm); outline: none;
}
.invite-input { flex: 1; }
.invite-select { width: 100px; }
.sage-btn-primary {
  padding: 6px 14px; background: var(--sage-accent); color: white;
  border: none; border-radius: var(--radius-sm); font-size: var(--text-sm); cursor: pointer;
  &:hover:not(:disabled) { background: var(--sage-accent-light); }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}
.row-btn {
  padding: 2px 8px; background: var(--sage-surface-active);
  color: var(--sage-text-secondary); border: none; border-radius: var(--radius-sm);
  font-size: var(--text-xs); cursor: pointer;
  &:hover { background: var(--sage-surface-hover); }
  &.danger { color: var(--sage-error); &:hover { background: rgba(239, 68, 68, 0.12); } }
}
</style>
