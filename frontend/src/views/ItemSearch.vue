<template>
  <div>
    <div class="page-header">
      <div><h2>物料查询</h2><div class="subtitle">搜索和筛选已入库的物料数据</div></div>
      <router-link to="/items/new" class="btn btn-primary">➕ 新建物料</router-link>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="card-body">
        <div class="form-row" style="align-items:flex-end">
          <div class="form-group" style="flex:2">
            <label>全文搜索</label>
            <input v-model="filters.q" class="form-control" placeholder="搜索 2nd Item Number / 描述..." @keyup.enter="doSearch" />
          </div>
          <div class="form-group" style="flex:1">
            <label>状态</label>
            <select v-model="filters.status" class="form-control" @change="doSearch">
              <option value="">全部状态</option>
              <option v-for="(l,k) in statusLabels" :key="k" :value="k">{{ l }}</option>
            </select>
          </div>
          <div class="form-group" style="flex:1">
            <label>物料大类</label>
            <select v-model="filters.category_id" class="form-control" @change="doSearch">
              <option value="">全部大类</option>
              <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
            </select>
          </div>
          <button class="btn btn-primary" @click="doSearch" :disabled="loading">搜索</button>
        </div>

        <div v-if="propertyDefs.length" style="margin-top:12px">
          <div style="font-size:12px;color:var(--gray-500);cursor:pointer" @click="showAttrFilters = !showAttrFilters">
            {{ showAttrFilters ? '收起属性过滤' : '展开属性过滤' }} ▾
          </div>
          <div v-if="showAttrFilters" class="flex gap-2" style="flex-wrap:wrap;margin-top:8px">
            <div v-for="pd in propertyDefs.slice(0, 20)" :key="pd.id" class="form-group" style="flex:0 0 180px;margin-bottom:4px">
              <label style="font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" :title="pd.display_name">{{ pd.display_name }}</label>
              <input v-model="attrFilters[pd.column_name]" class="form-control" style="font-size:12px;height:30px" :placeholder="pd.display_name" @input="doSearch" />
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-body">
        <div v-if="loading" class="loading">加载中...</div>
        <div v-else-if="!result.items?.length" class="empty-state"><p>无匹配结果</p></div>
        <template v-else>
          <div style="font-size:13px;color:var(--gray-500);margin-bottom:8px">共 {{ result.total }} 条，第 {{ result.page }} / {{ totalPages }} 页</div>
          <div class="table-wrap">
            <table>
              <thead><tr>
                <th>2nd Item Number</th>
                <th>中文描述</th>
                <th>英文描述</th>
                <th>状态</th>
                <th></th>
              </tr></thead>
              <tbody>
                <tr v-for="item in result.items" :key="item.id">
                  <td><router-link :to="`/items/${item.id}`" style="font-family:monospace;font-weight:600">{{ item.attributes?._2nd_Item_Number || item.internal_code }}</router-link></td>
                  <td style="max-width:250px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ item.description || '-' }}</td>
                  <td style="max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--gray-500)">{{ item.description_en || '-' }}</td>
                  <td><StatusBadge :status="item.status" /></td>
                  <td class="actions">
                    <router-link :to="`/items/${item.id}`" class="btn btn-sm btn-secondary">查看</router-link>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="totalPages > 1" class="flex items-center gap-2" style="justify-content:center;margin-top:16px">
            <button class="btn btn-sm btn-secondary" :disabled="result.page <= 1" @click="goPage(result.page - 1)">上一页</button>
            <span style="font-size:13px;color:var(--gray-500)">{{ result.page }} / {{ totalPages }}</span>
            <button class="btn btn-sm btn-secondary" :disabled="result.page >= totalPages" @click="goPage(result.page + 1)">下一页</button>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import StatusBadge from '../components/StatusBadge.vue'
import api from '../api.js'

const statusLabels = {
  draft: '草稿', engineering_done: '工程部完成', qc_done: '质检部完成',
  warehouse_done: '仓储部完成', purchase_done: '采购部完成', finance_done: '财务部完成',
  strategic_purchase_done: '战略采购部完成', execution_purchase_done: '执行采购部完成',
  logistics_done: '物流部完成', pmc_done: 'PMC部完成', project_done: '项目部完成',
  approved: '已批准', rejected: '已驳回',
}

const loading = ref(false)
const categories = ref([])
const propertyDefs = ref([])
const result = ref({ items: [], total: 0, page: 1, per_page: 20 })
const showAttrFilters = ref(false)
const attrFilters = reactive({})

const filters = reactive({ q: '', status: '', category_id: '' })

const totalPages = computed(() => Math.max(1, Math.ceil(result.value.total / result.value.per_page)))

async function doSearch() {
  loading.value = true
  try {
    const params = { page: result.value.page, per_page: result.value.per_page }
    if (filters.q) params.q = filters.q
    if (filters.status) params.status = filters.status
    if (filters.category_id) params.category_id = filters.category_id
    const res = await api.get('/items/search', { params })
    result.value = res.data
  } catch {} finally { loading.value = false }
}

function goPage(p) {
  result.value.page = p
  doSearch()
}

function formatDate(d) { return d ? d.slice(0, 16).replace('T', ' ') : '' }

onMounted(async () => {
  categories.value = (await api.get('/categories')).data
  propertyDefs.value = (await api.get('/property-defs')).data
  doSearch()
})
</script>