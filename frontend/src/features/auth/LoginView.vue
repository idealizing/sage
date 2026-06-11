<script setup lang="ts">
import { ref, inject } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/features/auth/store'

const router = useRouter()
const authStore = useAuthStore()
const toastRef = inject<any>('toast')

const isRegister = ref(false)
const username = ref('')
const password = ref('')
const nickname = ref('')
const error = ref('')
const isLoading = ref(false)

async function handleSubmit() {
  error.value = ''
  isLoading.value = true
  const result = isRegister.value
    ? await authStore.register(username.value, password.value, nickname.value)
    : await authStore.login(username.value, password.value)
  isLoading.value = false

  if (result.success) {
    toastRef?.value?.success(isRegister.value ? '注册成功' : '登录成功')
    const redirect = router.currentRoute.value.query.redirect as string
    router.push(redirect || '/')
  } else {
    error.value = result.error || (isRegister.value ? '注册失败' : '登录失败')
  }
}

function toggleMode() {
  isRegister.value = !isRegister.value
  error.value = ''
}
</script>

<template>
  <div class="login-view">
    <div class="login-card">
      <div class="login-icon">🧙‍♂️</div>
      <h2>{{ isRegister ? '注册' : '登录' }} Sage</h2>
      <p class="login-subtitle">智能助手平台</p>

      <form @submit.prevent="handleSubmit">
        <div class="form-group">
          <label>用户名</label>
          <input v-model="username" type="text" placeholder="请输入用户名" autocomplete="username" required />
        </div>
        <div v-if="isRegister" class="form-group">
          <label>昵称</label>
          <input v-model="nickname" type="text" placeholder="显示名称（可选）" />
        </div>
        <div class="form-group">
          <label>密码</label>
          <input v-model="password" type="password" placeholder="请输入密码" autocomplete="current-password" required />
        </div>

        <div v-if="error" class="login-error">{{ error }}</div>

        <button type="submit" class="login-btn" :disabled="isLoading">
          {{ isLoading ? '处理中...' : (isRegister ? '注册' : '登录') }}
        </button>
      </form>

      <div class="login-footer">
        <button class="toggle-btn" @click="toggleMode">
          {{ isRegister ? '已有账号？登录' : '没有账号？注册' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style lang="scss" scoped>
.login-view { display: flex; align-items: center; justify-content: center; min-height: 100%; }

.login-card { width: 100%; max-width: 400px; padding: var(--space-3xl); background: var(--sage-surface); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-xl); text-align: center;
  .login-icon { font-size: 48px; margin-bottom: var(--space-lg); }
  h2 { margin: 0; font-size: var(--text-2xl); }
  .login-subtitle { color: var(--sage-text-tertiary); margin: var(--space-sm) 0 var(--space-xl); font-size: var(--text-sm); }
}

.form-group { text-align: left; margin-bottom: var(--space-md);
  label { display: block; font-size: var(--text-sm); color: var(--sage-text-secondary); margin-bottom: var(--space-xs); }
  input { width: 100%; padding: var(--space-sm) var(--space-md); background: var(--sage-surface-hover); border: 1px solid var(--sage-surface-active); border-radius: var(--radius-md); color: var(--sage-text-primary); font-size: var(--text-base);
    &:focus { outline: none; border-color: var(--sage-accent); }
  }
}

.login-error { color: var(--sage-error); font-size: var(--text-sm); margin-bottom: var(--space-md); }

.login-btn { width: 100%; padding: var(--space-md); background: var(--sage-accent); color: white; border-radius: var(--radius-md); font-size: var(--text-base); font-weight: var(--font-semibold); cursor: pointer; transition: background var(--transition-fast);
  &:hover:not(:disabled) { background: var(--sage-accent-light); }
  &:disabled { opacity: 0.6; cursor: not-allowed; }
}

.login-footer { margin-top: var(--space-lg); }
.toggle-btn { background: none; color: var(--sage-accent-light); font-size: var(--text-sm); cursor: pointer;
  &:hover { text-decoration: underline; }
}
</style>