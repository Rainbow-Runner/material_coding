<template>
  <div>
    <div class="page-header">
      <div><h2>物料列表</h2><div class="subtitle">所有物料编码</div></div>
      <router-link to="/items/new" class="btn btn-primary">➕ 新建物料</router-link>
    </div>

    <div class="card">
      <div class="card-body">
        <div class="flex gap-4 items-center mb-4" style="flex-wrap:wrap">
          <input v-model="filters.search" class="form-control" style="max-width:300px" placeholder="搜索编码/描述..." @input="fetchItems" />
          <select v-model="filters.status" class="form-control" style="max-width:160px" @change="fetchItems">
            <option value="">全部状态</option>
            <option v-for="(l,k) in statusLabels" :key="k" :value="k">{{ l }}</option>
          </select>
          <select v-model="filters.category_id" class="form-control" style="max-width:160px" @change="fetchItems">
            <option value="">全部大类</option>
            <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </div>

        <div v-if="loading" class="loading">加载中...</div>
        <div v-else-if="!items.length" class="empty-state"><p>暂无物料数据</p></div>
        <div v-else class="table-wrap">
          <table>
            <thead><tr>
              <th>编码</th><th>描述</th><th>物料大类</th><th>状态</th><th>创建人</th><th>创建时间</th><th></th>
            </tr></thead>
            <tbody>
              <tr v-for="item in items" :key="item.id">
                <td><router-link :to="`/items/${item.id}`" style="font-family:monospace;font-weight:600">{{ item.item_code }}</router-link></td>
                <td style="max-width:250px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ item.description }}</td>
                <td>{{ item.category_name }}</td>
                <td><StatusBadge :status="item.status" /></td>
                <td>{{ item.creator_name }}</td>
                <td style="font-size:12px;color:var(--gray-400)">{{ formatDate(item.created_at) }}</td>
                <td class="actions">
                  <router-link :to="`/items/${item.id}`" class="btn btn-sm btn-secondary">查看</router-link>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import StatusBadge from '../components/StatusBadge.vue'
import api from '../api.js'

const statusLabels = {
  draft: '草稿', engineering_done: '工程部完成', qc_done: '质检部完成',
  warehouse_done: '仓储部完成', purchase_done: '采购部完成', finance_done: '财务部完成',
  approved: '已批准', rejected: '已驳回',
}
const items = ref([])
const categories = ref([])
const loading = ref(false)
const filters = ref({ search: '', status: '', category_id: '' })

async function fetchItems() {
  loading.value = true
  try {
    const params = {}
    if (filters.value.status) params.status = filters.value.status
    if (filters.value.category_id) params.category_id = filters.value.category_id
    const res = await api.get('/items', { params })
    let data = res.data
    if (filters.value.search) {
      const q = filters.value.search.toLowerCase()
      data = data.filter(i => (i.item_code || '').toLowerCase().includes(q) || (i.description || '').toLowerCase().includes(q))
    }
    items.value = data
  } catch {} finally { loading.value = false }
}

onMounted(() => {
  api.get('/categories').then(res => { categories.value = res.data })
  fetchItems()
})

function formatDate(d) { return d ? d.slice(0, 16).replace('T', ' ') : '' }
</script>
