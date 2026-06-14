import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { useAuthStore } from '@/features/auth/store'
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

  app.use(router)
  app.mount('#app')
}

bootstrap()