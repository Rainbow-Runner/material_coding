<template>
  <div>
    <div class="page-header">
      <div><h2>{{ editing ? '编辑物料' : '新建物料' }}</h2>
        <div class="subtitle">{{ editing ? '编辑物料属性信息' : '创建新物料并自动生成编码' }}</div>
      </div>
      <div v-if="editing">
        <StatusBadge :status="item.status" />
      </div>
    </div>

    <div v-if="error" style="padding:12px 16px;background:#fde8e8;border-radius:var(--radius);margin-bottom:16px;color:#bf3c3c;font-size:13px">{{ error }}</div>

    <div class="card" style="margin-bottom:16px">
      <div class="card-body">
        <div class="form-row">
          <div class="form-group">
            <label>物料大类</label>
            <select v-model="form.category_id" class="form-control" :disabled="editing" @change="onCategoryChange">
              <option value="">请选择物料大类</option>
              <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.code }} - {{ c.name }}</option>
            </select>
          </div>
          <div class="form-group">
            <label>物料描述</label>
            <input v-model="form.description" class="form-control" placeholder="如：法兰WN25-150 RF Sch160..." />
          </div>
        </div>
      </div>
    </div>

    <div v-if="form.category_id && codingRule">
      <div class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>编码规则预览</h3></div>
        <div class="card-body">
          <div class="flex items-center gap-4" style="flex-wrap:wrap">
            <div v-for="seg in codingRule.segments" :key="seg.seq" class="segment-card" style="margin-bottom:0">
              <div class="seq">{{ seg.seq }}</div>
              <div class="info">
                <div class="label">{{ seg.label }}</div>
                <div class="desc">{{ segTypeLabel(seg) }}</div>
              </div>
              <div class="preview">{{ segmentPreview(seg) }}</div>
            </div>
          </div>
          <div class="mt-4 flex items-center gap-2">
            <span style="font-size:13px;color:var(--gray-500)">生成编码：</span>
            <span class="code-display" v-if="previewCode">{{ previewCode }}</span>
            <span v-else style="color:var(--gray-400);font-size:13px">请填写属性后自动生成</span>
            <button class="btn btn-sm btn-secondary" @click="previewCodeAction">重新预览</button>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>属性填写</h3></div>
        <div class="card-body">
          <div class="form-row" v-for="(group, gi) in attributeGroups" :key="gi">
            <div class="form-group" v-for="attr in group" :key="attr.key" :style="{flex:1}">
              <label>{{ attr.label }}
                <span v-if="attr.required" style="color:#e85555">*</span>
                <span v-if="!attr.editable" style="color:var(--gray-400);font-size:11px;margin-left:4px">(只读)</span>
              </label>
              <select v-if="attr.type === 'select'" v-model="form.attributes[attr.key]" class="form-control" :disabled="!attr.editable" @change="previewCodeAction">
                <option value="">请选择</option>
                <option v-for="opt in attr.options" :key="opt" :value="opt">{{ opt }}</option>
              </select>
              <input v-else v-model="form.attributes[attr.key]" class="form-control" :disabled="!attr.editable" @input="previewCodeAction" :placeholder="'请输入' + attr.label" />
              <div v-if="segmentHelp[attr.key]" style="font-size:11px;color:var(--gray-400);margin-top:2px">
                ↳ 编码段：{{ segmentHelp[attr.key] }}
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="flex gap-2" style="justify-content:flex-end">
        <button class="btn btn-secondary" @click="$router.push('/items')">取消</button>
        <button class="btn btn-primary" @click="saveItem" :disabled="saving">
          {{ saving ? '保存中...' : (editing ? '保存属性' : '创建物料') }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth.js'
import StatusBadge from '../components/StatusBadge.vue'
import api from '../api.js'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const editing = ref(false)
const item = ref({})
const categories = ref([])
const codingRule = ref(null)
const lookups = ref({})
const previewCode = ref('')
const error = ref('')
const saving = ref(false)

const form = reactive({
  category_id: '',
  description: '',
  attributes: {},
})

const attributeGroups = computed(() => {
  if (!codingRule.value) return []
  const group = []
  const row = []
  for (const seg of codingRule.value.segments) {
    if (seg.segment_type === 'fixed' || seg.segment_type === 'autonum') continue
    const fieldDef = getFieldDef(seg)
    row.push(fieldDef)
    if (row.length >= 3) { group.push([...row]); row.length = 0 }
  }
  if (row.length) group.push(row)
  return group
})

const segmentHelp = computed(() => {
  const h = {}
  if (!codingRule.value) return h
  for (const seg of codingRule.value.segments) {
    const key = seg.source_field || seg.label
    if (key) h[key] = `${seg.label} (${seg.seq}码段)`
  }
  return h
})

function segTypeLabel(seg) {
  const map = { fixed: '固定值', field: '用户输入', lookup: '选项映射', autonum: '自动流水' }
  return map[seg.segment_type] || seg.segment_type
}

function getFieldDef(seg) {
  const key = seg.source_field || seg.label
  const isEditable = !editing.value || item.value.editable_attrs?.includes(key)
  let type = 'text'
  let options = []

  if (seg.segment_type === 'lookup' && seg.lookup_table) {
    type = 'select'
    options = (lookups.value[seg.lookup_table] || []).map(r => r.display_value)
  }
  if (seg.max_length > 0) type = 'text'

  return { key, label: seg.label, type, options, required: true, editable: isEditable }
}

function segmentPreview(seg) {
  if (seg.segment_type === 'fixed') return seg.fixed_value
  const key = seg.source_field || seg.label
  const val = form.attributes[key]
  if (!val) return seg.segment_type === 'lookup' ? 'XX' : '?'.repeat(seg.max_length || 2)
  if (seg.segment_type === 'lookup') {
    const tbl = lookups.value[seg.lookup_table] || []
    const row = tbl.find(r => r.display_value === val)
    return row ? row.code_value : 'XX'
  }
  if (seg.segment_type === 'field' && seg.max_length) {
    return val.toString().padStart(seg.max_length, seg.pad_char || '0').slice(0, seg.max_length)
  }
  return val
}

async function previewCodeAction() {
  if (!form.category_id) return
  try {
    const attrs = Object.entries(form.attributes).map(([k, v]) => ({ attr_key: k, attr_value: v || '' }))
    const res = await api.post('/items/preview-code', { category_id: form.category_id, attributes: attrs })
    previewCode.value = res.data.item_code
  } catch { previewCode.value = '' }
}

async function onCategoryChange() {
  form.attributes = {}
  previewCode.value = ''
  if (!form.category_id) { codingRule.value = null; return }
  const [ruleRes, catRes, lookRes] = await Promise.all([
    api.get(`/coding-rules/by-category/${form.category_id}`).catch(() => null),
    api.get('/lookups'),
    null
  ])
  codingRule.value = ruleRes?.data || null
  const allLookups = {}
  for (const tbl of lookRes?.data || []) {
    if (tbl.rows) allLookups[tbl.table_name] = tbl.rows
  }
  lookups.value = allLookups
  if (codingRule.value) previewCodeAction()
}

async function saveItem() {
  saving.value = true; error.value = ''
  const attrs = Object.entries(form.attributes)
    .filter(([, v]) => v)
    .map(([k, v]) => ({ attr_key: k, attr_value: v }))

  try {
    if (editing.value) {
      await api.put(`/items/${route.params.id}/attributes`, attrs)
    } else {
      const res = await api.post('/items', {
        category_id: form.category_id,
        description: form.description,
        attributes: attrs,
      })
      router.push(`/items/${res.data.id}`)
      return
    }
    router.push(`/items/${route.params.id}`)
  } catch (e) {
    error.value = e.response?.data?.detail || '保存失败'
  } finally { saving.value = false }
}

onMounted(async () => {
  categories.value = (await api.get('/categories')).data
  if (route.params.id) {
    editing.value = true
    const res = await api.get(`/items/${route.params.id}`)
    item.value = res.data
    form.category_id = item.value.category_id
    form.description = item.value.description || ''
    for (const a of item.value.attributes) {
      form.attributes[a.attr_key] = a.attr_value || ''
    }
    await onCategoryChange()
  }
})
</script>
