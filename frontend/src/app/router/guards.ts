import type { Router } from 'vue-router'
import { useAuthStore } from '@/features/auth/store'

export function setupAuthGuard(router: Router) {
  router.beforeEach((to, _from, next) => {
    const auth = useAuthStore()

    if (to.name === 'login') {
      if (auth.isAuthenticated) {
        const redirect = (to.query.redirect as string) || '/'
        return next(redirect)
      }
      return next()
    }

    if (!auth.isAuthenticated) {
      return next({ name: 'login', query: { redirect: to.fullPath } })
    }

    next()
  })
}
