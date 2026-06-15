import type { Router } from 'vue-router'
import { useAuthStore } from '@/features/auth/store'
import { useWorkspaceStore } from '@/features/workspace/store'

/**
 * Route guard — does two things:
 *
 * 1. **Auth**: redirect to /login if the user is not authenticated.
 * 2. **Workspace admin (P1 #6)**: for routes marked
 *    ``meta.requiresWorkspaceAdmin: true``, verify the current user has
 *    owner / admin role in the current workspace. Otherwise show an
 *    inline "权限不足" page rather than letting the page render
 *    and 403 inside.
 * 3. **Dev-only routes**: `/_design` is internal QA. In production the
 *    route is dead-code-eliminated via `import.meta.env.DEV`; this guard
 *    is a second line of defense in case the route is registered some
 *    other way (e.g. someone hard-imports the component).
 *
 * The admin check is async; we gate on it in the same beforeEach hook.
 */
export function setupAuthGuard(router: Router) {
  router.beforeEach(async (to, _from, next) => {
    // Dev-only routes (e.g. /_design): in production, send to home.
    if (to.meta?.devOnly && !import.meta.env.DEV) {
      return next({ path: '/' })
    }

    // Dev-only routes bypass auth (they are internal previews).
    if (to.meta?.devOnly && import.meta.env.DEV) {
      return next()
    }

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

    if (to.meta?.requiresWorkspaceAdmin) {
      // /agents?denied=1 is the friendly "需要 admin 权限" page itself —
      // skip the admin check so we don't loop back into this redirect.
      if (to.query?.denied === '1') {
        return next()
      }
      // Workspace store may not be loaded yet — bootstrap it.
      const workspace = useWorkspaceStore()
      if (workspace.workspaces.length === 0) {
        await workspace.fetchWorkspaces().catch(() => undefined)
      }
      const ws = workspace.currentWorkspace
      if (!ws) {
        // No workspace at all → let the UI render an empty placeholder.
        return next()
      }
      if (ws.role !== 'owner' && ws.role !== 'admin') {
        return next({ name: 'agents', query: { denied: '1' } })
      }
    }

    next()
  })
}
