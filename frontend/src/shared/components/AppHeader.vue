<script setup lang="ts">
import { computed, inject } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/features/auth/store'
import { useChatStore } from '@/features/chat/store'
import type { Ref } from 'vue'

const emit = defineEmits<{
  'toggle-sidebar': []
}>()

const router = useRouter()
const authStore = useAuthStore()
const chatStore = useChatStore()
const toggleTheme = inject<() => void>('toggleTheme')!
const currentTheme = inject<Ref<'light' | 'dark'>>('currentTheme')!

const isAuthenticated = computed(() => authStore.isAuthenticated)

async function handleLogout() {
  await authStore.logout()
  chatStore.reset()
  router.replace('/login')
}
</script>

<template>
  <header class="sage-header">
    <div class="sage-header-left">
      <button class="sage-menu-btn" @click="emit('toggle-sidebar')">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M3 12h18M3 6h18M3 18h18"/>
        </svg>
      </button>
      <router-link to="/" class="sage-logo">
        <span class="sage-logo-icon">🧙‍♂️</span>
        <span>Sage</span>
      </router-link>
    </div>
    <div class="sage-header-right">
      <template v-if="isAuthenticated">
        <span class="sage-user-name">{{ authStore.user?.display_name || authStore.user?.username }}</span>
        <button class="sage-btn sage-btn--ghost" @click="handleLogout">
          退出
        </button>
      </template>
      <template v-else>
        <button class="sage-btn sage-btn--secondary" @click="router.push('/login')">
          登录
        </button>
      </template>
      <button class="sage-btn sage-btn--icon" @click="router.push('/knowledge')">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/>
          <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>
        </svg>
      </button>
      <button class="sage-btn sage-btn--icon sage-theme-btn" @click="toggleTheme" :title="currentTheme === 'dark' ? '切换到亮色模式' : '切换到深色模式'">
        <svg v-if="currentTheme === 'dark'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="5"/><path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/></svg>
        <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
      </button>
    </div>
  </header>
</template>

<style lang="scss" scoped>
.sage-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: var(--header-height);
  padding: 0 var(--space-lg);
  background: var(--sage-surface);
  border-bottom: 1px solid var(--sage-surface-active);
}

.sage-header-left {
  display: flex;
  align-items: center;
  gap: var(--space-md);
}

.sage-header-right {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.sage-menu-btn {
  padding: var(--space-sm);
  border-radius: var(--radius-md);
  transition: background var(--transition-fast);

  &:hover {
    background: var(--sage-surface-hover);
  }
}

.sage-logo {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  font-size: var(--text-lg);
  font-weight: var(--font-semibold);
  color: var(--sage-text-primary);
}

.sage-logo-icon {
  font-size: 24px;
}

.sage-user-name {
  color: var(--sage-text-secondary);
  margin-right: var(--space-sm);
}

.sage-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-xs);
  padding: var(--space-sm) var(--space-md);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  font-weight: var(--font-medium);
  transition: all var(--transition-fast);
  cursor: pointer;

  &--secondary {
    background: var(--sage-surface-active);
    color: var(--sage-text-primary);

    &:hover {
      background: var(--sage-surface-hover);
    }
  }

  &--ghost {
    background: transparent;
    color: var(--sage-text-secondary);

    &:hover {
      background: var(--sage-surface-hover);
      color: var(--sage-text-primary);
    }
  }

  &--icon {
    padding: var(--space-sm);
  }
}
</style>