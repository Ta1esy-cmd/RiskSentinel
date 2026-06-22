import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'Dashboard',
      component: () => import('../views/Dashboard.vue'),
      meta: { title: '仪表盘' },
    },
    {
      path: '/tasks/create',
      name: 'TaskCreate',
      component: () => import('../views/TaskCreate.vue'),
      meta: { title: '创建任务' },
    },
    {
      path: '/tasks/monitor',
      name: 'TaskMonitor',
      component: () => import('../views/TaskMonitor.vue'),
      meta: { title: '任务监控' },
    },
    {
      path: '/data',
      name: 'DataBrowser',
      component: () => import('../views/DataBrowser.vue'),
      meta: { title: '数据浏览' },
    },
    {
      path: '/login',
      name: 'LoginManager',
      component: () => import('../views/LoginManager.vue'),
      meta: { title: '登录管理' },
    },
    {
      path: '/export',
      name: 'Export',
      component: () => import('../views/Export.vue'),
      meta: { title: '数据导出' },
    },
  ],
})

router.beforeEach((to) => {
  document.title = `${to.meta.title || 'MindSpider'} - MindSpider`
})

export default router
