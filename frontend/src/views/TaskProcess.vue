<template>
  <div>
    <div class="page-header">
      <div>
        <h2>处理业务属性</h2>
        <div class="subtitle">{{ task.node_name || '流程任务' }} · {{ task.role_name || '-' }}</div>
      </div>
      <div class="flex gap-2 items-center">
        <StatusBadge v-if="item.status" :status="item.status" />
        <router-link v-if="task.item_id" class="btn btn-sm btn-secondary" :to="`/items/${task.item_id}`">返回详情</router-link>
      </div>
    </div>

    <div v-if="error" style="padding:12px 16px;background:#fde8e8;border-radius:var(--radius);margin-bottom:16px;color:#bf3c3c;font-size:13px">{{ error }}</div>
    <div v-if="loading" class="loading">加载中...</div>

    <template v-else>
      <div class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>物料信息</h3></div>
        <div class="card-body">
          <div class="detail-grid" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr))">
            <div class="detail-item"><div class="label">系统编码</div><div class="value mono">{{ item.internal_code || '-' }}</div></div>
            <div class="detail-item"><div class="label">物料编码</div><div class="value mono">{{ item.item_code || '-' }}</div></div>
            <div class="detail-item"><div class="label">物料大类</div><div class="value">{{ item.category_name || '-' }}</div></div>
            <div class="detail-item"><div class="label">当前节点</div><div class="value">{{ task.node_name || '-' }}</div></div>
          </div>
          <div style="margin-top:14px">
            <div class="label" style="font-size:11px;color:var(--gray-400);margin-bottom:4px">物料描述</div>
            <div style="font-size:13px;line-height:1.6;color:var(--gray-700)">{{ item.description || '-' }}</div>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px">
        <div class="card-header">
          <h3>本节点业务属性</h3>
          <div style="font-size:12px;color:var(--gray-400)">显示全部业务属性，仅当前节点负责字段可编辑</div>
        </div>
        <div class="card-body">
          <div v-if="!fields.length" class="empty-state">
            <p>当前流程没有配置可见业务属性字段</p>
          </div>
          <div v-else>
            <div class="permission-strip">
              <span class="status-badge status-draft">可见 {{ fields.length }}</span>
              <span class="status-badge status-engineering_done">可编辑 {{ editableSet.size }}</span>
              <span v-if="lockedSet.size" class="status-badge status-rejected">已锁定 {{ lockedSet.size }}</span>
            </div>

            <div class="task-field-grid">
              <div class="task-field" v-for="field in fields" :key="field.key">
                <label>
                  {{ field.label }}
                  <span v-if="requiredSet.has(field.key)" style="color:#e85555">*</span>
                  <span v-if="lockedSet.has(field.key)" class="status-badge status-rejected">已锁定</span>
                  <span v-else-if="!editableSet.has(field.key)" class="status-badge status-draft">只读</span>
                </label>
                <textarea
                  v-if="field.data_type === 'textarea'"
                  v-model="form.attributes[field.key]"
                  class="form-control"
                  rows="3"
                  :disabled="!editableSet.has(field.key)"
                ></textarea>
                <input
                  v-else
                  v-model="form.attributes[field.key]"
                  class="form-control"
                  :type="field.data_type === 'number' ? 'number' : 'text'"
                  :disabled="!editableSet.has(field.key)"
                  :placeholder="editableSet.has(field.key) ? `请输入${field.label}` : ''"
                />
                <div class="field-key">{{ field.key }}</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>权限说明</h3></div>
        <div class="card-body">
          <div class="detail-grid" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr))">
            <div class="detail-item"><div class="label">任务角色</div><div class="value">{{ task.role_name || '-' }}</div></div>
            <div class="detail-item"><div class="label">必填字段</div><div class="value">{{ requiredLabels || '-' }}</div></div>
            <div class="detail-item"><div class="label">已锁定字段</div><div class="value">{{ lockedLabels || '-' }}</div></div>
          </div>
        </div>
      </div>

      <div class="flex gap-2" style="justify-content:flex-end">
        <router-link class="btn btn-secondary" :to="task.item_id ? `/items/${task.item_id}` : '/tasks'">取消</router-link>
        <button class="btn btn-danger" @click="rejectCurrentTask" :disabled="saving">
          驳回
        </button>
        <button class="btn btn-secondary" @click="saveAttributes" :disabled="saving || !editableSet.size">
          {{ saving ? '保存中...' : '保存属性' }}
        </button>
        <button class="btn btn-primary" @click="completeCurrentTask" :disabled="saving">
          {{ saving ? '提交中...' : '保存并完成任务' }}
        </button>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth.js'
import StatusBadge from '../components/StatusBadge.vue'
import api from '../api.js'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const task = ref({})
const item = ref({})
const propDefs = ref([])
const form = reactive({ attributes: {} })
const originalAttributes = ref({})

