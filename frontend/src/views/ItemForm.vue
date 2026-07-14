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
            <select v-model="form.category_id" class="form-control" :disabled="editing" @change="onCategoryChange(true)">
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

    <template v-if="!editing && form.category_id && codingRule">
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
                <span v-if="attr.locked" style="color:#bf3c3c;font-size:11px;margin-left:4px">(已锁定)</span>
                <span v-if="!attr.editable" style="color:var(--gray-400);font-size:11px;margin-left:4px">(只读)</span>
              </label>
              <select v-if="attr.type === 'select'" v-model="form.coding_attributes[attr.key]" class="form-control" :disabled="!attr.editable" @change="previewCodeAction">
                <option value="">请选择</option>
                <option v-for="opt in attr.options" :key="opt" :value="opt">{{ opt }}</option>
              </select>
              <input v-else v-model="form.coding_attributes[attr.key]" class="form-control" :disabled="!attr.editable" @input="previewCodeAction" :placeholder="'请输入' + attr.label" />
              <div v-if="segmentHelp[attr.key]" style="font-size:11px;color:var(--gray-400);margin-top:2px">
                ↳ 编码段：{{ segmentHelp[attr.key] }}
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px" v-if="previewCode">
        <div class="card-header"><h3>自动生成的描述</h3></div>
        <div class="card-body">
          <div style="display:flex;gap:16px">
            <div style="flex:1">
              <div style="padding:8px 12px;background:var(--gray-50);border-radius:var(--radius);font-size:13px;font-family:monospace;color:#16a085;margin-bottom:8px">
                {{ previewDescription }}
              </div>
              <div class="form-group">
                <label>中文物料描述 (可手动编辑覆盖)</label>
                <textarea v-model="form.description" class="form-control" placeholder="自动生成后可按需修改..." rows="2"></textarea>
              </div>
            </div>
            <div style="flex:1">
              <div style="padding:8px 12px;background:var(--gray-50);border-radius:var(--radius);font-size:13px;font-family:monospace;color:#2980b9;margin-bottom:8px">
                {{ previewDescriptionEn }}
              </div>
              <div class="form-group">
                <label>English Description (overridable)</label>
                <textarea v-model="form.description_en" class="form-control" placeholder="Auto-generated, editable..." rows="2"></textarea>
              </div>
            </div>
          </div>
          <div v-if="editing" class="mt-2">
            <button class="btn btn-sm btn-secondary" @click="regenerateDescription" :disabled="regenerating">
              {{ regenerating ? '重新生成中...' : '🔄 重新生成描述' }}
            </button>
          </div>
        </div>
      </div>

    </template>

    <div v-if="editing" class="card" style="margin-bottom:16px">
      <div class="card-header"><h3>业务属性填写</h3></div>
      <div class="card-body">
        <div v-if="!attributeGroups.length" class="text-muted" style="font-size:13px">当前任务没有可编辑业务字段</div>
        <div class="form-row" v-for="(group, gi) in attributeGroups" :key="gi">
          <div class="form-group" v-for="attr in group" :key="attr.key" :style="{flex:1}">
            <label>{{ attr.label }}
              <span v-if="attr.required" style="color:#e85555">*</span>
              <span v-if="attr.locked" style="color:#bf3c3c;font-size:11px;margin-left:4px">(已锁定)</span>
              <span v-if="!attr.editable" style="color:var(--gray-400);font-size:11px;margin-left:4px">(只读)</span>
            </label>
            <input v-model="form.attributes[attr.key]" class="form-control" :disabled="!attr.editable" :placeholder="'请输入' + attr.label" />
          </div>
        </div>
      </div>
    </div>

    <div class="flex gap-2" style="justify-content:flex-end">
      <button class="btn btn-secondary" @click="$router.push('/items')">取消</button>
      <button class="btn btn-secondary" v-if="taskId" @click="completeTask" :disabled="saving">
        完成任务
      </button>
      <button class="btn btn-primary" @click="saveItem" :disabled="saving || (!editing && !previewCode)">
        {{ saving ? '保存中...' : (editing ? '保存属性' : '创建物料') }}
      </button>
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
const previewDescription = ref('')
const previewDescriptionEn = ref('')
const error = ref('')
const saving = ref(false)
const regenerating = ref(false)
const activeTask = ref(null)
const propDefMap = ref({})
const taskId = route.query.task_id || ''

