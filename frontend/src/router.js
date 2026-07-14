import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from './stores/auth.js'

const routes = [
  { path: '/login', component: () => import('./views/Login.vue') },
  { path: '/', component: () => import('./views/Dashboard.vue'), meta: { title: '首页' } },
  { path: '/tasks', component: () => import('./views/TaskInbox.vue'), meta: { title: '我的待办' } },
  { path: '/tasks/:taskId/process', component: () => import('./views/TaskProcess.vue'), meta: { title: '处理业务属性' } },
  { path: '/items', component: () => import('./views/ItemSearch.vue'), meta: { title: '物料查询' } },
  { path: '/items/new', component: () => import('./views/ItemForm.vue'), meta: { title: '新建物料' } },
  { path: '/items/batch', component: () => import('./views/BatchItemCreate.vue'), meta: { title: '批量生成物料' } },
  { path: '/items/:id/edit', component: () => import('./views/ItemForm.vue'), meta: { title: '编辑物料' } },
  { path: '/items/:id', component: () => import('./views/ItemDetail.vue'), meta: { title: '物料详情' } },
  { path: '/import', component: () => import('./views/ItemImport.vue'), meta: { title: '数据导入' } },
  { path: '/categories', component: () => import('./views/Categories.vue'), meta: { title: '物料大类', requiresAdmin: true } },
  { path: '/coding-rules', component: () => import('./views/CodingRules.vue'), meta: { title: '编码规则', requiresAdmin: true } },
  { path: '/permissions', component: () => import('./views/FieldPermissions.vue'), meta: { title: '字段权限', requiresAdmin: true } },
  { path: '/workflow', component: () => import('./views/WorkflowConfig.vue'), meta: { title: '工作流配置', requiresAdmin: true } },
  { path: '/users', component: () => import('./views/Users.vue'), meta: { title: '用户管理', requiresAdmin: true } },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to, from, next) => {
  const auth = useAuthStore()
  if (to.path !== '/login' && !auth.isLoggedIn) {
    next('/login')
  } else if (to.path === '/login' && auth.isLoggedIn) {
    next('/')
  } else if (to.meta.requiresAdmin) {
    const adminRoles = ['admin', 'workflow_admin', 'coding_admin', 'user_admin']
    if (!auth.roles.some(r => adminRoles.includes(r))) next('/')
    else next()
  } else {
    next()
  }
})

export default router
