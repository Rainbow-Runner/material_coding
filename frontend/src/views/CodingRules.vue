<template>
  <div>
    <div class="page-header">
      <div><h2>编码规则</h2><div class="subtitle">按物料大类配置分段编码规则，管理码段映射表</div></div>
      <div class="flex gap-2">
        <router-link class="btn btn-secondary" to="/items/batch">批量生成</router-link>
        <button class="btn btn-primary" @click="openCreate">+ 新建编码规则</button>
      </div>
    </div>

    <div v-if="loading" class="loading">加载中...</div>

    <div v-else-if="!rules.length" class="card">
      <div class="card-body"><div class="empty-state"><p>暂无编码规则，请新建</p></div></div>
    </div>

    <div v-else class="card">
      <div v-for="rule in rules" :key="rule.id" style="padding:16px 20px;border-bottom:1px solid var(--gray-200)">
        <div class="flex items-center justify-between">
          <div>
            <strong>{{ rule.rule_name }}</strong>
            <span class="text-muted" style="margin-left:8px;font-size:12px">{{ categoryName(rule.category_id) }}</span>
            <span class="status-badge" :class="rule.active ? 'status-approved' : 'status-draft'" style="margin-left:8px">{{ rule.active ? '已启用' : '未启用' }}</span>
          </div>
          <div class="flex gap-2">
            <button class="btn btn-sm btn-secondary" @click="openEdit(rule)">编辑</button>
            <button class="btn btn-sm btn-danger" @click="confirmDeleteRule(rule)">删除</button>
          </div>
        </div>

        <div class="mt-2 flex gap-2" style="flex-wrap:wrap">
          <div v-for="seg in rule.segments" :key="seg.seq" class="segment-card" style="margin-bottom:0;flex:0 1 auto"
            :class="{ 'segment-clickable': seg.segment_type === 'lookup' }"
            @click="openLookup(seg)">
            <div class="seq">{{ seg.seq }}</div>
            <div class="info">
              <div class="label">{{ seg.label }}</div>
              <div class="desc">{{ segTypeLabel(seg) }}{{ seg.fixed_value ? ': ' + seg.fixed_value : '' }}{{ seg.segment_type === 'autonum' ? ': ' + seg.next_number : '' }}</div>
            </div>
          </div>
        </div>
        <div v-if="rule.segments?.length" class="mt-2" style="font-family:monospace;font-size:13px;color:var(--primary)">
          示例: {{ rule.segments.map(s => s.fixed_value || s.label || '??').join('') }}
        </div>
      </div>
    </div>

    <div v-if="editModal.visible" class="modal-overlay" @click.self="closeEdit">
      <div class="modal" style="width:820px">
        <div class="modal-header">
          <h3>{{ editModal.isNew ? '新建编码规则' : '编辑编码规则' }}</h3>
          <button class="btn btn-sm btn-secondary" @click="closeEdit">✕</button>
        </div>
        <div class="modal-body">
          <div class="form-row">
            <div class="form-group" style="flex:1">
              <label>规则名称</label>
              <input v-model="editForm.rule_name" class="form-control" placeholder="法兰编码规则" />
            </div>
            <div class="form-group" style="flex:1">
              <label>物料大类</label>
              <select v-model="editForm.category_id" class="form-control" :disabled="!editModal.isNew">
                <option value="">请选择</option>
                <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.code }} - {{ c.name }}</option>
              </select>
            </div>
            <div class="form-group" style="flex:0 0 140px">
              <label>描述分隔符 <span class="text-muted" style="font-size:11px">(␣=空格)</span></label>
              <select v-model="editForm.desc_separator" class="form-control">
                <option value="">无 (直接拼接)</option>
                <option value=" ">␣ [空格]</option>
                <option value=",">, [逗号]</option>
                <option value=";">; [分号]</option>
                <option value="-">- [横线]</option>
                <option value="/">/ [斜线]</option>
              </select>
            </div>
          </div>

          <div class="flex items-center justify-between" style="margin-top:16px;margin-bottom:8px">
            <span style="font-size:13px;font-weight:600;color:var(--gray-600)">码段定义 (编码规则)</span>
          </div>

          <div v-for="(seg, i) in editForm.segments" :key="seg._key" class="segment-edit-row">
            <div class="flex gap-2 items-center" style="flex:1">
              <span class="seg-index">{{ i + 1 }}</span>
              <select v-model="seg.segment_type" class="form-control" style="width:100px" @change="onSegTypeChange(seg)">
                <option value="fixed">固定值</option>
                <option value="field">输入值</option>
                <option value="lookup">查表映射</option>
                <option value="autonum">自动流水</option>
              </select>
              <input v-model="seg.label" class="form-control" style="width:110px" placeholder="标签" />

              <template v-if="seg.segment_type === 'fixed'">
                <input v-model="seg.fixed_value" class="form-control" :class="{ 'input-error': fieldErrors['fixed_value_' + seg._key] }" style="width:80px" placeholder="固定值" @input="validateEditField(seg._key, 'fixed_value', seg.fixed_value)" />
                <span v-if="fieldErrors['fixed_value_' + seg._key]" class="field-err">{{ fieldErrors['fixed_value_' + seg._key] }}</span>
              </template>

              <template v-if="seg.segment_type === 'field'">
                <input v-model="seg.source_field" class="form-control" :class="{ 'input-error': fieldErrors['source_field_' + seg._key] }" style="width:80px" placeholder="字段名" @input="validateEditField(seg._key, 'source_field', seg.source_field)" />
                <span v-if="fieldErrors['source_field_' + seg._key]" class="field-err">{{ fieldErrors['source_field_' + seg._key] }}</span>
                <input v-model.number="seg.max_length" class="form-control" style="width:60px" placeholder="位数" />
                <select v-model="seg.pad_char" class="form-control" style="width:55px">
                  <option value="0">0</option>
                  <option value=" ">空格</option>
                </select>
              </template>

              <template v-if="seg.segment_type === 'lookup'">
                <input v-model="seg.lookup_table" class="form-control" :class="{ 'input-error': fieldErrors['lookup_table_' + seg._key] }" style="width:120px" placeholder="映射表名" @input="validateEditField(seg._key, 'lookup_table', seg.lookup_table)" />
                <span v-if="fieldErrors['lookup_table_' + seg._key]" class="field-err">{{ fieldErrors['lookup_table_' + seg._key] }}</span>
                <button class="btn btn-sm btn-secondary" @click.stop="openSegmentLookup(seg)">编辑表</button>
              </template>

              <template v-if="seg.segment_type === 'autonum'">
                <input v-model.number="seg.max_length" class="form-control" style="width:60px" placeholder="位数" />
                <select v-model="seg.auto_scope" class="form-control" style="width:85px">
                  <option value="category">按大类</option>
                  <option value="global">全局</option>
                </select>
              </template>
            </div>
            <div class="flex gap-1" style="flex-shrink:0">
              <button class="btn btn-sm btn-secondary" @click="moveSeg(i, -1)" :disabled="i === 0">↑</button>
              <button class="btn btn-sm btn-secondary" @click="moveSeg(i, 1)" :disabled="i === editForm.segments.length - 1">↓</button>
              <button class="btn btn-sm btn-danger" @click="removeSeg(i)">✕</button>
            </div>
          </div>

          <button class="btn btn-sm btn-secondary" style="margin-top:6px" @click="addSeg">+ 添加码段</button>

          <hr style="margin:16px 0" />

          <div class="flex items-center justify-between" style="margin-bottom:8px">
            <span style="font-size:13px;font-weight:600;color:var(--gray-600)">描述编制规则</span>
          </div>

          <div style="font-size:12px;color:var(--gray-500);margin-bottom:2px">编码段参考 (按编码顺序)</div>
          <div class="desc-ref-area" style="margin-bottom:10px">
            <div v-for="seg in editForm.segments" :key="'ref-'+seg._key" class="desc-ref-card"
              :title="'desc_seq: ' + (seg.desc_seq ?? '✕') + ' | ' + seg.segment_type"
              @click="quickAddDesc(seg)">
              <div class="ref-label">{{ seg.label || seg.segment_type }}</div>
              <div class="ref-type">{{ seg.segment_type === 'fixed' ? seg.fixed_value : seg.segment_type }}</div>
              <div v-if="seg.desc_seq !== null" class="ref-seq">{{ seg.desc_seq }}</div>
              <div v-else class="ref-seq muted">✕</div>
            </div>
          </div>

          <div class="flex gap-2" style="margin-bottom:10px">
            <button class="btn btn-sm" :class="descMode === 'table' ? 'btn-primary' : 'btn-secondary'" @click="descMode='table'">📋 序号模式</button>
            <button class="btn btn-sm" :class="descMode === 'drag' ? 'btn-primary' : 'btn-secondary'" @click="descMode='drag'">🔄 拖拽模式</button>
          </div>

          <div v-if="descMode === 'table'" class="desc-table-wrap">
            <div v-for="(seg, i) in descSegmentsOrdered" :key="'d'+seg._key" class="desc-table-row">
              <input type="number" v-model.number="seg.desc_seq" class="form-control desc-seq-input" min="1" :title="'描述顺序 #' + (i+1)" />
              <span class="desc-label">{{ seg.label || seg.segment_type }}</span>
              <input v-model="seg.desc_prefix" class="form-control desc-prefix" placeholder="前缀" />
              <input v-model="seg.desc_suffix" class="form-control desc-suffix" placeholder="后缀" />
              <template v-if="seg.segment_type === 'lookup'">
                <span class="desc-lookup-hint" @click="openSegmentLookup(seg)" style="cursor:pointer;color:var(--primary);font-size:11px">编辑描述值</span>
              </template>
              <button class="btn btn-sm btn-danger" @click="removeDesc(seg)">✕</button>
            </div>
            <div v-if="!descSegmentsOrdered.length" style="padding:12px;text-align:center;color:var(--gray-400);font-size:13px">尚未添加码段到描述，点击上方参考区卡片添加</div>
          </div>

          <div v-else class="desc-drag-area">
            <div v-if="!descSegmentsOrdered.length" style="padding:12px;text-align:center;color:var(--gray-400);font-size:13px">尚未添加码段到描述，点击上方参考区卡片添加</div>
            <div v-for="(seg, i) in descSegmentsOrdered" :key="'dd'+seg._key"
              class="desc-drag-card"
              draggable="true"
              @dragstart="onDragStart($event, i)"
              @dragover.prevent="onDragOver($event, i)"
              @drop="onDrop($event, i, seg._key)">
              <span class="drag-handle">⠿</span>
              <span class="desc-label">{{ seg.label || seg.segment_type }}</span>
              <input v-model="seg.desc_prefix" class="form-control desc-prefix" placeholder="前缀" @click.stop />
              <input v-model="seg.desc_suffix" class="form-control desc-suffix" placeholder="后缀" @click.stop />
              <template v-if="seg.segment_type === 'lookup'">
                <span class="desc-lookup-hint" @click.stop="openSegmentLookup(seg)">编辑描述值</span>
              </template>
              <button class="btn btn-sm btn-danger" @click.stop="removeDesc(seg)">✕</button>
            </div>
          </div>

          <div class="mt-3" style="display:flex;gap:20px;padding:10px 14px;background:var(--gray-50);border-radius:var(--radius);border:1px solid var(--gray-200)">
            <div style="font-family:monospace;font-size:14px;color:var(--primary)">
              编码: {{ previewCode || '—' }}
            </div>
            <div style="font-family:monospace;font-size:14px;color:#16a085">
              描述: {{ descPreview || '—' }}
            </div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn btn-secondary" @click="closeEdit">取消</button>
          <button class="btn btn-primary" @click="saveRule" :disabled="saving || hasEditErrors()">{{ saving ? '保存中...' : '保存' }}</button>
        </div>
      </div>
    </div>

    <div v-if="lookupModal.visible" class="modal-overlay" @click.self="closeLookup">
      <div class="modal" style="width:600px">
        <div class="modal-header">
          <h3>映射表: {{ lookupModal.label }}</h3>
          <button class="btn btn-sm btn-secondary" @click="closeLookup">✕</button>
        </div>
        <div class="modal-body">
          <div class="form-row">
            <div class="form-group" style="flex:1">
              <label>表名 (英文)</label>
              <input v-model="lookupMeta.table_name" class="form-control" :class="{ 'input-error': lookupFieldErrors['table_name'] || lookupFieldErrors['table_name_dup'] }" @input="validateLookupField('table_name', lookupMeta.table_name)" />
              <span v-if="lookupFieldErrors['table_name']" class="field-err">{{ lookupFieldErrors['table_name'] }}</span>
              <span v-if="lookupFieldErrors['table_name_dup']" class="field-err">{{ lookupFieldErrors['table_name_dup'] }}</span>
            </div>
            <div class="form-group" style="flex:1">
              <label>显示名称</label>
              <input v-model="lookupMeta.label" class="form-control" />
            </div>
          </div>
          <div style="margin-top:12px;margin-bottom:6px;font-size:13px;color:var(--gray-500)">映射行</div>
          <div class="lookup-row-header" style="display:flex;gap:6px;margin-bottom:4px;font-size:11px;color:var(--gray-400);padding:0 2px">
            <span style="flex:1">编码值</span>
            <span style="flex:2">显示值</span>
            <span style="flex:2">描述值(中文)</span>
            <span style="flex:2">描述值(EN)</span>
            <span style="width:40px">默认</span>
            <span style="width:30px"></span>
          </div>
          <div v-for="(row, i) in lookupRows" :key="row._key" class="flex gap-2" style="margin-bottom:6px">
            <input v-model="row.code_value" class="form-control" :class="{ 'input-error': lookupFieldErrors['code_value_' + row._key] }" style="flex:1" placeholder="编码值" @input="validateLookupField('code_value_' + row._key, row.code_value)" />
            <span v-if="lookupFieldErrors['code_value_' + row._key]" class="field-err" style="position:absolute;margin-top:30px">{{ lookupFieldErrors['code_value_' + row._key] }}</span>
            <input v-model="row.display_value" class="form-control" style="flex:2" placeholder="显示值" />
            <input v-model="row.description_value" class="form-control" style="flex:2" placeholder="中文描述值" />
            <input v-model="row.description_value_en" class="form-control" style="flex:2" placeholder="英文描述值" />
            <label class="flex items-center gap-1" style="white-space:nowrap;font-size:13px;width:40px">
              <input type="checkbox" v-model="row.is_default" />
            </label>
            <button class="btn btn-sm btn-danger" @click="lookupRows.splice(i,1)">✕</button>
          </div>
          <button class="btn btn-sm btn-secondary" @click="addLookupRow">+ 添加行</button>
        </div>
        <div class="modal-footer">
          <button class="btn btn-secondary" @click="closeLookup">取消</button>
          <button class="btn btn-primary" @click="saveLookup" :disabled="savingLookup || hasLookupErrors()">{{ savingLookup ? '保存中...' : '保存' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import api from '../api.js'

const rules = ref([])
const categories = ref([])
const allLookups = ref({})
const loading = ref(true)
const saving = ref(false)
const savingLookup = ref(false)
const previewCode = ref('')
const descPreview = ref('')
let keyCounter = 0

const editModal = reactive({ visible: false, isNew: true, editId: null })
const editForm = reactive({ rule_name: '', category_id: '', desc_separator: '', segments: [] })

const lookupModal = reactive({ visible: false, label: '', tableName: '', segmentLookup: null })
const lookupMeta = reactive({ table_name: '', label: '' })
const lookupRows = ref([])
const lookupTableId = ref(null)

const descMode = ref('table')
const dragIndex = ref(-1)

// Validation patterns
const IDENTIFIER_RE = /^[a-zA-Z_][a-zA-Z0-9_]*$/
const CODE_RE = /^[A-Za-z0-9]+$/

const fieldErrors = reactive({})
const lookupFieldErrors = reactive({})

// ─── Description helpers ──────────────────────────────────────────

const descSegmentsOrdered = computed(() => {
  return editForm.segments
    .filter(s => s.desc_seq !== null && s.desc_seq !== undefined && s.desc_seq !== '')
    .sort((a, b) => Number(a.desc_seq) - Number(b.desc_seq))
})

function ensureDescSeq() {
  const used = new Set()
  for (const s of editForm.segments) {
    if (s.desc_seq !== null && s.desc_seq !== undefined && s.desc_seq !== '') {
      used.add(Number(s.desc_seq))
    }
  }
  // Assign fresh seqs if none set
  let next = 1
  for (const s of editForm.segments) {
    if (s.desc_seq === null || s.desc_seq === undefined || s.desc_seq === '') {
      // skip - excluded
    } else {
      s.desc_seq = next++
    }
  }
}

function quickAddDesc(seg) {
  if (seg.desc_seq !== null && seg.desc_seq !== undefined && seg.desc_seq !== '') {
    // Already in desc, scroll? maybe toggle off?
    seg.desc_seq = null
  } else {
    const maxSeq = editForm.segments.reduce((mx, s) => {
      const v = Number(s.desc_seq) || 0
      return v > mx ? v : mx
    }, 0)
    seg.desc_seq = maxSeq + 1
  }
  updatePreview()
}

function removeDesc(seg) {
  seg.desc_seq = null
  updatePreview()
}

function onDragStart(e, i) {
  dragIndex.value = i
  e.dataTransfer.effectAllowed = 'move'
}

function onDragOver(e, i) {
  e.dataTransfer.dropEffect = 'move'
}

function onDrop(e, i, key) {
  if (dragIndex.value < 0) return
  const ordered = descSegmentsOrdered.value
  if (dragIndex.value === i) return
  const dragged = ordered[dragIndex.value]
  const target = ordered[i]
  if (!dragged || !target) return
  const tmp = dragged.desc_seq
  dragged.desc_seq = target.desc_seq
  target.desc_seq = tmp
  dragIndex.value = -1
  updatePreview()
}

function buildDescPreview() {
  const ordered = descSegmentsOrdered.value
  if (!ordered.length) {
    descPreview.value = ''
    return
  }
  const parts = ordered.map(seg => {
    let val = ''
    if (seg.segment_type === 'fixed') val = seg.fixed_value || '?'
    else if (seg.segment_type === 'field') val = '?'.repeat(seg.max_length || 2)
    else if (seg.segment_type === 'lookup') val = 'XX'
    else if (seg.segment_type === 'autonum') val = '#'.repeat(seg.max_length || 4)
    else val = '?'
    return (seg.desc_prefix || '') + val + (seg.desc_suffix || '')
  })
  descPreview.value = parts.join(editForm.desc_separator || '')
}

// ─── Validation ──────────────────────────────────────────────────

function validateIdentifier(v) {
  return !v || IDENTIFIER_RE.test(v) ? '' : '仅字母/数字/下划线，字母或下划线开头'
}

function validateCodeValue(v) {
  return !v || CODE_RE.test(v) ? '' : '仅字母和数字'
}

function validateEditField(segKey, field, value) {
  const errKey = field + '_' + segKey
  let err = ''
  if (field === 'fixed_value') err = validateCodeValue(value)
  else if (field === 'source_field') err = validateIdentifier(value)
  else if (field === 'lookup_table') err = validateIdentifier(value)
  fieldErrors[errKey] = err
}

function validateLookupField(fieldKey, value) {
  let err = ''
  if (fieldKey === 'table_name') {
    err = validateIdentifier(value)
    if (!err && value) {
      const existing = Object.entries(allLookups.value).find(([name, tbl]) =>
        name === value && tbl.id !== lookupTableId.value
      )
      if (existing) {
        lookupFieldErrors['table_name_dup'] = '表名已存在，请换一个'
      } else {
        lookupFieldErrors['table_name_dup'] = ''
      }
    } else {
      lookupFieldErrors['table_name_dup'] = ''
    }
  } else if (fieldKey.startsWith('code_value_')) {
    err = validateCodeValue(value)
  }
  lookupFieldErrors[fieldKey] = err
}

function hasEditErrors() {
  for (const seg of editForm.segments) {
    if (seg.segment_type === 'fixed' && seg.fixed_value && !CODE_RE.test(seg.fixed_value)) return true
    if (seg.segment_type === 'field' && seg.source_field && !IDENTIFIER_RE.test(seg.source_field)) return true
    if (seg.segment_type === 'lookup' && seg.lookup_table && !IDENTIFIER_RE.test(seg.lookup_table)) return true
  }
  for (const k in fieldErrors) { if (fieldErrors[k]) return true }
  return false
}

function hasLookupErrors() {
  for (const k in lookupFieldErrors) { if (lookupFieldErrors[k]) return true }
  return false
}

// ─── Display helpers ─────────────────────────────────────────────

function segTypeLabel(seg) {
  const map = { fixed: '固定值', field: '输入值', lookup: '查表映射', autonum: '自动流水' }
  return map[seg.segment_type] || seg.segment_type
}

function categoryName(id) {
  const c = categories.value.find(c => c.id === id)
  return c ? `${c.code} - ${c.name}` : `大类 #${id}`
}

function resetEditForm() {
  editForm.rule_name = ''
  editForm.category_id = ''
  editForm.desc_separator = ''
  editForm.segments = []
  previewCode.value = ''
  descPreview.value = ''
}

function newSeg() {
  return { _key: ++keyCounter, seq: 0, segment_type: 'fixed', label: '', fixed_value: '', source_field: '', lookup_table: '', max_length: 0, pad_char: '0', pad_position: 'Left', auto_scope: 'category', desc_seq: null, desc_prefix: '', desc_suffix: '' }
}

function addSeg() {
  editForm.segments.push(newSeg())
  updatePreview()
}

function removeSeg(i) {
  const seg = editForm.segments[i]
  if (seg.segment_type === 'lookup' && seg.lookup_table) {
    if (!confirm(`删除此段不会自动删除映射表「${seg.lookup_table}」，如需删除请到映射表编辑器操作。继续删除此段？`)) return
  }
  editForm.segments.splice(i, 1)
  updatePreview()
}

function moveSeg(i, dir) {
  const j = i + dir
  if (j < 0 || j >= editForm.segments.length) return
  const tmp = editForm.segments[i]
  editForm.segments[i] = editForm.segments[j]
  editForm.segments[j] = tmp
  updatePreview()
}

function onSegTypeChange(seg) {
  if (seg.segment_type === 'lookup' && !seg.lookup_table) {
    seg.lookup_table = `lookup_${Date.now()}`
  }
  updatePreview()
}

function updatePreview() {
  const parts = editForm.segments.map(s => {
    if (s.segment_type === 'fixed') return s.fixed_value || '?'
    if (s.segment_type === 'field') return '?'.repeat(s.max_length || 2)
    if (s.segment_type === 'lookup') return 'XX'
    if (s.segment_type === 'autonum') return '#'.repeat(s.max_length || 4)
    return '?'
  })
  previewCode.value = parts.join('')
  buildDescPreview()
}

function openCreate() {
  resetEditForm()
  editModal.isNew = true
  editModal.editId = null
  editModal.visible = true
  addSeg()
  descMode.value = 'table'
}

function openEdit(rule) {
  resetEditForm()
  editModal.isNew = false
  editModal.editId = rule.id
  editForm.rule_name = rule.rule_name
  editForm.category_id = rule.category_id
  editForm.desc_separator = rule.desc_separator || ''
  editForm.segments = rule.segments.map(s => ({
    _key: ++keyCounter,
    seq: s.seq,
    segment_type: s.segment_type,
    label: s.label,
    fixed_value: s.fixed_value || '',
    source_field: s.source_field || '',
    lookup_table: s.lookup_table || '',
    max_length: s.max_length || 0,
    pad_char: s.pad_char || '0',
    pad_position: s.pad_position || 'Left',
    auto_scope: s.auto_scope || 'category',
    desc_seq: s.desc_seq !== null && s.desc_seq !== undefined ? s.desc_seq : null,
    desc_prefix: s.desc_prefix || '',
    desc_suffix: s.desc_suffix || '',
  }))
  editModal.visible = true
  descMode.value = 'table'
  updatePreview()
}

function closeEdit() {
  editModal.visible = false
}

async function saveRule() {
  if (!editForm.rule_name || !editForm.category_id) return
  saving.value = true
  const segments = editForm.segments.map((s, i) => ({
    seq: i + 1,
    segment_type: s.segment_type,
    label: s.label,
    fixed_value: s.fixed_value || null,
    source_field: s.source_field || null,
    lookup_table: s.lookup_table || null,
    max_length: s.max_length || 0,
    pad_char: s.pad_char || '0',
    pad_position: s.pad_position || 'Left',
    auto_scope: s.auto_scope || 'category',
    desc_seq: (s.desc_seq !== null && s.desc_seq !== undefined && s.desc_seq !== '') ? Number(s.desc_seq) : null,
    desc_prefix: s.desc_prefix || '',
    desc_suffix: s.desc_suffix || '',
  }))
  const payload = {
    category_id: editForm.category_id,
    rule_name: editForm.rule_name,
    desc_separator: editForm.desc_separator || '',
    segments,
  }
  try {
    if (editModal.isNew) {
      await api.post('/coding-rules', payload)
    } else {
      await api.put(`/coding-rules/${editModal.editId}`, payload)
    }
    for (const seg of editForm.segments) {
      if (seg.segment_type === 'lookup' && seg.lookup_table) {
        const existing = allLookups.value[seg.lookup_table]
        if (!existing) {
          try {
            await api.post('/lookups', { table_name: seg.lookup_table, label: seg.label || seg.lookup_table, rows: [] })
          } catch {}
        }
      }
    }
    closeEdit()
    await fetchAll()
  } catch (e) {
    alert(e.response?.data?.detail || '保存失败')
  } finally { saving.value = false }
}

async function confirmDeleteRule(rule) {
  if (!confirm(`确定删除编码规则「${rule.rule_name}」吗？将同时删除所有码段。`)) return
  await api.delete(`/coding-rules/${rule.id}`)
  await fetchAll()
}

// ─── Lookup helpers ──────────────────────────────────────────────

function openSegmentLookup(seg) {
  lookupModal.visible = true
  lookupModal.label = seg.label || seg.lookup_table
  lookupModal.tableName = seg.lookup_table
  lookupModal.segmentLookup = seg
  const tbl = allLookups.value[seg.lookup_table]
  if (tbl) {
    lookupMeta.table_name = tbl.table_name
    lookupMeta.label = tbl.label
    lookupRows.value = (tbl.rows || []).map(r => ({ ...r, _key: ++keyCounter }))
    lookupTableId.value = tbl.id
  } else {
    lookupMeta.table_name = seg.lookup_table || ''
    lookupMeta.label = seg.label || ''
    lookupRows.value = []
    lookupTableId.value = null
  }
}

function openLookup(seg) {
  if (seg.segment_type !== 'lookup') return
  openSegmentLookup(seg)
}

function closeLookup() {
  lookupModal.visible = false
}

function addLookupRow() {
  lookupRows.value.push({ code_value: '', display_value: '', description_value: '', description_value_en: '', is_default: false, _key: ++keyCounter })
}

async function saveLookup() {
  savingLookup.value = true
  try {
    const tableName = lookupModal.tableName
    if (lookupTableId.value) {
      await api.put(`/lookups/${lookupTableId.value}`, { table_name: lookupMeta.table_name, label: lookupMeta.label })
      const existingIds = new Set((allLookups.value[tableName]?.rows || []).map(r => r.id))
      for (const row of lookupRows.value) {
        if (row.id && existingIds.has(row.id)) {
          await api.put(`/lookups/rows/${row.id}`, {
            code_value: row.code_value, display_value: row.display_value,
            description_value: row.description_value || null,
            description_value_en: row.description_value_en || null,
            is_default: row.is_default,
          })
          existingIds.delete(row.id)
        } else {
          await api.post(`/lookups/${lookupTableId.value}/rows`, {
            code_value: row.code_value, display_value: row.display_value,
            description_value: row.description_value || null,
            description_value_en: row.description_value_en || null,
            is_default: row.is_default,
          })
        }
      }
      for (const deletedId of existingIds) {
        await api.delete(`/lookups/rows/${deletedId}`)
      }
      if (lookupModal.segmentLookup) {
        lookupModal.segmentLookup.lookup_table = lookupMeta.table_name
      }
    } else {
      const res = await api.post('/lookups', {
        table_name: lookupMeta.table_name, label: lookupMeta.label,
        rows: lookupRows.value.map(r => ({
          code_value: r.code_value, display_value: r.display_value,
          description_value: r.description_value || null,
          description_value_en: r.description_value_en || null,
          is_default: r.is_default,
        })),
      })
      lookupTableId.value = res.data.id
      if (lookupModal.segmentLookup) {
        lookupModal.segmentLookup.lookup_table = lookupMeta.table_name
      }
    }
    closeLookup()
    await refreshLookups()
  } catch (e) {
    const msg = e.response?.data?.detail || e.message || '保存映射表失败'
    if (typeof msg === 'string') alert(msg)
    else if (Array.isArray(msg)) alert(msg.map(m => m.msg).join('\n'))
    else alert('保存映射表失败')
  } finally { savingLookup.value = false }
}

async function refreshLookups() {
  const res = await api.get('/lookups')
  const map = {}
  for (const tbl of res.data) map[tbl.table_name] = tbl
  allLookups.value = map
}

async function fetchAll() {
  loading.value = true
  const [rulesRes, lookRes, catRes] = await Promise.all([
    api.get('/coding-rules'),
    api.get('/lookups'),
    api.get('/categories'),
  ])
  rules.value = rulesRes.data
  categories.value = catRes.data
  const map = {}
  for (const tbl of lookRes.data) map[tbl.table_name] = tbl
  allLookups.value = map
  loading.value = false
}

onMounted(fetchAll)
</script>

<style scoped>
.segment-clickable { cursor: pointer; transition: border-color 0.15s, box-shadow 0.15s; }
.segment-clickable:hover { border-color: var(--primary); box-shadow: 0 0 0 2px rgba(36, 144, 239, 0.15); }
.segment-edit-row { display: flex; align-items: center; gap: 8px; padding: 8px 10px; margin-bottom: 6px; border: 1px solid var(--gray-200); border-radius: var(--radius); background: var(--gray-50); }
.segment-edit-row:hover { border-color: var(--gray-300); }
.seg-index { display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px; border-radius: 50%; background: var(--primary); color: #fff; font-size: 12px; font-weight: 600; flex-shrink: 0; }
.field-err { display: block; font-size: 11px; color: #e74c3c; margin-top: 2px; white-space: nowrap; }

.desc-ref-area { display: flex; gap: 6px; flex-wrap: wrap; }
.desc-ref-card { display: flex; align-items: center; gap: 4px; padding: 6px 10px; border: 1px solid var(--gray-200); border-radius: var(--radius); cursor: pointer; font-size: 12px; transition: all 0.15s; background: var(--white); }
.desc-ref-card:hover { border-color: var(--primary); background: var(--primary-light); }
.desc-ref-card .ref-label { font-weight: 600; }
.desc-ref-card .ref-type { color: var(--gray-500); font-size: 11px; }
.desc-ref-card .ref-seq { width: 18px; height: 18px; border-radius: 50%; background: var(--primary); color: #fff; display: flex; align-items: center; justify-content: center; font-size: 10px; font-weight: 600; }
.desc-ref-card .ref-seq.muted { background: var(--gray-300); }

.desc-table-wrap { border: 1px solid var(--gray-200); border-radius: var(--radius); overflow: hidden; }
.desc-table-row { display: flex; align-items: center; gap: 6px; padding: 6px 10px; border-bottom: 1px solid var(--gray-100); }
.desc-table-row:last-child { border-bottom: none; }
.desc-table-row:hover { background: var(--gray-50); }
.desc-seq-input { width: 50px !important; text-align: center; }
.desc-prefix { width: 80px !important; }
.desc-suffix { width: 80px !important; }
.desc-label { flex: 1; font-size: 13px; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.desc-lookup-hint { color: var(--primary); font-size: 11px; cursor: pointer; white-space: nowrap; }
.desc-lookup-hint:hover { text-decoration: underline; }

.desc-drag-area { min-height: 60px; }
.desc-drag-card { display: flex; align-items: center; gap: 6px; padding: 8px 10px; margin-bottom: 6px; border: 1px solid var(--gray-200); border-radius: var(--radius); background: var(--white); cursor: grab; transition: box-shadow 0.15s; }
.desc-drag-card:hover { box-shadow: 0 2px 6px rgba(0,0,0,0.08); }
.desc-drag-card:active { cursor: grabbing; }
.drag-handle { color: var(--gray-400); font-size: 16px; cursor: grab; user-select: none; }
</style>
