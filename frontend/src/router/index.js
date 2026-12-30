import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import AdminLayout from '@/layouts/AdminLayout.vue'

/**
 * meta.public：无需登录；meta.roles：限定管理角色；其余页面要求登录且为管理后台角色。
 */
const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/',
    component: AdminLayout,
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'dashboard',
        component: () => import('@/views/DashboardView.vue'),
        meta: { title: '运营总览', group: '工作台', icon: 'Odometer' },
      },
      {
        path: 'orders',
        name: 'orders',
        component: () => import('@/views/OrdersView.vue'),
        meta: { title: '订单管理', group: '业务办理', icon: 'ShoppingCart' },
      },
      {
        path: 'tickets',
        name: 'tickets',
        component: () => import('@/views/TicketsView.vue'),
        meta: { title: '工单中心', group: '业务办理', icon: 'Tickets' },
      },
      {
        path: 'approvals',
        name: 'approvals',
        component: () => import('@/views/ApprovalsView.vue'),
        meta: { title: '退款审批', group: '业务办理', icon: 'Stamp', roles: ['admin', 'approver'] },
      },
      {
        path: 'knowledge',
        name: 'knowledge',
        component: () => import('@/views/KnowledgeView.vue'),
        meta: { title: '知识库', group: '业务办理', icon: 'Reading' },
      },
      {
        path: 'assistant',
        name: 'assistant',
        component: () => import('@/views/AssistantView.vue'),
        meta: { title: '智能客服', group: '智能服务', icon: 'ChatDotRound' },
      },
      {
        path: 'agent-runs',
        name: 'agent-runs',
        component: () => import('@/views/AgentRunsView.vue'),
        meta: { title: 'Agent 执行记录', group: '智能服务', icon: 'Cpu', roles: ['admin', 'agent'] },
      },
      {
        path: '404',
        name: 'not-found',
        component: () => import('@/views/NotFoundView.vue'),
        meta: { title: '页面不存在' },
      },
    ],
  },
  {
    path: '/forbidden',
    name: 'forbidden',
    component: () => import('@/views/ForbiddenView.vue'),
    meta: { title: '无访问权限' },
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/404',
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  const loginTarget = to.fullPath !== '/login' && to.fullPath !== '/'
    ? { path: '/login', query: { redirect: to.fullPath } }
    : { path: '/login' }

  if (to.meta.public) {
    if (to.name === 'login' && auth.isAuthenticated && auth.isStaff) return { path: '/dashboard' }
    return true
  }

  if (!auth.isAuthenticated) return loginTarget

  if (!auth.initialized) {
    try {
      const restored = await auth.restoreSession()
      if (!restored) return loginTarget
    } catch {
      return { path: '/login', query: { ...loginTarget.query, expired: '1' } }
    }
  }

  // 已登录但无后台角色的用户需要看到明确的 403 页面，不能再次重定向回自身。
  if (to.name === 'forbidden') return true
  if (!auth.isStaff) return { path: '/forbidden' }
  if (to.meta.roles?.length && !auth.hasRole(to.meta.roles)) return { path: '/forbidden' }
  return true
})

router.afterEach((to) => {
  document.title = `${to.meta.title || '管理后台'} · Service Agent`
})

export default router
