import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('../views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/',
      name: 'control-tower',
      component: () => import('../views/ControlTowerView.vue'),
    },
    {
      path: '/inbound',
      name: 'inbound',
      component: () => import('../views/InboundAsnView.vue'),
    },
    {
      path: '/orders',
      name: 'orders',
      component: () => import('../views/OrdersPickingView.vue'),
    },
    {
      path: '/inventory',
      name: 'inventory',
      component: () => import('../views/InventoryView.vue'),
    },
    {
      path: '/analytics',
      name: 'analytics',
      component: () => import('../views/AnalyticsView.vue'),
    },
    {
      path: '/ai',
      name: 'ai',
      component: () => import('../views/AiOptimizationView.vue'),
    },
    {
      path: '/integrations',
      name: 'integrations',
      component: () => import('../views/IoTIntegrationsView.vue'),
    },
    {
      path: '/layout',
      name: 'layout',
      component: () => import('../views/LayoutEditorView.vue'),
    },
    {
      path: '/billing',
      name: 'billing',
      component: () => import('../views/BillingLabelsView.vue'),
    },
    {
      path: '/mobile',
      name: 'mobile',
      component: () => import('../views/MobileTsdView.vue'),
    },
  ],
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (!to.meta.public && !auth.isAuthenticated) {
    return { path: '/login' }
  }
  if (to.path === '/login' && auth.isAuthenticated) {
    return { path: '/' }
  }
  return true
})

export default router
