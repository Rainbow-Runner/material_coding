<template>
  <div>
    <div class="page-header">
      <div>
        <h2>首页</h2>
        <div class="subtitle">欢迎回来，{{ auth.displayName }}</div>
      </div>
    </div>

    <div class="flex gap-4 mb-4">
      <div class="card" style="flex:1"><div class="card-body" style="text-align:center">
        <div style="font-size:32px;font-weight:700;color:var(--primary)">{{ stats.total }}</div>
        <div style="font-size:12px;color:var(--gray-400);margin-top:4px">物料总数</div>
      </div></div>
      <div class="card" style="flex:1"><div class="card-body" style="text-align:center">
        <div style="font-size:32px;font-weight:700;color:#e8a317">{{ stats.draft }}</div>
        <div style="font-size:12px;color:var(--gray-400);margin-top:4px">待处理</div>
      </div></div>
      <div class="card" style="flex:1"><div class="card-body" style="text-align:center">
        <div style="font-size:32px;font-weight:700;color:#28a745">{{ stats.approved }}</div>
        <div style="font-size:12px;color:var(--gray-400);margin-top:4px">已完成</div>
      </div></div>
      <div class="card" style="flex:1"><div class="card-body" style="text-align:center">
        <div style="font-size:32px;font-weight:700;color:var(--gray-500)">{{ stats.categories }}</div>
        <div style="font-size:12px;color:var(--gray-400);margin-top:4px">物料大类</div>
      </div></div>
    </div>

    <div class="card">
      <div class="card-header">
        <h3>最近物料</h3>
        <router-link to="/items" class="btn btn-sm btn-secondary">查看全部</router-link>
      </div>
      <div class="card-body" v-if="items.length">
        <table>
          <thead><tr><th>编码</th><th>描述</th><th>大类</th><th>状态</th><th>创建时间</th><th></th></tr></thead>
          <tbody>
            <tr v-for="item in items" :key="item.id">
              <td><router-link :to="`/items/${item.id}`" style="font-family:monospace;font-weight:600">{{ item.item_code }}</router-link></td>
              <td style="max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ item.description }}</td>
              <td>{{ item.category_name }}</td>
              <td><StatusBadge :status="item.status" /></td>
              <td style="font-size:12px;color:var(--gray-400)">{{ formatDate(item.created_at) }}</td>
              <td class="actions"><router-link :to="`/items/${item.id}`" class="btn btn-sm btn-secondary">查看</router-link></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="card-body"><div class="empty-state"><p>暂无物料数据</p></div></div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useAuthStore } from '../stores/auth.js'
import StatusBadge from '../components/StatusBadge.vue'
import api from '../api.js'

const auth = useAuthStore()
const items = ref([])
const stats = ref({ total: 0, draft: 0, approved: 0, categories: 0 })

onMounted(async () => {
  try {
    const [itemsRes, catsRes] = await Promise.all([
      api.get('/items'), api.get('/categories')
    ])
    items.value = itemsRes.data.slice(0, 10)
    stats.value.categories = catsRes.data.length
    stats.value.total = itemsRes.data.length
    stats.value.draft = itemsRes.data.filter(i => i.status === 'draft' || i.status === 'engineering_done').length
    stats.value.approved = itemsRes.data.filter(i => i.status === 'approved').length
  } catch {}
})
function formatDate(d) { return d ? d.slice(0, 16).replace('T', ' ') : '' }
</script>
