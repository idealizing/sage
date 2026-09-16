import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { setupAuthGuard } from './guards'

const routes: RouteRecordRaw[] = [
  { path: '/', name: 'chat', component: () => import('@/features/chat/ChatView.vue') },
  {
    path: '/knowledge',
    name: 'knowledge',
    component: () => import('@/features/knowledge/KnowledgeView.vue'),
  },
  {
    path: '/knowledge/documents/:id',
    name: 'document-detail',
    component: () => import('@/features/knowledge/DocumentDetailView.vue'),
  },
  { path: '/memory', name: 'memory', component: () => import('@/features/memory/MemoryView.vue') },
  { path: '/agents', name: 'agents', component: () => import('@/features/agents/AgentsView.vue') },
  {
    path: '/agents/new',
    name: 'agent-create',
    component: () => import('@/features/agents/AgentCreateView.vue'),
  },
  {
    path: '/agents/:agentId',
    name: 'agent-detail',
    component: () => import('@/features/agents/AgentDetailView.vue'),
  },
  { path: '/mcp', redirect: '/agents?tab=mcp' },
  { path: '/login', name: 'login', component: () => import('@/features/auth/LoginView.vue') },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({ history: createWebHistory(import.meta.env.BASE_URL), routes })
setupAuthGuard(router)

export default router