const form = reactive({
  category_id: '',
  description: '',
  description_en: '',
  coding_attributes: {},
  attributes: {},
})

const attributeGroups = computed(() => {
  if (editing.value && activeTask.value) {
    const fields = activeTask.value.editable_attrs || []
    const required = new Set(activeTask.value.required_attrs || [])
    const groups = []
    let row = []
    for (const key of fields) {
      row.push({
        key,
        label: propDefMap.value[key] || key,
        type: 'text',
        options: [],
        required: required.has(key),
        editable: item.value.editable_attrs?.includes(key),
        locked: item.value.locked_attrs?.includes(key),
      })
      if (row.length >= 3) { groups.push([...row]); row = [] }
    }
    if (row.length) groups.push(row)
    return groups
  }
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

  return { key, label: seg.label, type, options, required: true, editable: isEditable, locked: item.value.locked_attrs?.includes(key) }
}

function segmentPreview(seg) {
  if (seg.segment_type === 'fixed') return seg.fixed_value
  const key = seg.source_field || seg.label
  const val = form.coding_attributes[key]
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
    const res = await api.post('/items/preview-code', { category_id: form.category_id, coding_attributes: form.coding_attributes })
    previewCode.value = res.data.item_code
    previewDescription.value = res.data.description || ''
    previewDescriptionEn.value = res.data.description_en || ''
  } catch { previewCode.value = ''; previewDescription.value = ''; previewDescriptionEn.value = '' }
}

async function onCategoryChange(resetAttrs = true) {
  if (resetAttrs) form.coding_attributes = {}
  previewCode.value = ''
  if (!form.category_id) { codingRule.value = null; return }
  const [ruleRes, lookRes] = await Promise.all([
    api.get(`/coding-rules/by-category/${form.category_id}`).catch(() => null),
    api.get('/lookups'),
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
  const attrs = {}
  const sourceAttrs = editing.value ? form.attributes : form.coding_attributes
  for (const [k, v] of Object.entries(sourceAttrs)) {
    if (v) attrs[k] = v
  }

  try {
    if (editing.value) {
      if (taskId) {
        await api.put(`/workflow/tasks/${taskId}/attributes`, { attributes: attrs })
      } else {
        await api.put(`/items/${route.params.id}/attributes`, attrs)
      }
    } else {
      const res = await api.post('/items', {
        category_id: form.category_id,
        description: form.description,
        description_en: form.description_en,
        coding_attributes: attrs,
      })
      router.push(`/items/${res.data.id}`)
      return
    }
    router.push(`/items/${route.params.id}`)
  } catch (e) {
    error.value = e.response?.data?.detail || '保存失败'
  } finally { saving.value = false }
}

async function completeTask() {
  saving.value = true; error.value = ''
  const attrs = {}
  for (const [k, v] of Object.entries(form.attributes)) {
    if (v && activeTask.value?.editable_attrs?.includes(k)) attrs[k] = v
  }
  try {
    await api.put(`/workflow/tasks/${taskId}/attributes`, { attributes: attrs })
    await api.post(`/workflow/tasks/${taskId}/complete`, { comment: `${auth.displayName} 确认` })
    router.push(`/items/${route.params.id}`)
  } catch (e) {
    error.value = e.response?.data?.detail || '完成任务失败'
  } finally { saving.value = false }
}

async function regenerateDescription() {
  regenerating.value = true
  try {
    const res = await api.post(`/items/${route.params.id}/regenerate-description`)
    form.description = res.data.description
    form.description_en = res.data.description_en
  } catch (e) {
    error.value = e.response?.data?.detail || '重新生成描述失败'
  } finally { regenerating.value = false }
}

onMounted(async () => {
  categories.value = (await api.get('/categories')).data
  if (route.params.id) {
    editing.value = true
    const res = await api.get(`/items/${route.params.id}`)
    const propRes = await api.get('/property-defs').catch(() => ({ data: [] }))
    item.value = res.data
    propDefMap.value = Object.fromEntries((propRes.data || []).map(pd => [pd.column_name, pd.display_name]))
    form.category_id = item.value.category_id
    form.description = item.value.description || ''
    form.description_en = item.value.description_en || ''
    form.attributes = { ...(item.value.attributes || {}) }
    if (taskId) {
      activeTask.value = (await api.get(`/workflow/tasks/${taskId}`)).data
    }
  }
})
</script>
