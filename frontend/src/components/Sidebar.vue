<template>
  <aside class="sidebar">
    <div class="sidebar-header">
      <h1>物料编码管理</h1>
      <div class="sub">Material Coding System</div>
    </div>
    <nav class="sidebar-nav">
      <div class="nav-section">业务操作</div>
      <router-link to="/" class="nav-item" :class="{ active: $route.path === '/' }">
        <span class="icon">📊</span> 首页
      </router-link>
      <router-link to="/items" class="nav-item" :class="{ active: $route.path.startsWith('/items') }">
        <span class="icon">📦</span> 物料查询
      </router-link>
      <router-link to="/tasks" class="nav-item" :class="{ active: $route.path === '/tasks' }">
        <span class="icon">✅</span> 我的待办
        <span class="badge" v-if="pendingCount">{{ pendingCount }}</span>
      </router-link>
      <router-link to="/items/new" class="nav-item" :class="{ active: $route.path === '/items/new' }">
        <span class="icon">➕</span> 新建物料
      </router-link>
      <router-link to="/items/batch" class="nav-item" :class="{ active: $route.path === '/items/batch' }">
        <span class="icon">▦</span> 批量生成
      </router-link>
      <router-link to="/import" class="nav-item" :class="{ active: $route.path === '/import' }">
        <span class="icon">📥</span> 数据导入
      </router-link>

      <div v-if="isAdmin" class="nav-section" style="margin-top:16px">系统配置</div>
      <router-link v-if="isAdmin" to="/categories" class="nav-item" :class="{ active: $route.path === '/categories' }">
        <span class="icon">📁</span> 物料大类
      </router-link>
      <router-link v-if="isAdmin" to="/coding-rules" class="nav-item" :class="{ active: $route.path === '/coding-rules' }">
        <span class="icon">📐</span> 编码规则
      </router-link>
      <router-link v-if="isAdmin" to="/permissions" class="nav-item" :class="{ active: $route.path === '/permissions' }">
        <span class="icon">🔐</span> 字段权限
      </router-link>
      <router-link v-if="isAdmin" to="/workflow" class="nav-item" :class="{ active: $route.path === '/workflow' }">
        <span class="icon">🔄</span> 工作流配置
      </router-link>
      <router-link v-if="isAdmin" to="/users" class="nav-item" :class="{ active: $route.path === '/users' }">
        <span class="icon">👤</span> 用户管理
      </router-link>
    </nav>
    <div class="sidebar-footer">
      <div class="user-info">
        <div class="avatar">{{ auth.displayName.charAt(0) }}</div>
        <div>
          <div class="username">{{ auth.displayName }}</div>
          <div class="roles">{{ auth.roles.join(', ') }}</div>
        </div>
      </div>
      <button class="logout-btn" @click="auth.logout()">退出登录</button>
    </div>
  </aside>
</template>

<script setup>
import { computed, ref, onMounted } from 'vue'
import { useAuthStore } from '../stores/auth.js'
import api from '../api.js'

const auth = useAuthStore()
const pendingCount = ref(0)
const isAdmin = computed(() => auth.roles.some(r => ['admin', 'workflow_admin', 'coding_admin', 'user_admin'].includes(r)))

onMounted(async () => {
  try {
    const res = await api.get('/workflow/tasks/my')
    pendingCount.value = res.data.length
  } catch { pendingCount.value = 0 }
})
</script>
