<script setup lang="ts">
/**
 * AppSidebar — Sage 侧边栏。
 *
 * Phase 1.5 升级:
 *  - inject 类型化(useToast / useModal)
 *  - 新会话按钮 → Button primary block
 *  - session 重命名/删除 → DropdownMenu(避免两个 button 抢 hover 命中区)
 *  - session 行 / nav 行加 role=button + tabindex + Enter/Space 键盘可达
 *  - divider 改用 Divider 原语
 *  - token 全部走 --color-*
 */
import { watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useChatStore } from '@/features/chat/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import { Button, Divider, DropdownMenu } from '@/shared/components'
import { useModal, useToast } from '@/shared/composables'

defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: [] }>()

const router = useRouter()
const route = useRoute()
const chatStore = useChatStore()
const workspace = useWorkspaceStore()
const modal = useModal()
const toast = useToast()

const navItems = [
  { path: '/agents', label: 'Agent 管理', section: '§04' },
  { path: '/knowledge', label: '知识库', section: '§02' },
  { path: '/memory', label: '记忆', section: '§03' },
]

function isActiveNav(path: string) {
  if (path === '/agents' && route.path.startsWith('/agents')) return true
  return route.path === path
}

function navigateTo(path: string) {
  router.push(path)
  emit('close')
}

// 唯一的会话刷新触发器: workspace 变化 → 拉取会话列表。
// immediate:true 覆盖首次挂载时 workspace 已就绪的场景。
watch(
  () => workspace.currentWorkspace?.id,
  (id) => {
    if (id) chatStore.fetchSessions(id)
  },
  { immediate: true }
)

function sessionKey(e: KeyboardEvent, fn: () => void) {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault()
    fn()
  }
}

async function handleNewSession() {
  const id = chatStore.newSession()
  // 把新会话 id 写进 URL,刷新后 ChatView 的 onMount 能从 ?sessionId 还原
  // (见 ChatView 的 URL 同步逻辑)。用 push 而不是 replace:这是用户显式
  // 触发的"创建"动作,值得占一条 history。
  router.push({ path: '/', query: { sessionId: id } })
  toast.success('新会话已创建')
}

async function handleSelectSession(id: string) {
  if (!workspace.currentWorkspace) return
  await chatStore.selectSession(id, workspace.currentWorkspace.id)
  // 选中已有会话也把 id 写进 URL,刷新后能还原。
  router.push({ path: '/', query: { sessionId: id } })
  emit('close')
}

async function handleDeleteSession(id: string) {
  if (!workspace.currentWorkspace) return
  const ok = await modal.confirm('确定要删除这个会话吗?', '删除会话')
  if (ok) {
    await chatStore.deleteSession(id, workspace.currentWorkspace.id)
    toast.success('已删除')
  }
}

function handleRenameSession() {
  toast.info('后端暂不支持重命名')
}

function sessionMenuItems() {
  return [
    { key: 'rename', label: '重命名' },
    { key: 'delete', label: '删除', danger: true },
  ]
}

function onSessionAction(key: string, id: string) {
  if (key === 'rename') handleRenameSession()
  if (key === 'delete') handleDeleteSession(id)
}
</script>

