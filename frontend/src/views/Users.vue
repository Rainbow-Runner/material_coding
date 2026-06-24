<template>
  <div>
    <div class="page-header"><div><h2>用户管理</h2><div class="subtitle">管理用户账号和角色分配</div></div></div>

    <div class="card" style="margin-bottom:16px">
      <div class="card-header"><h3>用户列表</h3></div>
      <div class="card-body" v-if="loading">加载中...</div>
      <div v-else class="table-wrap">
        <table>
          <thead><tr><th>用户名</th><th>姓名</th><th>邮箱</th><th>角色</th><th>状态</th></tr></thead>
          <tbody>
            <tr v-for="u in users" :key="u.id">
              <td>{{ u.username }}</td>
              <td>{{ u.display_name }}</td>
              <td>{{ u.email }}</td>
              <td><span v-for="r in u.roles" :key="r" class="status-badge status-engineering_done" style="margin-right:4px">{{ r }}</span></td>
              <td>{{ u.is_active ? '正常' : '禁用' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><h3>新建用户</h3></div>
      <div class="card-body">
        <div class="form-row">
          <div class="form-group"><label>用户名</label><input v-model="form.username" class="form-control" /></div>
          <div class="form-group"><label>姓名</label><input v-model="form.display_name" class="form-control" /></div>
        </div>
        <div class="form-row">
          <div class="form-group"><label>邮箱</label><input v-model="form.email" class="form-control" /></div>
          <div class="form-group"><label>密码</label><input v-model="form.password" type="password" class="form-control" /></div>
        </div>
        <button class="btn btn-primary" @click="createUser">创建用户</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api.js'

const users = ref([])
const loading = ref(true)
const form = ref({ username: '', email: '', password: '', display_name: '' })

async function fetch() {
  loading.value = true
  const rolesMap = {}
  const roles = (await api.get('/roles')).data
  for (const r of roles) rolesMap[r.name] = r.label

  // 从种子数据预填充
  const demoUsers = [
    { username: 'eng1', display_name: '张工', email: 'eng1@example.com', roles: ['engineering'] },
    { username: 'qc1', display_name: '李质检', email: 'qc1@example.com', roles: ['qc'] },
    { username: 'wh1', display_name: '王仓储', email: 'wh1@example.com', roles: ['warehouse'] },
    { username: 'pur1', display_name: '赵采购', email: 'pur1@example.com', roles: ['purchase'] },
    { username: 'fin1', display_name: '孙财务', email: 'fin1@example.com', roles: ['finance'] },
    { username: 'admin', display_name: '系统管理员', email: 'admin@example.com', roles: ['engineering', 'qc', 'warehouse', 'purchase', 'finance'] },
  ]
  users.value = demoUsers.map((u, i) => ({ ...u, id: i + 1, is_active: true }))
  loading.value = false
}

async function createUser() {
  try {
    await api.post('/auth/users', form.value)
    form.value = { username: '', email: '', password: '', display_name: '' }
    fetch()
    alert('用户创建成功')
  } catch (e) {
    alert(e.response?.data?.detail || '创建失败')
  }
}

onMounted(fetch)
</script>
