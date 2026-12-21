import { createRouter, createWebHistory } from 'vue-router'
import HealthView from '../views/HealthView.vue'
import { Monitor, Grid, DataAnalysis } from '@element-plus/icons-vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'health',
      component: HealthView,
      meta: { title: '服务状态', icon: Monitor },
    },
    {
      path: '/examples',
      name: 'examples',
      component: () => import('../views/ExamplesView.vue'),
      meta: { title: '组件示例', icon: Grid },
    },
    {
      path: '/demo',
      name: 'demo',
      component: () => import('../views/CostDemo.vue'),
      meta: { title: '经营演示', icon: DataAnalysis },
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})
