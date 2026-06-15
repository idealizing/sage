<script setup lang="ts">
/**
 * LoginView — Sage 登录 / 注册。
 *
 * Phase 2 迁移:
 *  - Card 原语装卡(去掉散装的 .login-card 块)
 *  - Input + 显式 <label for> 关联(WCAG 1.3.1)
 *  - 错误区改 Alert variant=error(role=alert aria-live=assertive 内置)
 *  - Button loading 状态(从 authStore.isLoading 派生,不在 view 重复 state)
 *  - emoji icon 包 aria-hidden
 *  - inject<any>('toast') → 类型化 useToast()
 *  - 所有颜色 / 间距 / 圆角走 token
 */
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/features/auth/store'
import { Alert, Button, Card, Input } from '@/shared/components'
import { useToast } from '@/shared/composables'
import { getApiErrorMessage } from '@/shared/utils/error'

const router = useRouter()
const authStore = useAuthStore()
const toast = useToast()

const isRegister = ref(false)
const username = ref('')
const password = ref('')
const nickname = ref('')
const error = ref('')

const isLoading = computed(() => authStore.isLoading)
const submitLabel = computed(() => (isRegister.value ? '注册' : '登录'))

// useId() 在 Vue 3.5+ 可用,这里手写一个稳定 id 即可
let counter = 0
const fieldId = (k: string) => `login-${++counter}-${k}`
const usernameId = fieldId('username')
const passwordId = fieldId('password')
const nicknameId = fieldId('nickname')

async function handleSubmit() {
  error.value = ''
  const result = isRegister.value
    ? await authStore.register(username.value, password.value, nickname.value)
    : await authStore.login(username.value, password.value)

  if (result.success) {
    toast.success(isRegister.value ? '注册成功' : '登录成功')
    const redirect = router.currentRoute.value.query.redirect as string | undefined
    router.push(redirect || '/')
  } else {
    error.value = getApiErrorMessage(
      new Error(result.error),
      isRegister.value ? '注册失败' : '登录失败'
    )
  }
}

function toggleMode() {
  isRegister.value = !isRegister.value
  error.value = ''
}
</script>

<template>
  <div class="login-view">
    <Card
      padding="lg"
      class="login-card"
    >
      <template #header>
        <div class="login-header">
          <div
            class="login-icon"
            aria-hidden="true"
          >
            <svg
              width="34"
              height="34"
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
          </div>
          <h1 class="login-title">
            {{ submitLabel }} Sage
          </h1>
          <p class="login-subtitle">
            智能助手平台
          </p>
        </div>
      </template>

      <form
        class="login-form"
        @submit.prevent="handleSubmit"
      >
        <div class="login-field">
          <label :for="usernameId">用户名</label>
          <Input
            :id="usernameId"
            v-model="username"
            type="text"
            placeholder="请输入用户名"
            autocomplete="username"
            :invalid="!!error"
            required
          />
        </div>

        <div
          v-if="isRegister"
          class="login-field"
        >
          <label :for="nicknameId">
            昵称
            <span class="login-field__hint">可选</span>
          </label>
          <Input
            :id="nicknameId"
            v-model="nickname"
            type="text"
            placeholder="显示名称(可选)"
          />
        </div>

        <div class="login-field">
          <label :for="passwordId">密码</label>
          <Input
            :id="passwordId"
            v-model="password"
            type="password"
            placeholder="请输入密码"
            autocomplete="current-password"
            :invalid="!!error"
            required
          />
        </div>

        <Alert
          v-if="error"
          variant="error"
          :title="isRegister ? '注册失败' : '登录失败'"
        >
          {{ error }}
        </Alert>

        <Button
          type="submit"
          variant="primary"
          size="md"
          block
          :loading="isLoading"
        >
          {{ isLoading ? '处理中…' : submitLabel }}
        </Button>
      </form>

      <template #footer>
        <button
          type="button"
          class="login-toggle"
          @click="toggleMode"
        >
          {{ isRegister ? '已有账号?登录' : '没有账号?注册' }}
        </button>
      </template>
    </Card>
  </div>
</template>

<style lang="scss" scoped>
/* Login 是全屏 standalone 路由,不在 AppLayout 里,所以这里保留最小化的居中壳。
   卡内所有视觉细节(背景 / 边框 / 圆角 / 字号 / 间距)由 Card 原语 + token 负责。 */
.login-view {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  padding: var(--space-lg);
  background: var(--color-bg-app);
}

.login-card {
  width: 100%;
  max-width: 400px;
  text-align: center;
}

.login-header {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-sm);
}

.login-icon {
  color: var(--color-accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 48px;
  height: 48px;
  border: 1px solid var(--color-hairline);
  border-radius: var(--radius-md);
  background: var(--color-bg-elevated);
}

.login-title {
  margin: 0;
  font-family: var(--font-display);
  font-size: var(--text-xl);
  font-weight: var(--font-semibold);
  letter-spacing: var(--tracking-tight);
  color: var(--color-text-heading);
}

.login-subtitle {
  margin: 0;
  color: var(--color-text-tertiary);
  font-size: var(--text-sm);
}

.login-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.login-field {
  text-align: left;
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);

  label {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    font-size: var(--text-sm);
    font-weight: var(--font-medium);
    color: var(--color-text-secondary);
  }

  &__hint {
    font-size: var(--text-xs);
    color: var(--color-text-muted);
    font-weight: var(--font-regular);
  }
}

.login-toggle {
  appearance: none;
  background: none;
  border: none;
  padding: 0;
  color: var(--color-accent);
  font-size: var(--text-sm);
  font-family: inherit;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
  text-decoration-color: transparent;
  transition: text-decoration-color var(--transition-fast);

  &:hover {
    text-decoration-color: var(--color-accent);
  }
}
</style>
