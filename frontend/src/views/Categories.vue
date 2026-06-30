<template>
  <div>
    <div class="page-header">
      <div><h2>物料大类</h2><div class="subtitle">管理物料分类及其编码</div></div>
      <button class="btn btn-primary" @click="showModal = true; form.code = ''; form.name = ''; codeError = ''">新增大类</button>
    </div>
    <div class="card">
      <div class="card-body" v-if="loading">加载中...</div>
      <div v-else-if="!items.length" class="card-body"><div class="empty-state"><p>暂无数据</p></div></div>
      <div v-else class="table-wrap">
        <table>
          <thead><tr><th>编码</th><th>名称</th><th>父级</th><th>编码规则</th><th></th></tr></thead>
          <tbody>
            <tr v-for="cat in items" :key="cat.id">
              <td style="font-family:monospace;font-weight:600">{{ cat.code }}</td>
              <td>{{ cat.name }}</td>
              <td><span class="text-muted">{{ cat.parent?.name || '-' }}</span></td>
              <td><router-link :to="'/coding-rules'" class="btn btn-sm btn-secondary">配置规则</router-link></td>
              <td class="actions"><button class="btn btn-sm btn-danger" @click="del(cat.id)">删除</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="showModal" class="modal-overlay" @click.self="showModal=false">
      <div class="modal">
        <div class="modal-header"><h3>新增物料大类</h3><button class="btn btn-sm btn-secondary" @click="showModal=false">✕</button></div>
        <div class="modal-body">
          <div class="form-group">
            <label>编码</label>
            <input v-model="form.code" class="form-control" :class="{ 'input-error': codeError }" placeholder="如 GF" @input="codeError = validateCode(form.code)" />
            <span v-if="codeError" class="field-err">{{ codeError }}</span>
          </div>
          <div class="form-group"><label>名称</label><input v-model="form.name" class="form-control" placeholder="如 法兰" /></div>
        </div>
        <div class="modal-footer">
          <button class="btn btn-secondary" @click="showModal=false">取消</button>
          <button class="btn btn-primary" @click="save" :disabled="!form.code || !form.name || !!codeError">保存</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api.js'

const items = ref([])
const loading = ref(true)
const showModal = ref(false)
const form = ref({ code: '', name: '' })
const codeError = ref('')

const CATEGORY_CODE_RE = /^[A-Z0-9]{1,10}$/

function validateCode(v) {
  return !v || CATEGORY_CODE_RE.test(v) ? '' : '仅允许1-10位大写字母和数字'
}

async function fetch() {
  loading.value = true
  items.value = (await api.get('/categories')).data
  loading.value = false
}
async function save() {
  await api.post('/categories', form.value)
  showModal.value = false; form.value = { code: '', name: '' }; fetch()
}
async function del(id) {
  if (!confirm('确认删除？')) return
  // Note: Add delete endpoint if needed, or just refresh
  fetch()
}
onMounted(fetch)
</script>
