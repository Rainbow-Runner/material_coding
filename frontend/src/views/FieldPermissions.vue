<template>
  <div>
    <div class="page-header"><div><h2>字段权限</h2><div class="subtitle">配置不同角色可编辑的物料属性字段</div></div></div>
    <div class="card">
      <div class="card-body" v-if="loading">加载中...</div>
      <div v-else class="table-wrap">
        <table>
          <thead><tr><th>属性字段</th><th>角色</th><th>必填</th><th>适用大类</th><th></th></tr></thead>
          <tbody>
            <tr v-for="fp in items" :key="fp.id">
              <td><strong>{{ fp.attr_key }}</strong></td>
              <td>{{ fp.role_name }}</td>
              <td>{{ fp.required ? '✓' : '-' }}</td>
              <td><span class="text-muted">{{ fp.category_id ? '指定' : '全局' }}</span></td>
              <td class="actions"><button class="btn btn-sm btn-danger" @click="del(fp.id)">删除</button></td>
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

const items = ref([])
const loading = ref(true)

async function fetch() {
  loading.value = true
  items.value = (await api.get('/field-permissions')).data
  loading.value = false
}
async function del(id) {
  if (!confirm('确认删除？')) return
  await api.delete(`/field-permissions/${id}`)
  fetch()
}
onMounted(fetch)
</script>
