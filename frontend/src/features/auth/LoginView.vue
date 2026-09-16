<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { useRouter } from 'vue-router'
import SageMark from '@/shared/components/SageMark.vue'
import { useAuthStore } from '@/features/auth/store'
import { Alert, Button, Card, Input } from '@/shared/components'
import { getApiErrorMessage } from '@/shared/utils/error'

const router = useRouter()
const authStore = useAuthStore()

const isRegister = ref(false)
const username = ref('')
const password = ref('')
const nickname = ref('')
const error = ref('')

const isLoading = computed(() => authStore.isLoading)
const submitLabel = computed(() => (isRegister.value ? '注册' : '登录'))

const id = useId()
const usernameId = `${id}-username`
const passwordId = `${id}-password`
const nicknameId = `${id}-nickname`

async function handleSubmit() {
  error.value = ''
  const result = isRegister.value
    ? await authStore.register(username.value, password.value, nickname.value)
    : await authStore.login(username.value, password.value)

  if (result.success) {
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
    <div class="login-wrap">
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
              <SageMark /><span>Sage</span>
            </div>
            <h1 class="login-title">
              {{ isRegister ? '创建账号' : '欢迎回来' }}
            </h1>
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
            </label>
            <Input
              :id="nicknameId"
              v-model="nickname"
              type="text"
            />
          </div>

          <div class="login-field">
            <label :for="passwordId">密码</label>
            <Input
              :id="passwordId"
              v-model="password"
              type="password"
              autocomplete="current-password"
              :invalid="!!error"
              required
            />
          </div>

          <Alert
            v-if="error"
            variant="error"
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
            {{ isRegister ? '已有账号？登录' : '没有账号？注册' }}
          </button>
        </template>
      </Card>
    </div>
  </div>
</template>

<style scoped>
.login-view { display: grid; place-items: center; min-height: 100dvh; padding: 32px 20px; background: var(--color-bg-sidebar); }
.login-wrap { width: min(100%, 400px); }
.login-card { width: 100%; padding: 16px; border: 1px solid var(--color-border-default); border-radius: var(--radius-lg); background: var(--color-bg-app); box-shadow: var(--shadow-md); }
.login-card :deep(.sage-card__header) { padding: 20px 20px 4px; border: 0; }
.login-card :deep(.sage-card__footer) { padding: 4px 20px 20px; border: 0; text-align: center; }
.login-card :deep(.sage-input) { height: 42px; background: var(--color-bg-app); }
.login-card :deep(.sage-btn) { height: 42px; margin-top: 6px; }
.login-header { display: flex; flex-direction: column; align-items: flex-start; }
.login-icon { display: flex; align-items: center; gap: 8px; margin-bottom: 30px; color: var(--color-text-heading); font-size: 20px; font-weight: 600; letter-spacing: -.04em; }
.login-icon svg { width: 29px; height: 29px; color: var(--color-accent); }
.login-title { margin: 0; font-size: 24px; font-weight: 500; color: var(--color-text-heading); }
.login-subtitle { margin: 9px 0 8px; color: var(--color-text-tertiary); font-size: 15px; }
.login-form { display: flex; flex-direction: column; gap: 18px; }
.login-field { display: flex; flex-direction: column; gap: 6px; }
.login-field label { color: var(--color-text-secondary); font-size: 15px; }
.login-toggle { border: 0; padding: 0; color: var(--color-text-secondary); background: none; font-size: 15px; cursor: pointer; }
.login-toggle:hover { color: var(--color-accent); }
@media (max-width: 767px) { .login-card { padding: 8px; } }
</style>
