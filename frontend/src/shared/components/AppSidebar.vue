<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Bot,
  Brain,
  Database,
  LogOut,
  MessageSquare,
  MoreHorizontal,
  PanelLeftClose,
  Plus,
  Trash2,
} from 'lucide-vue-next'
import { useAuthStore } from '@/features/auth/store'
import { useChatStore, type Session } from '@/features/chat/store'
import { useToast } from '@/shared/composables/useToast'
import { getApiErrorMessage } from '@/shared/utils/error'
import SageMark from './SageMark.vue'

defineProps<{ open: boolean }>()
defineEmits<{ close: [] }>()

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const chat = useChatStore()
const toast = useToast()

const navigation = [
  { path: '/', label: '聊天', icon: MessageSquare },
  { path: '/knowledge', label: '知识库', icon: Database },
  { path: '/memory', label: '记忆', icon: Brain },
  { path: '/agents', label: 'Agent / MCP', icon: Bot },
]

const groupedSessions = computed(() => {
  const result: Array<{ label: string; sessions: Session[] }> = []
  const groups = new Map<string, Session[]>()
  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  for (const session of chat.sessions) {
    const difference = today - new Date(session.updatedAt).getTime()
    const label = difference < 86_400_000
      ? '今天'
      : difference < 172_800_000
        ? '昨天'
        : difference < 604_800_000
          ? '过去 7 天'
          : '更早'
    groups.set(label, [...(groups.get(label) ?? []), session])
  }
  for (const label of ['今天', '昨天', '过去 7 天', '更早']) {
    const sessions = groups.get(label)
    if (sessions?.length) result.push({ label, sessions })
  }
  return result
})

function isActive(path: string) {
  return path === '/' ? route.path === '/' : route.path.startsWith(path)
}

function createSession() {
  const id = chat.newSession()
  void router.push({ path: '/', query: { sessionId: id } })
}

async function openSession(sessionId: string) {
  try {
    await router.push({ path: '/', query: { sessionId } })
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '会话加载失败'))
  }
}

async function removeSession(sessionId: string) {
  try {
    await chat.deleteSession(sessionId)
    if (route.query.sessionId === sessionId) await router.replace('/')
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '会话删除失败'))
  }
}

async function logout() {
  await auth.logout()
  chat.reset()
  await router.replace('/login')
}

onMounted(async () => {
  try {
    await chat.loadSessions()
  } catch (error: unknown) {
    toast.error(getApiErrorMessage(error, '会话列表加载失败'))
  }
})
</script>

<template>
  <aside
    class="sidebar"
    :class="{ 'sidebar--open': open }"
    aria-label="应用侧栏"
  >
    <div class="sidebar__brand">
      <span
        class="sidebar__logo"
        aria-hidden="true"
      ><SageMark /></span>
      <span class="sidebar__brand-name">Sage</span>
      <button
        type="button"
        class="sidebar__close"
        aria-label="收起侧栏"
        @click="$emit('close')"
      >
        <PanelLeftClose
          :size="18"
          aria-hidden="true"
        />
      </button>
    </div>

    <button
      type="button"
      class="sidebar__new"
      @click="createSession"
    >
      <Plus
        :size="17"
        aria-hidden="true"
      />
      新对话
    </button>


    <nav
      class="sidebar__nav"
      aria-label="主导航"
    >
      <router-link
        v-for="item in navigation"
        :key="item.path"
        :to="item.path"
        class="sidebar__nav-item"
        :class="{ 'sidebar__nav-item--active': isActive(item.path) }"
      >
        <component
          :is="item.icon"
          :size="17"
          aria-hidden="true"
        />
        {{ item.label }}
      </router-link>
    </nav>

    <div class="sidebar__history">
      <p class="sidebar__section-label">
        最近对话
      </p>
      <section
        v-for="group in groupedSessions"
        :key="group.label"
        class="sidebar__group"
      >
        <h2 class="sr-only">
          {{ group.label }}
        </h2>
        <div
          v-for="session in group.sessions"
          :key="session.id"
          class="sidebar__session"
          :class="{ 'sidebar__session--active': chat.currentSessionId === session.id }"
        >
          <button
            type="button"
            class="sidebar__session-open"
            @click="openSession(session.id)"
          >
            <span>{{ session.title }}</span>
          </button>
          <details class="sidebar__session-menu">
            <summary aria-label="会话操作">
              <MoreHorizontal
                :size="16"
                aria-hidden="true"
              />
            </summary>
            <button
              type="button"
              @click="removeSession(session.id)"
            >
              <Trash2
                :size="15"
                aria-hidden="true"
              /> 删除
            </button>
          </details>
        </div>
      </section>
    </div>

    <details class="sidebar__account">
      <summary>
        <span class="sidebar__avatar">{{ (auth.user?.display_name || auth.user?.username || 'S').slice(0, 1) }}</span>
        <span class="sidebar__account-name">{{ auth.user?.display_name || auth.user?.username }}</span>
        <MoreHorizontal
          :size="17"
          aria-hidden="true"
        />
      </summary>
      <button
        type="button"
        @click="logout"
      >
        <LogOut
          :size="16"
          aria-hidden="true"
        /> 退出登录
      </button>
    </details>
  </aside>
</template>

