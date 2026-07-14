<template>
  <div>
    <div class="page-header">
      <div><h2>我的待办</h2><div class="subtitle">按当前角色显示可处理的物料属性任务</div></div>
    </div>

    <div class="card">
      <div class="card-body" v-if="loading">加载中...</div>
      <div v-else-if="!tasks.length" class="card-body"><div class="empty-state"><p>暂无待办任务</p></div></div>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr><th>任务</th><th>角色</th><th>可编辑字段</th><th>激活时间</th><th></th></tr>
          </thead>
          <tbody>
            <tr v-for="task in tasks" :key="task.id">
              <td>
                <strong>{{ task.node_name }}</strong>
                <div class="text-muted" style="font-size:12px">物料 #{{ task.item_id }}</div>
              </td>
              <td>{{ task.role_name }}</td>
              <td>
                <span v-for="key in task.editable_attrs" :key="key" class="status-badge status-draft" style="margin-right:4px">
                  {{ attrLabel(key) }}
                </span>
              </td>
              <td>{{ task.activated_at?.slice(0,16).replace('T',' ') }}</td>
              <td class="actions">
                <router-link class="btn btn-sm btn-secondary" :to="`/items/${task.item_id}`">查看</router-link>
                <router-link class="btn btn-sm btn-primary" :to="`/tasks/${task.id}/process`">处理</router-link>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api.js'

const tasks = ref([])
const loading = ref(true)
const propDefMap = ref({})

function attrLabel(key) {
  return propDefMap.value[key] || key
}

onMounted(async () => {
  try {
    const [taskRes, propRes] = await Promise.all([
      api.get('/workflow/tasks/my'),
      api.get('/property-defs', { params: { exclude_coding: true } }),
    ])
    tasks.value = taskRes.data || []
    propDefMap.value = Object.fromEntries((propRes.data || []).map(pd => [pd.column_name, pd.display_name]))
  } finally {
    loading.value = false
  }
})
</script>
