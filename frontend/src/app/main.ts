import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { useAuthStore } from '@/features/auth/store'
import { useWorkspaceStore } from '@/features/workspace/store'
import '@/shared/styles/main.scss'

async function bootstrap() {
  const app = createApp(App)
  const pinia = createPinia()
  app.use(pinia)

  // Resolve the auth state before installing the router so the first
  // beforeEach guard sees a settled isAuthenticated and the user does
  // not flash /login on reload.
  const auth = useAuthStore()
  await auth.checkAuth()

  // 预加载工作空间 store（已登录刷新/直接访问路径）。
  // 冷启动→登录的路径由 authStore.login() 处理。
  // 必须在 app.mount 之前完成 —— AppSidebar 的 watch on
  // workspace.currentWorkspace?.id 依赖这一步。
  // 守卫 isAuthenticated:未登录用户(/login)不应该触发 /workspaces 调用。
  if (auth.isAuthenticated) {
    const workspace = useWorkspaceStore()
    await workspace.fetchWorkspaces().catch(() => undefined)
  }

  app.use(router)
  app.mount('#app')
}

bootstrap()