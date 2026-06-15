import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { setupAuthGuard } from './guards'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'chat',
    component: () => import('@/features/chat/ChatView.vue')
  },
  {
    path: '/knowledge',
    name: 'knowledge',
    component: () => import('@/features/knowledge/KnowledgeBaseView.vue')
  },
  {
    path: '/knowledge/:kbId',
    name: 'knowledge-detail',
    component: () => import('@/features/knowledge/KnowledgeDetailView.vue')
  },
  {
    path: '/knowledge/:kbId/chat',
    name: 'knowledge-chat',
    // RAG Chat 在 KB 上下文里:复用 ChatView,通过 URL ?kbId 注入
    component: () => import('@/features/chat/ChatView.vue')
  },
  {
    // Phase 1 #2: 纯检索已内嵌为 KB 详情「检索测试」tab,这里把旧路径
    // 重定向到 /knowledge/:kbId?tab=search。query 用函数式 redirect 透传。
    path: '/knowledge/:kbId/search',
    redirect: to => ({
      path: `/knowledge/${to.params.kbId}`,
      query: { tab: 'search', ...(to.query || {}) }
    })
  },
  {
    path: '/knowledge/:kbId/documents/:docId',
    name: 'document-detail',
    component: () => import('@/features/knowledge/DocumentDetailView.vue')
  },
  {
    path: '/memory',
    name: 'memory',
    component: () => import('@/features/memory/MemoryView.vue')
  },
  {
    // Agent 管理: 接入 Sage (默认 tab) / 外部工具 (tab=tools)
    // P1 #6: requiresWorkspaceAdmin meta 让 setupAuthGuard 强制 admin 角色
    path: '/agents',
    name: 'agents',
    component: () => import('@/features/agents/AgentsView.vue'),
    meta: { requiresWorkspaceAdmin: true },
  },
  // 必须放在 /agents/:agentId 之前,否则会被当作 agentId='new'
  {
    path: '/agents/new',
    name: 'agent-create',
    component: () => import('@/features/agents/AgentCreateView.vue'),
    meta: { requiresWorkspaceAdmin: true },
  },
  {
    path: '/agents/:agentId',
    name: 'agent-detail',
    component: () => import('@/features/agents/AgentDetailView.vue'),
    meta: { requiresWorkspaceAdmin: true },
  },
  // P1 #7: 旧 /mcp 路由重定向到新页,避免用户迷路
  {
    path: '/mcp',
    redirect: '/agents?tab=tools',
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/features/auth/LoginView.vue')
  },
  ...(import.meta.env.DEV
    ? [
        {
          // Phase 1.4: 内部设计系统预览页,只在 dev 环境注册。生产构建
          // 整个 route object 不进数组,Vite 直接 dead-code-eliminate。
          // router guard 二次保险:生产环境命中 /_design 时 redirect /。
          path: '/_design',
          name: 'design-system',
          component: () => import('@/app/dev/DesignSystem.vue'),
          meta: { devOnly: true },
        } as const,
      ]
    : []),
  {
    path: '/admin/knowledge-base.html',
    redirect: '/knowledge'
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/'
  }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})

setupAuthGuard(router)

export default router