import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from './stores/auth.js'

const routes = [
  { path: '/login', component: () => import('./views/Login.vue') },
  { path: '/', component: () => import('./views/Dashboard.vue'), meta: { title: '首页' } },
  { path: '/items', component: () => import('./views/ItemList.vue'), meta: { title: '物料列表' } },
  { path: '/items/new', component: () => import('./views/ItemForm.vue'), meta: { title: '新建物料' } },
  { path: '/items/:id/edit', component: () => import('./views/ItemForm.vue'), meta: { title: '编辑物料' } },
  { path: '/items/:id', component: () => import('./views/ItemDetail.vue'), meta: { title: '物料详情' } },
  { path: '/categories', component: () => import('./views/Categories.vue'), meta: { title: '物料大类' } },
  { path: '/coding-rules', component: () => import('./views/CodingRules.vue'), meta: { title: '编码规则' } },
  { path: '/lookups', component: () => import('./views/LookupTables.vue'), meta: { title: '码段映射表' } },
  { path: '/permissions', component: () => import('./views/FieldPermissions.vue'), meta: { title: '字段权限' } },
  { path: '/workflow', component: () => import('./views/WorkflowConfig.vue'), meta: { title: '工作流配置' } },
  { path: '/users', component: () => import('./views/Users.vue'), meta: { title: '用户管理' } },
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
  } else {
    next()
  }
})

export default router