<style scoped>
.sidebar {
  width: var(--sidebar-width);
  flex: 0 0 var(--sidebar-width);
  display: flex;
  flex-direction: column;
  min-height: 0;
  padding: 20px 14px 12px;
  border-right: 1px solid var(--color-border-subtle);
  background: var(--color-bg-sidebar);
  transition: margin-left var(--transition-base), transform var(--transition-base);
}

.sidebar:not(.sidebar--open) { margin-left: calc(var(--sidebar-width) * -1); }
.sidebar__brand { height: 44px; display: flex; align-items: center; gap: 10px; padding: 0 4px; font-weight: var(--font-semibold); }
.sidebar__logo { width: 36px; height: 36px; display: inline-flex; color: var(--color-accent); }
.sidebar__brand-name { flex: 1; font-size: 19px; letter-spacing: -.025em; line-height: 1.3; }
.sidebar__brand-name small { display: block; margin-top: 4px; color: var(--color-text-muted); font: 12px / 1.4 var(--font-mono); letter-spacing: 0; }
.sidebar__section-label { margin: 19px 12px 9px; color: var(--color-text-muted); font-size: 12px; letter-spacing: .06em; }
.sidebar__history-empty { margin: 14px 12px; color: var(--color-text-muted); font-size: 13px; line-height: 1.8; }
.sidebar__close { width: 30px; height: 30px; display: inline-flex; align-items: center; justify-content: center; border: 0; border-radius: var(--radius-sm); color: var(--color-text-secondary); background: transparent; cursor: pointer; }
.sidebar__close:hover { background: var(--color-bg-hover); }
.sidebar__new, .sidebar__nav-item { position: relative; width: 100%; display: flex; align-items: center; gap: 12px; min-height: 44px; padding: 0 12px; border: 1px solid transparent; border-radius: var(--radius-sm); color: var(--color-text-secondary); background: transparent; text-decoration: none; cursor: pointer; font-size: 15px; transition: background var(--transition-fast), color var(--transition-fast); }
.sidebar__new { margin: 27px 0 4px; border-color: var(--color-border-strong); color: var(--color-text-primary); background: var(--color-bg-app); font-weight: var(--font-medium); }
.sidebar__new:hover { border-color: var(--color-accent); background: var(--color-accent-subtle); }
.sidebar__nav { margin-top: 16px; display: flex; flex-direction: column; gap: 4px; }
.sidebar__nav-item:hover { color: var(--color-text-primary); background: var(--color-bg-hover); }
.sidebar__nav-item--active { color: var(--color-accent); border-color: var(--color-border-default); background: var(--color-accent-subtle); }
.sidebar__history { min-height: 0; flex: 1; overflow-y: auto; margin-top: var(--space-md); }
.sidebar__group { margin-bottom: var(--space-md); }
.sidebar__group h2 { margin: 16px 0 5px; padding: 0 12px; color: var(--color-text-muted); font-size: 12px; font-weight: var(--font-medium); }
.sidebar__session { display: flex; align-items: center; border-radius: var(--radius-sm); }
.sidebar__session:hover, .sidebar__session--active { background: var(--color-bg-hover); }
.sidebar__session-open { min-width: 0; flex: 1; height: 40px; padding: 0 8px 0 12px; overflow: hidden; border: 0; color: var(--color-text-secondary); background: transparent; text-align: left; cursor: pointer; }
.sidebar__session-open span { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 14px; }
.sidebar__session-menu { position: relative; }
.sidebar__session-menu summary { width: 30px; height: 30px; display: flex; align-items: center; justify-content: center; list-style: none; cursor: pointer; }
.sidebar__session-menu summary::-webkit-details-marker { display: none; }
.sidebar__session-menu button, .sidebar__account > button { position: absolute; right: 0; z-index: var(--z-popover); display: flex; align-items: center; gap: var(--space-sm); min-width: 120px; padding: 9px 12px; border: 1px solid var(--color-border-subtle); border-radius: var(--radius-sm); color: var(--color-status-error-fg); background: var(--color-bg-app); box-shadow: var(--shadow-md); cursor: pointer; }
.sidebar__account { position: relative; border-top: 1px solid var(--color-hairline); padding-top: var(--space-sm); }
.sidebar__account summary { display: flex; align-items: center; gap: var(--space-sm); min-height: 40px; padding: 0 var(--space-sm); border-radius: var(--radius-sm); list-style: none; cursor: pointer; }
.sidebar__account summary:hover { background: var(--color-bg-hover); }
.sidebar__avatar { width: 32px; height: 32px; display: inline-flex; align-items: center; justify-content: center; border: 1px solid var(--color-border-strong); border-radius: 10px; color: var(--color-accent); background: var(--color-accent-subtle); font-size: var(--text-xs); }
.sidebar__account-name { min-width: 0; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: var(--text-sm); }
.sidebar__account-name small { display: block; color: var(--color-text-muted); font-size: 12px; }
.sidebar__account > button { bottom: 44px; color: var(--color-text-primary); }

@media (max-width: 767px) {
  .sidebar { position: fixed; inset: 0 auto 0 0; z-index: var(--z-sidebar); box-shadow: var(--shadow-lg); transform: translateX(-100%); margin-left: 0 !important; }
  .sidebar--open { transform: translateX(0); }
}
</style>
