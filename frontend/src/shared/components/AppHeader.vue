<script setup lang="ts">
/**
 * AppHeader — Sage 顶栏。
 *
 * Phase 1.5 升级:
 *  - menu / KB / theme 三个 icon-only 按钮 → IconButton(强制 aria-label)
 *  - 登录 / 退出按钮 → 新 Button 原语
 *  - logo emoji 改为 inline SVG + aria-hidden
 */
import { computed, inject } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/features/auth/store'
import { useChatStore } from '@/features/chat/store'
import type { Ref } from 'vue'
import { Button, IconButton } from '@/shared/components'

const router = useRouter()
const authStore = useAuthStore()
const chatStore = useChatStore()
const toggleTheme = inject<() => void>('toggleTheme')!
const currentTheme = inject<Ref<'light' | 'dark'>>('currentTheme')!

const isAuthenticated = computed(() => authStore.isAuthenticated)

const themeLabel = computed(() =>
  currentTheme.value === 'dark' ? '切换到亮色模式' : '切换到深色模式'
)

async function handleLogout() {
  await authStore.logout()
  chatStore.reset()
  router.replace('/login')
}
</script>

<template>
  <header class="sage-header">
    <div class="sage-header__left">
      <router-link
        to="/"
        class="sage-logo"
      >
        <span
          class="sage-logo__mark"
          aria-hidden="true"
        >
          <svg
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.4"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M12 21V11" />
            <path d="M12 11c-3 -1 -5 -4 -5 -7c0 0 2 0 5 2c3 -2 5 -2 5 -2c0 3 -2 6 -5 7z" />
            <path d="M9 6l3 3" />
          </svg>
        </span>
        <span class="sage-logo__text">Sage</span>
      </router-link>
    </div>
    <div class="sage-header__right">
      <template v-if="isAuthenticated">
        <span class="sage-header__user">{{ authStore.user?.display_name || authStore.user?.username }}</span>
        <Button
          variant="ghost"
          size="sm"
          @click="handleLogout"
        >
          退出
        </Button>
      </template>
      <template v-else>
        <Button
          variant="secondary"
          size="sm"
          @click="router.push('/login')"
        >
          登录
        </Button>
      </template>
      <IconButton
        label="知识库"
        size="sm"
        variant="ghost"
        @click="router.push('/knowledge')"
      >
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          aria-hidden="true"
        >
          <path
            d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"
            stroke-linejoin="round"
          />
          <path
            d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"
            stroke-linejoin="round"
          />
        </svg>
      </IconButton>
      <IconButton
        :label="themeLabel"
        size="sm"
        variant="ghost"
        @click="toggleTheme"
      >
        <svg
          v-if="currentTheme === 'dark'"
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          aria-hidden="true"
        >
          <circle
            cx="12"
            cy="12"
            r="4"
          />
          <path
            d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"
            stroke-linecap="round"
          />
        </svg>
        <svg
          v-else
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="currentColor"
          aria-hidden="true"
        >
          <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
        </svg>
      </IconButton>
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
  background: var(--color-bg-surface);
  border-bottom: 1px solid var(--color-hairline);
  position: relative;
  z-index: var(--z-header);
}

.sage-header__left,
.sage-header__right {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.sage-logo {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  text-decoration: none;
  color: var(--color-text-heading);
  margin-left: var(--space-sm);
}

.sage-logo__mark {
  display: inline-flex;
  align-items: center;
  color: var(--color-accent);
}

.sage-logo__text {
  font-family: var(--font-display);
  font-size: var(--text-lg);
  font-weight: var(--font-semibold);
  letter-spacing: var(--tracking-tight);
  line-height: 1;
}

.sage-header__user {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
  margin-right: var(--space-sm);
}
</style>
