<script setup lang="ts">
import { onMounted, watch, inject } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useChatStore } from '@/features/chat/store'
import { useAuthStore } from '@/features/auth/store'
import { useWorkspaceStore } from '@/features/workspace/store'

defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: [] }>()

const router = useRouter()
const route = useRoute()
const chatStore = useChatStore()
const authStore = useAuthStore()
const workspace = useWorkspaceStore()
const modalRef = inject<any>('modal')
const toastRef = inject<any>('toast')

const navItems = [
  { path: '/agents', label: 'Agent 管理' },
  { path: '/knowledge', label: '知识库' },
  { path: '/memory', label: '记忆' },
]

function isActiveNav(path: string) {
  // For top-level paths that have nested children, also highlight
  // the parent on /parent/... routes.
  if (path === '/agents' && route.path.startsWith('/agents')) return true
  return route.path === path
}

function navigateTo(path: string) {
  router.push(path)
  emit('close')
}

onMounted(() => {
  if (authStore.isAuthenticated && workspace.currentWorkspace) {
    chatStore.fetchSessions(workspace.currentWorkspace.id)
  }
})

// 页面加载时 fetchUser 是异步的，mounted 时 user 可能还没加载完
// 等 isAuthenticated 变为 true 时再拉一次会话列表
watch(() => authStore.isAuthenticated, (val) => {
  if (val && workspace.currentWorkspace) {
    chatStore.fetchSessions(workspace.currentWorkspace.id)
  }
})

async function handleNewSession() {
  chatStore.newSession()
  router.push('/')
  toastRef?.value?.success('新会话已创建')
}

async function handleSelectSession(id: string) {
  if (!workspace.currentWorkspace) return
  await chatStore.selectSession(id, workspace.currentWorkspace.id)
  if (route.path !== '/') router.push('/')
  emit('close')
}

async function handleDeleteSession(id: string, event: Event) {
  event.stopPropagation()
  if (!workspace.currentWorkspace) return
  const confirmed = await modalRef?.value?.confirm('确定要删除这个会话吗？', '删除会话')
  if (confirmed) {
    await chatStore.deleteSession(id, workspace.currentWorkspace.id)
    toastRef?.value?.success('已删除')
  }
}

async function handleRenameSession(_id: string, _currentTitle: string, event: Event) {
  event.stopPropagation()
  toastRef?.value?.info('后端暂不支持重命名')
}
</script>

<template>
  <aside class="sage-sidebar" :class="{ 'sidebar-open': open }">
    <div class="sidebar-header">
      <button class="new-session-btn" @click="handleNewSession">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 4v16m8-8H4"/></svg>
        新会话
      </button>
    </div>

    <!-- 导航区域 -->
    <nav class="sidebar-nav">
      <button
        v-for="item in navItems"
        :key="item.path"
        class="nav-item"
        :class="{ 'nav-active': isActiveNav(item.path) }"
        @click="navigateTo(item.path)"
      >
        {{ item.label }}
      </button>
    </nav>

    <div class="sidebar-divider" />

    <div class="sidebar-sessions">
      <div v-for="session in chatStore.sessions" :key="session.id" class="session-item" :class="{ active: chatStore.currentSessionId === session.id }" @click="handleSelectSession(session.id)">
        <div class="session-info">
          <span class="session-title">{{ session.title || '新会话' }}</span>
          <span class="session-time">{{ new Date(session.updatedAt).toLocaleDateString() }}</span>
        </div>
        <div class="session-actions">
          <button class="session-action" title="重命名" @click="handleRenameSession(session.id, session.title, $event)">重命名</button>
          <button class="session-action delete" title="删除" @click="handleDeleteSession(session.id, $event)">删除</button>
        </div>
      </div>
      <div v-if="chatStore.sessions.length === 0" class="sidebar-empty">暂无会话</div>
    </div>
  </aside>
</template>

<style lang="scss" scoped>
.sage-sidebar {
  width: var(--sidebar-width); background: var(--sage-surface);
  border-right: 1px solid var(--sage-surface-active);
  display: flex; flex-direction: column;
  transition: transform var(--transition-base); overflow: hidden;
  @media (max-width: 768px) {
    position: fixed; top: var(--header-height); left: 0; bottom: 0; z-index: 100;
    transform: translateX(-100%);
    &.sidebar-open { transform: translateX(0); }
  }
}
.sidebar-header { padding: var(--space-md); border-bottom: 1px solid var(--sage-surface-active); }
.new-session-btn {
  width: 100%; display: flex; align-items: center; justify-content: center;
  gap: var(--space-sm); padding: var(--space-sm) var(--space-md);
  background: var(--sage-surface-active); border-radius: var(--radius-md);
  color: var(--sage-text-primary); font-size: var(--text-sm); font-weight: var(--font-medium);
  transition: background var(--transition-fast);
  &:hover { background: var(--sage-surface-hover); }
}

// 导航区域
.sidebar-nav {
  display: flex; flex-direction: column; gap: 2px;
  padding: var(--space-sm);
}
.nav-item {
  display: flex; align-items: center;
  padding: var(--space-sm) var(--space-md); border-radius: var(--radius-md);
  color: var(--sage-text-secondary); font-size: var(--text-sm);
  cursor: pointer; transition: all var(--transition-fast);
  &:hover { background: var(--sage-surface-hover); color: var(--sage-text-primary); }
  &.nav-active { background: var(--sage-surface-active); color: var(--sage-accent-light); font-weight: var(--font-medium); }
}

.sidebar-divider {
  height: 1px; background: var(--sage-surface-active);
  margin: var(--space-xs) var(--space-md);
}

.sidebar-sessions { flex: 1; overflow-y: auto; padding: var(--space-sm); }
.session-item {
  display: flex; align-items: center; gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md); border-radius: var(--radius-md);
  cursor: pointer; transition: background var(--transition-fast);
  &:hover { background: var(--sage-surface-hover); .session-actions { opacity: 1; } }
  &.active { background: var(--sage-surface-active); }
}
.session-info { flex: 1; min-width: 0; }
.session-title {
  display: block; font-size: var(--text-sm); color: var(--sage-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.session-time { font-size: var(--text-xs); color: var(--sage-text-muted); }
.session-actions { opacity: 0; display: flex; gap: 2px; transition: opacity var(--transition-fast); flex-shrink: 0; }
.session-action {
  padding: 2px; font-size: 12px; border-radius: 4px; cursor: pointer;
  &:hover { background: var(--sage-surface-hover); }
  &.delete:hover { background: rgba(239, 68, 68, 0.1); }
}
.sidebar-empty { text-align: center; color: var(--sage-text-muted); font-size: var(--text-sm); padding: var(--space-xl); }
</style>