const visibleKeys = computed(() => {
  const keys = task.value.visible_attrs?.length ? task.value.visible_attrs : task.value.editable_attrs || []
  return [...new Set(keys)]
})
const editableSet = computed(() => new Set(task.value.editable_attrs || []))
const requiredSet = computed(() => new Set(task.value.required_attrs || []))
const lockedSet = computed(() => new Set(task.value.locked_attrs || []))
const propMap = computed(() => Object.fromEntries(propDefs.value.map(pd => [pd.column_name, pd])))
const fields = computed(() => {
  const order = Object.fromEntries(propDefs.value.map((pd, idx) => [pd.column_name, pd.sort_order ?? idx]))
  return visibleKeys.value
    .map(key => {
      const def = propMap.value[key] || {}
      return {
        key,
        label: def.display_name || key,
        data_type: def.data_type || 'text',
        sort_order: order[key] ?? 99999,
      }
    })
    .sort((a, b) => a.sort_order - b.sort_order || a.label.localeCompare(b.label))
})
const requiredLabels = computed(() => labelsFor(task.value.required_attrs || []))
const lockedLabels = computed(() => labelsFor(task.value.locked_attrs || []))

function labelsFor(keys) {
  return keys.map(k => propMap.value[k]?.display_name || k).join('、')
}

function editablePayload() {
  const payload = {}
  for (const key of editableSet.value) {
    const current = form.attributes[key] ?? ''
    const original = originalAttributes.value[key] ?? ''
    if (current !== original) payload[key] = current
  }
  return payload
}

async function fetchAll() {
  loading.value = true
  error.value = ''
  try {
    const taskRes = await api.get(`/workflow/tasks/${route.params.taskId}`)
    task.value = taskRes.data
    const [itemRes, propRes] = await Promise.all([
      api.get(`/items/${task.value.item_id}`),
      api.get('/property-defs', { params: { exclude_coding: true } }),
    ])
    item.value = itemRes.data
    propDefs.value = propRes.data || []
    form.attributes = { ...(item.value.attributes || {}) }
    originalAttributes.value = { ...(item.value.attributes || {}) }
    for (const key of visibleKeys.value) {
      if (!(key in form.attributes)) form.attributes[key] = ''
      if (!(key in originalAttributes.value)) originalAttributes.value[key] = ''
    }
  } catch (e) {
    error.value = e.response?.data?.detail || '加载任务失败'
  } finally {
    loading.value = false
  }
}

async function saveAttributes() {
  saving.value = true
  error.value = ''
  try {
    await api.put(`/workflow/tasks/${task.value.id}/attributes`, { attributes: editablePayload() })
    await fetchAll()
  } catch (e) {
    error.value = e.response?.data?.detail || '保存属性失败'
  } finally {
    saving.value = false
  }
}

async function completeCurrentTask() {
  saving.value = true
  error.value = ''
  try {
    await api.put(`/workflow/tasks/${task.value.id}/attributes`, { attributes: editablePayload() })
    await api.post(`/workflow/tasks/${task.value.id}/complete`, { comment: `${auth.displayName} 确认` })
    router.push(`/items/${task.value.item_id}`)
  } catch (e) {
    error.value = e.response?.data?.detail || '完成任务失败'
  } finally {
    saving.value = false
  }
}

async function rejectCurrentTask() {
  saving.value = true
  error.value = ''
  try {
    const targets = (await api.get(`/workflow/tasks/${task.value.id}/return-targets`)).data || []
    if (!targets.length) {
      error.value = '当前任务没有可驳回目标'
      return
    }
    let target = targets[0]
    if (targets.length > 1) {
      const labels = targets.map((item, index) => `${index + 1}. ${item.node_name} (${item.role_name || '-'})`).join('\n')
      const selected = prompt(`选择驳回目标序号：\n${labels}`)
      const index = Number(selected) - 1
      if (!targets[index]) return
      target = targets[index]
    } else if (!confirm(`确认驳回到「${target.node_name}」？`)) {
      return
    }
    const reason = prompt('驳回原因')
    if (!reason) return
    await api.post(`/workflow/tasks/${task.value.id}/return`, {
      target_task_id: target.id,
      reason,
    })
    router.push(`/items/${task.value.item_id}`)
  } catch (e) {
    error.value = e.response?.data?.detail || '驳回失败'
  } finally {
    saving.value = false
  }
}

onMounted(fetchAll)
</script>

<style scoped>
.mono {
  font-family: monospace;
}

.permission-strip {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.task-field-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 16px;
}

.task-field label {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
  font-size: 12px;
  color: var(--gray-600);
  font-weight: 500;
}

.field-key {
  margin-top: 4px;
  font-size: 11px;
  color: var(--gray-400);
  font-family: monospace;
}
</style>
