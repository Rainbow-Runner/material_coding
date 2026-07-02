<template>
  <div>
    <div class="page-header">
      <div><h2>数据导入</h2><div class="subtitle">从 CSV 文件批量导入物料属性数据</div></div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="card-body">
        <div
          class="drop-zone"
          :class="{ 'drop-active': dragging }"
          @dragenter.prevent="dragging = true"
          @dragover.prevent="dragging = true"
          @dragleave.prevent="dragging = false"
          @drop.prevent="onDrop"
        >
          <div v-if="!file">
            <div style="font-size:36px;margin-bottom:8px">📥</div>
            <div style="font-weight:600;margin-bottom:4px">拖拽 CSV 文件到此处</div>
            <div style="font-size:13px;color:var(--gray-400)">或 <label class="btn btn-sm btn-primary" style="cursor:pointer">点击选择文件<input type="file" accept=".csv" @change="onFileChange" style="display:none" /></label></div>
          </div>
          <div v-else>
            <div style="font-size:36px;margin-bottom:8px">📄</div>
            <div style="font-weight:600">{{ file.name }}</div>
            <div style="font-size:13px;color:var(--gray-400)">{{ (file.size / 1024).toFixed(1) }} KB</div>
            <button class="btn btn-sm btn-secondary" @click="clearFile" style="margin-top:8px">重新选择</button>
          </div>
        </div>
      </div>
    </div>

    <div v-if="preview.length" class="card" style="margin-bottom:16px">
      <div class="card-header"><h3>数据预览（前 {{ preview.length }} 行）</h3></div>
      <div class="card-body">
        <div class="table-wrap" style="max-height:400px;overflow:auto">
          <table>
            <thead><tr>
              <th v-for="h in previewHeaders" :key="h" style="font-size:11px;white-space:nowrap">{{ h }}</th>
            </tr></thead>
            <tbody>
              <tr v-for="(row, ri) in preview" :key="ri">
                <td v-for="(cell, ci) in row" :key="ci" style="font-size:12px;white-space:nowrap;max-width:150px;overflow:hidden;text-overflow:ellipsis">{{ cell }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div v-if="result" class="card" style="margin-bottom:16px">
      <div class="card-body">
        <div v-if="importing" class="loading" style="padding:24px">
          <div class="spinner"></div>
          <div style="margin-top:8px">正在导入 {{ preview.length }} 条数据...</div>
        </div>
        <div v-else>
          <div style="font-size:16px;font-weight:600;color:var(--success)">✅ 导入完成</div>
          <div style="margin-top:8px;font-size:13px">
            <div>共处理: {{ result.total }} 条</div>
            <div>成功导入: {{ result.created }} 条</div>
            <div v-if="result.errors?.length" style="color:#e74c3c">错误: {{ result.errors.length }} 条</div>
          </div>
          <div v-if="result.errors?.length" style="margin-top:8px;max-height:200px;overflow:auto;font-size:12px;color:#e74c3c">
            <div v-for="(err, i) in result.errors" :key="i">{{ err }}</div>
          </div>
        </div>
      </div>
    </div>

    <div v-if="file && !result" class="flex gap-2" style="justify-content:flex-end">
      <button class="btn btn-secondary" @click="clearFile">取消</button>
      <button class="btn btn-primary" @click="startImport" :disabled="importing">{{ importing ? '导入中...' : '开始导入' }}</button>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import api from '../api.js'

const dragging = ref(false)
const file = ref(null)
const preview = ref([])
const previewHeaders = ref([])
const importing = ref(false)
const result = ref(null)

function parseCSV(text) {
  const lines = []
  const reader = new FileReader()
  // Parse simple CSV (no quoted commas for preview)
  const rows = text.split('\n').filter(r => r.trim())
  return rows.map(r => r.split(','))
}

function onDrop(e) {
  dragging.value = false
  const f = e.dataTransfer.files[0]
  if (f && f.name.endsWith('.csv')) handleFile(f)
}

function onFileChange(e) {
  const f = e.target.files[0]
  if (f) handleFile(f)
}

function handleFile(f) {
  file.value = f
  result.value = null
  const reader = new FileReader()
  reader.onload = (e) => {
    const text = e.target.result
    const rows = text.split('\n').filter(r => r.trim())
    previewHeaders.value = rows[0] ? rows[0].split(',').map(h => h.trim()) : []
    preview.value = rows.slice(2, 7).map(r => r.split(',').map(c => c.trim()))
  }
  reader.readAsText(f)
}

function clearFile() {
  file.value = null
  preview.value = []
  previewHeaders.value = []
  result.value = null
}

async function startImport() {
  importing.value = true
  try {
    const formData = new FormData()
    formData.append('file', file.value)
    const res = await api.post('/items/import/csv', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    result.value = res.data
  } catch (e) {
    result.value = { total: 0, created: 0, errors: [e.response?.data?.detail || '导入失败'] }
  } finally { importing.value = false }
}
</script>

<style scoped>
.drop-zone {
  border: 2px dashed var(--gray-300);
  border-radius: var(--radius);
  padding: 48px 24px;
  text-align: center;
  cursor: pointer;
  transition: all 0.2s;
}
.drop-zone:hover, .drop-zone.drop-active {
  border-color: var(--primary);
  background: var(--primary-light);
}
.spinner {
  width: 32px; height: 32px;
  border: 3px solid var(--gray-200);
  border-top-color: var(--primary);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
  margin: 0 auto;
}
@keyframes spin { to { transform: rotate(360deg); } }
</style>