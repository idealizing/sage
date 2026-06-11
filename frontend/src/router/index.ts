import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { setupAuthGuard } from './guards'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'chat',
    component: () => import('@/views/ChatView.vue')
  },
  {
    path: '/knowledge',
    name: 'knowledge',
    component: () => import('@/views/KnowledgeBaseView.vue')
  },
  {
    path: '/mcp',
    name: 'mcp',
    component: () => import('@/views/McpView.vue')
  },
  {
    path: '/memory',
    name: 'memory',
    component: () => import('@/views/MemoryView.vue')
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue')
  },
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