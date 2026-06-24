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
        <span class="icon">📦</span> 物料列表
        <span class="badge" v-if="pendingCount">{{ pendingCount }}</span>
      </router-link>
      <router-link to="/items/new" class="nav-item" :class="{ active: $route.path === '/items/new' }">
        <span class="icon">➕</span> 新建物料
      </router-link>

      <div class="nav-section" style="margin-top:16px">系统配置</div>
      <router-link to="/categories" class="nav-item" :class="{ active: $route.path === '/categories' }">
        <span class="icon">📁</span> 物料大类
      </router-link>
      <router-link to="/coding-rules" class="nav-item" :class="{ active: $route.path === '/coding-rules' }">
        <span class="icon">📐</span> 编码规则
      </router-link>
      <router-link to="/lookups" class="nav-item" :class="{ active: $route.path === '/lookups' }">
        <span class="icon">📋</span> 码段映射表
      </router-link>
      <router-link to="/permissions" class="nav-item" :class="{ active: $route.path === '/permissions' }">
        <span class="icon">🔐</span> 字段权限
      </router-link>
      <router-link to="/workflow" class="nav-item" :class="{ active: $route.path === '/workflow' }">
        <span class="icon">🔄</span> 工作流配置
      </router-link>
      <router-link to="/users" class="nav-item" :class="{ active: $route.path === '/users' }">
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
import { ref, onMounted } from 'vue'
import { useAuthStore } from '../stores/auth.js'
import api from '../api.js'

const auth = useAuthStore()
const pendingCount = ref(0)

onMounted(async () => {
  try {
    const res = await api.get('/items', { params: { status: 'draft' } })
    pendingCount.value = res.data.length
  } catch { pendingCount.value = 0 }
})
</script>
