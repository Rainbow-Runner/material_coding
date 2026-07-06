<template>
  <div>
    <div class="page-header">
      <div><h2>批量生成物料</h2><div class="subtitle">按编码规则批量创建物料行，并自动启动绑定流程</div></div>
      <button class="btn btn-primary" @click="addRow">添加行</button>
    </div>

    <div class="card">
      <div class="card-body">
        <div class="table-wrap">
          <table>
            <thead><tr><th style="width:220px">物料大类</th><th>属性 JSON</th><th style="width:80px"></th></tr></thead>
            <tbody>
              <tr v-for="(row, idx) in rows" :key="row.key">
                <td>
                  <select v-model="row.category_id" class="form-control">
                    <option value="">请选择</option>
                    <option v-for="cat in categories" :key="cat.id" :value="cat.id">{{ cat.code }} - {{ cat.name }}</option>
                  </select>
                </td>
                <td>
                  <textarea v-model="row.attributesText" class="form-control mono" rows="3"></textarea>
                </td>
                <td><button class="btn btn-sm btn-danger" @click="rows.splice(idx,1)" :disabled="rows.length === 1">删除</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="flex gap-2 mt-3" style="justify-content:flex-end">
          <button class="btn btn-secondary" @click="fillExample">填入示例</button>
          <button class="btn btn-primary" @click="submit" :disabled="submitting">{{ submitting ? '提交中...' : '批量创建' }}</button>
        </div>
      </div>
    </div>

    <div v-if="result" class="card" style="margin-top:16px">
      <div class="card-header"><h3>创建结果</h3></div>
      <div class="card-body">
        <div class="detail-grid" style="grid-template-columns:repeat(auto-fit,minmax(160px,1fr));margin-bottom:12px">
          <div class="detail-item"><div class="label">总数</div><div class="value">{{ result.total }}</div></div>
          <div class="detail-item"><div class="label">成功</div><div class="value">{{ result.created }}</div></div>
          <div class="detail-item"><div class="label">物料 ID</div><div class="value">{{ result.item_ids?.join(', ') || '-' }}</div></div>
        </div>
        <div v-if="result.errors?.length">
          <div class="text-muted" style="margin-bottom:6px">失败明细</div>
          <div v-for="err in result.errors" :key="err" style="padding:8px 10px;background:#fde8e8;color:#bf3c3c;border-radius:var(--radius);margin-bottom:6px">{{ err }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import api from '../api.js'

const categories = ref([])
const rows = ref([newRow()])
const result = ref(null)
const submitting = ref(false)

function newRow() {
  return {
    key: Math.random().toString(36).slice(2),
    category_id: '',
    attributesText: '{}',
  }
}

function addRow() {
  rows.value.push(newRow())
}

function fillExample() {
  const gf = categories.value.find(c => c.code === 'GF') || categories.value[0]
  if (!gf) return
  rows.value = [1, 2, 3].map(i => ({
    key: Math.random().toString(36).slice(2),
    category_id: gf.id,
    attributesText: JSON.stringify({
      flange_type: '对焊法兰',
      dn: String(40 + i * 5),
      pressure: '25',
      seal_face: '突面',
      material: 'A350 LF2 CL.1',
    }, null, 2),
  }))
}

async function submit() {
  submitting.value = true
  try {
    const items = rows.value.map((row, idx) => {
      if (!row.category_id) throw new Error(`第 ${idx + 1} 行未选择物料大类`)
      return {
        category_id: Number(row.category_id),
        attributes: JSON.parse(row.attributesText || '{}'),
      }
    })
    result.value = (await api.post('/items/batch', { items })).data
  } catch (e) {
    alert(e.response?.data?.detail || e.message || '批量创建失败')
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  categories.value = (await api.get('/categories')).data || []
})
</script>

<style scoped>
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size:12px; }
</style>
