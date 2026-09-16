import type { Router } from 'vue-router'
import { useAuthStore } from '@/features/auth/store'

export function setupAuthGuard(router: Router) {
  router.beforeEach((to) => {
    if (to.meta.devOnly && !import.meta.env.DEV) return '/'
    if (to.meta.devOnly) return true
    const auth = useAuthStore()
    if (to.name === 'login') {
      return auth.isAuthenticated ? String(to.query.redirect || '/') : true
    }
    if (!auth.isAuthenticated) {
      return { name: 'login', query: { redirect: to.fullPath } }
    }
    return true
  })
}
