<template>
  <div>
    <div class="page-header">
      <div><h2>码段映射表</h2><div class="subtitle">管理编码规则中使用的查找表</div></div>
      <button class="btn btn-primary" @click="showModal = true">新建映射表</button>
    </div>
    <div class="card">
      <div class="card-body" v-if="loading">加载中...</div>
      <div v-else-if="!tables.length" class="card-body"><div class="empty-state"><p>暂无映射表</p></div></div>
      <template v-else v-for="tbl in tables" :key="tbl.id">
        <div style="padding:16px 20px;border-bottom:1px solid var(--gray-200)">
          <div class="flex items-center justify-between">
            <div><strong>{{ tbl.label }}</strong><span class="text-muted" style="margin-left:8px;font-size:12px">{{ tbl.table_name }}（{{ tbl.rows?.length || 0 }} 项）</span></div>
          </div>
          <div class="mt-2 table-wrap" v-if="tbl.rows?.length">
            <table>
              <thead><tr><th>编码值</th><th>显示值</th><th>默认</th></tr></thead>
              <tbody>
                <tr v-for="row in tbl.rows" :key="row.id">
                  <td style="font-family:monospace;font-weight:600">{{ row.code_value }}</td>
                  <td>{{ row.display_value }}</td>
                  <td>{{ row.is_default ? '✓' : '-' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>
    </div>

    <div v-if="showModal" class="modal-overlay" @click.self="showModal=false">
      <div class="modal" style="width:500px">
        <div class="modal-header"><h3>新建映射表</h3><button class="btn btn-sm btn-secondary" @click="showModal=false">✕</button></div>
        <div class="modal-body">
          <div class="form-group"><label>表名 (英文)</label><input v-model="form.table_name" class="form-control" placeholder="flange_type" /></div>
          <div class="form-group"><label>显示名称</label><input v-model="form.label" class="form-control" placeholder="法兰类型" /></div>
          <div class="form-group"><label>映射行 (每行: 编码值=显示值)</label></div>
          <div v-for="(row, i) in form.rows" :key="i" class="flex gap-2" style="margin-bottom:8px">
            <input v-model="row.code_value" class="form-control" style="flex:1" placeholder="WN" />
            <input v-model="row.display_value" class="form-control" style="flex:2" placeholder="对焊法兰" />
            <button class="btn btn-sm btn-danger" @click="form.rows.splice(i,1)">✕</button>
          </div>
          <button class="btn btn-sm btn-secondary" @click="form.rows.push({code_value:'',display_value:''})">+ 添加行</button>
        </div>
        <div class="modal-footer">
          <button class="btn btn-secondary" @click="showModal=false">取消</button>
          <button class="btn btn-primary" @click="save">保存</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api.js'

const tables = ref([])
const loading = ref(true)
const showModal = ref(false)
const form = ref({ table_name: '', label: '', rows: [] })

async function fetch() {
  loading.value = true
  tables.value = (await api.get('/lookups')).data
  loading.value = false
}
async function save() {
  await api.post('/lookups', form.value)
  showModal.value = false
  form.value = { table_name: '', label: '', rows: [] }
  fetch()
}
onMounted(fetch)
</script>