<template>
  <aside
    class="sage-sidebar"
    :class="{ 'sidebar-open': open }"
  >
    <div class="sidebar-header">
      <Button
        variant="primary"
        size="md"
        block
        @click="handleNewSession"
      >
        <template #iconLeft>
          <svg
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.6"
            aria-hidden="true"
          >
            <path
              d="M12 4v16m8-8H4"
              stroke-linecap="round"
            />
          </svg>
        </template>
        新会话
      </Button>
    </div>

    <nav
      class="sidebar-nav"
      aria-label="主导航"
    >
      <button
        v-for="item in navItems"
        :key="item.path"
        type="button"
        :class="['nav-item', { 'nav-item--active': isActiveNav(item.path) }]"
        :aria-current="isActiveNav(item.path) ? 'page' : undefined"
        @click="navigateTo(item.path)"
      >
        <span class="nav-item__label">{{ item.label }}</span>
      </button>
    </nav>

    <div class="sidebar-divider-wrap">
      <Divider />
    </div>

    <div
      class="sidebar-sessions"
      aria-label="会话列表"
    >
      <div
        v-for="session in chatStore.sessions"
        :key="session.id"
        :class="['session-item', { 'session-item--active': chatStore.currentSessionId === session.id }]"
        role="button"
        tabindex="0"
        :aria-current="chatStore.currentSessionId === session.id ? 'true' : undefined"
        @click="handleSelectSession(session.id)"
        @keydown="(e) => sessionKey(e, () => handleSelectSession(session.id))"
      >
        <div class="session-info">
          <span class="session-title">{{ session.title || '新会话' }}</span>
          <span class="session-time">{{ new Date(session.updatedAt).toLocaleDateString() }}</span>
        </div>
        <span @click.stop>
          <DropdownMenu
            :items="sessionMenuItems()"
            placement="bottom-end"
            @select="(k) => onSessionAction(k, session.id)"
          >
            <template #trigger>
              <button
                type="button"
                class="session-menu-btn"
                aria-label="会话操作"
              >
                <svg
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="currentColor"
                  aria-hidden="true"
                >
                  <circle
                    cx="5"
                    cy="12"
                    r="1.6"
                  />
                  <circle
                    cx="12"
                    cy="12"
                    r="1.6"
                  />
                  <circle
                    cx="19"
                    cy="12"
                    r="1.6"
                  />
                </svg>
              </button>
            </template>
          </DropdownMenu>
        </span>
      </div>
      <div
        v-if="chatStore.sessions.length === 0"
        class="sidebar-empty"
      >
        暂无会话
      </div>
    </div>
  </aside>
</template>

<style lang="scss" scoped>
.sage-sidebar {
  width: var(--sidebar-width);
  background: var(--color-bg-surface);
  border-right: 1px solid var(--color-hairline);
  display: flex;
  flex-direction: column;
  transition: transform var(--transition-base);
  overflow: hidden;
  position: relative;
  z-index: var(--z-sidebar);

  @media (max-width: 768px) {
    position: fixed;
    top: var(--header-height);
    left: 0;
    bottom: 0;
    z-index: var(--z-sidebar);
    transform: translateX(-100%);
    &.sidebar-open {
      transform: translateX(0);
    }
  }
}

.sidebar-header {
  padding: var(--space-md);
}

.sidebar-nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--space-sm);
}

.nav-item {
  appearance: none;
  background: transparent;
  border: none;
  display: flex;
  align-items: center;
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-xs);
  color: var(--color-text-secondary);
  font-family: var(--font-body);
  font-size: var(--text-sm);
  font-weight: var(--font-medium);
  letter-spacing: var(--tracking-normal);
  cursor: pointer;
  text-align: left;
  transition: background var(--transition-fast), color var(--transition-fast);

  &:hover {
    background: var(--color-bg-hover);
    color: var(--color-text-primary);
  }

  &--active {
    background: var(--color-bg-active);
    color: var(--color-accent);
  }
}

.sidebar-divider-wrap {
  padding: 0 var(--space-md);
}

.sidebar-sessions {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-sm);
}

.session-item {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-xs);
  cursor: pointer;
  transition: background var(--transition-fast);

  &:hover {
    background: var(--color-bg-hover);
  }

  &--active {
    background: var(--color-bg-active);
  }

  &:focus-visible {
    outline: none;
    box-shadow: var(--ring-focus);
  }
}

.session-info {
  flex: 1;
  min-width: 0;
}

.session-title {
  display: block;
  font-size: var(--text-sm);
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-time {
  display: block;
  font-family: var(--font-mono);
  font-feature-settings: 'tnum' 1;
  font-size: var(--text-2xs);
  color: var(--color-text-muted);
  margin-top: 2px;
}

.session-menu-btn {
  appearance: none;
  background: transparent;
  border: 1px solid transparent;
  color: var(--color-text-tertiary);
  width: 24px;
  height: 24px;
  border-radius: var(--radius-xs);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex: 0 0 auto;
  transition: background var(--transition-fast), color var(--transition-fast);

  &:hover {
    background: var(--color-bg-active);
    color: var(--color-text-primary);
  }
}

.sidebar-empty {
  text-align: center;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  padding: var(--space-xl);
}
</style>
