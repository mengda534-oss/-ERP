import { createRouter, createWebHistory } from 'vue-router'
import { useAuth, safeReturn } from '../api/auth'
import HealthView from '../views/HealthView.vue'
import {
  Monitor,
  Grid,
  DataAnalysis,
  User,
  Key,
  Document,
  OfficeBuilding,
  Briefcase,
  FolderOpened,
} from '@element-plus/icons-vue'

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
    { path: '/login', name: 'login', component: () => import('../views/AuthView.vue') },
    {
      path: '/account',
      name: 'account',
      component: () => import('../views/AccountView.vue'),
      meta: { title: '我的账号', protected: true },
    },
    {
      path: '/change-password',
      name: 'password',
      component: () => import('../views/AuthView.vue'),
      meta: { title: '修改密码', protected: true },
    },
    {
      path: '/employees',
      name: 'employees',
      component: () => import('../views/PeopleView.vue'),
      meta: {
        title: '组织员工',
        protected: true,
        icon: OfficeBuilding,
        capability: ['accounts.manage', 'people.read'],
      },
    },
    {
      path: '/customers',
      name: 'customers',
      component: () => import('../views/CustomersView.vue'),
      meta: { title: '客户合同', protected: true, icon: Briefcase, capability: 'customers.manage' },
    },
    {
      path: '/projects',
      name: 'projects',
      component: () => import('../views/ProjectsView.vue'),
      meta: {
        title: '项目管理',
        protected: true,
        icon: FolderOpened,
        capability: ['project.read', 'accounts.manage'],
      },
    },
    {
      path: '/projects/:id/budget',
      name: 'project-budget',
      component: () => import('../views/BudgetView.vue'),
      meta: { title: '预算管理', protected: true, capability: 'margin.read' },
    },
    {
      path: '/projects/:id/settlement',
      name: 'project-settlement',
      component: () => import('../views/SettlementView.vue'),
      meta: { title: '月度决算', protected: true, capability: 'margin.read' },
    },
    {
      path: '/accounts',
      name: 'accounts',
      component: () => import('../views/AccessView.vue'),
      meta: { title: '账号授权', protected: true, icon: User, capability: 'accounts.manage' },
    },
    {
      path: '/roles',
      name: 'roles',
      component: () => import('../views/AccessView.vue'),
      meta: { title: '角色权限', protected: true, icon: Key, capability: 'permissions.manage' },
    },
    {
      path: '/audit-events',
      name: 'audit',
      component: () => import('../views/AuditView.vue'),
      meta: { title: '审计记录', protected: true, icon: Document, capability: 'audit.read' },
    },
    {
      path: '/forbidden',
      name: 'forbidden',
      component: () => import('../views/ForbiddenView.vue'),
      meta: { title: '无访问权限', protected: true },
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to, from) => {
  const auth = useAuth()
  if (to.meta.protected || to.name === 'login') {
    await auth.restore()
    if (!auth.user && to.meta.protected) return { path: '/login', query: { next: to.fullPath } }
    if (auth.user?.must_change_password && to.name !== 'password')
      return {
        path: '/change-password',
        query: { next: to.name === 'login' ? safeReturn(to.query.next) : to.fullPath },
      }
    if (to.meta.capability && !auth.can(to.meta.capability)) return '/forbidden'
    if (auth.user && to.name === 'login') return safeReturn(to.query.next)
  } else if (!from.name) void auth.restore()
  if (to.name === 'login') document.title = '账号登录 · 伍德项目成本管理系统'
})
