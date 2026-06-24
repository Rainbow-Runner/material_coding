<template>
  <div>
    <div class="page-header"><div><h2>工作流配置</h2><div class="subtitle">配置物料状态流转规则</div></div></div>
    <div class="card">
      <div class="card-body" v-if="loading">加载中...</div>
      <div v-else-if="!items.length" class="card-body"><div class="empty-state"><p>暂无流转规则</p></div></div>
      <div v-else class="table-wrap">
        <table>
          <thead><tr><th>来源状态</th><th>目标状态</th><th>执行角色</th><th></th></tr></thead>
          <tbody>
            <tr v-for="wt in items" :key="wt.id">
              <td><StatusBadge :status="wt.from_status" /></td>
              <td>→ <StatusBadge :status="wt.to_status" /></td>
              <td>{{ wt.role_name }}</td>
              <td class="actions"><button class="btn btn-sm btn-danger" @click="del(wt.id)">删除</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import StatusBadge from '../components/StatusBadge.vue'
import api from '../api.js'

const items = ref([])
const loading = ref(true)

async function fetch() {
  loading.value = true
  items.value = (await api.get('/workflow/transitions')).data
  loading.value = false
}
async function del(id) {
  if (!confirm('确认删除？')) return
  await api.delete(`/workflow/transitions/${id}`).catch(() => {})
  fetch()
}
onMounted(fetch)
</script>
