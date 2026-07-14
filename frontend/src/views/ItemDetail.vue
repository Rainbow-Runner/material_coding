<template>
  <div>
    <div class="page-header">
      <div>
        <h2 style="font-family:monospace">{{ item.internal_code }}</h2>
        <div class="subtitle">{{ item.description }}</div>
      </div>
      <div class="flex gap-2 items-center">
        <StatusBadge :status="item.status" />
        <router-link :to="`/items/${item.id}/edit`" class="btn btn-sm btn-secondary" v-if="item.editable_attrs?.length">编辑属性</router-link>
        <button class="btn btn-sm btn-secondary" @click="regenerateDesc" :disabled="regenerating" v-if="item.editable_attrs?.length">{{ regenerating ? '...' : '🔄 刷新描述' }}</button>
      </div>
    </div>

    <div v-if="loading" class="loading">加载中...</div>
    <template v-else-if="item.id">

      <div class="card" style="margin-bottom:16px;border-left:3px solid var(--gray-300)">
        <div class="card-header" style="background:var(--gray-50)"><h3 style="color:var(--gray-500);font-size:13px">⚙ 系统属性</h3></div>
        <div class="card-body">
          <div class="detail-grid" style="grid-template-columns:repeat(auto-fill,minmax(200px,1fr))">
            <div class="detail-item"><div class="label" style="font-size:11px">系统编码</div><div class="value" style="font-family:monospace">{{ item.internal_code }}</div></div>
            <div class="detail-item"><div class="label" style="font-size:11px">物料编码</div><div class="value" style="font-family:monospace">{{ item.item_code }}</div></div>
            <div class="detail-item"><div class="label" style="font-size:11px">物料大类</div><div class="value">{{ item.category_name }}</div></div>
            <div class="detail-item"><div class="label" style="font-size:11px">状态</div><div class="value"><StatusBadge :status="item.status" /></div></div>
            <div class="detail-item"><div class="label" style="font-size:11px">创建人</div><div class="value">{{ item.creator_name }}</div></div>
            <div class="detail-item"><div class="label" style="font-size:11px">创建时间</div><div class="value">{{ item.created_at?.slice(0,16).replace('T',' ') }}</div></div>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>物料描述</h3></div>
        <div class="card-body">
          <div v-if="item.description" class="detail-item" style="margin-bottom:12px">
            <div class="label" style="font-size:12px">中文描述</div>
            <div class="value" style="font-size:14px;line-height:1.6">{{ item.description }}</div>
          </div>
          <div v-if="item.description_en" class="detail-item">
            <div class="label" style="font-size:12px">English Description</div>
            <div class="value" style="font-size:14px;line-height:1.6">{{ item.description_en }}</div>
          </div>
        </div>
      </div>

      <div v-if="item.code_generation_snapshot?.inputs" class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>编码生成快照</h3></div>
        <div class="card-body">
          <div class="detail-grid" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr));margin-bottom:16px">
            <div class="detail-item">
              <div class="label" style="font-size:11px">编码规则</div>
              <div class="value">{{ item.code_generation_snapshot.rule?.name || '-' }}</div>
            </div>
            <div class="detail-item">
              <div class="label" style="font-size:11px">生成时间</div>
              <div class="value">{{ formatDate(item.code_generation_snapshot.generated_at) }}</div>
            </div>
            <div class="detail-item">
              <div class="label" style="font-size:11px">规则物料大类</div>
              <div class="value">{{ item.code_generation_snapshot.category?.code }} - {{ item.code_generation_snapshot.category?.name }}</div>
            </div>
            <div class="detail-item">
              <div class="label" style="font-size:11px">码段数量</div>
              <div class="value">{{ item.code_generation_snapshot.segments?.length || 0 }}</div>
            </div>
          </div>

          <div class="table-wrap" style="margin-bottom:16px">
            <table>
              <thead><tr><th>输入字段</th><th>输入值</th></tr></thead>
              <tbody>
                <tr v-for="(val, key) in item.code_generation_snapshot.inputs" :key="key">
                  <td><code>{{ key }}</code></td>
                  <td>{{ val || '-' }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="table-wrap">
            <table>
              <thead><tr><th>顺序</th><th>码段</th><th>类型</th><th>来源字段</th><th>输入值</th><th>编码值</th><th>描述值</th></tr></thead>
              <tbody>
                <tr v-for="seg in item.code_generation_snapshot.segments || []" :key="seg.seq">
                  <td>{{ seg.seq }}</td>
                  <td>{{ seg.label || '-' }}</td>
                  <td>{{ segmentTypeLabel(seg.segment_type) }}</td>
                  <td><code>{{ seg.source_field || '-' }}</code></td>
                  <td>{{ seg.input_value || '-' }}</td>
                  <td style="font-family:monospace">{{ seg.code_value || '-' }}</td>
                  <td>{{ seg.description_value || '-' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>业务属性</h3></div>
        <div class="card-body">
          <div v-if="!Object.keys(item.attributes || {}).length" class="text-muted" style="font-size:13px">暂无业务属性数据</div>
          <div v-else class="detail-grid" style="grid-template-columns:repeat(auto-fill,minmax(280px,1fr))">
            <div class="detail-item" v-for="(val, key) in item.attributes" :key="key">
              <div class="label" :title="key" style="font-size:11px;word-break:break-all">{{ attrDisplayName(key) }}</div>
              <div class="value" style="font-size:13px">
                {{ val || '-' }}
                <span v-if="item.locked_attrs?.includes(key)" class="status-badge status-rejected" style="margin-left:6px">已锁定</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="availableActions.length" class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>流转操作</h3></div>
        <div class="card-body">
          <div class="flex gap-2">
            <button v-for="act in availableActions" :key="act.id" class="btn btn-primary" @click="doTransition(act)">
              → 流转至 {{ statusLabels[act.to_status] || act.to_status }}
            </button>
          </div>
        </div>
      </div>

      <div v-if="workflow.tasks?.length" class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>流程任务</h3></div>
        <div class="card-body">
          <div class="table-wrap">
            <table>
              <thead><tr><th>节点</th><th>角色</th><th>状态</th><th>可编辑字段</th><th></th></tr></thead>
              <tbody>
                <tr v-for="task in workflow.tasks" :key="task.id">
                  <td>{{ task.node_name }}</td>
                  <td>{{ task.role_name }}</td>
                  <td><span class="status-badge" :class="task.status === 'active' ? 'status-engineering_done' : 'status-draft'">{{ task.status }}</span></td>
                  <td>
                    <span v-for="key in task.editable_attrs" :key="key" class="status-badge status-draft" style="margin-right:4px">{{ attrDisplayName(key) }}</span>
                  </td>
                  <td class="actions">
                    <router-link v-if="task.status === 'active'" class="btn btn-sm btn-primary" :to="`/tasks/${task.id}/process`">处理</router-link>
                    <button v-if="task.status === 'active'" class="btn btn-sm btn-secondary" @click="returnTask(task)">退回</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3>操作历史</h3></div>
        <div class="card-body">
          <div v-if="!item.history?.length" class="text-muted" style="font-size:13px">暂无记录</div>
          <div v-else class="timeline">
            <div v-for="h in item.history" :key="h.id" class="timeline-item">
              <div class="timeline-dot" :class="{ active: h.action === 'created' }"></div>
              <div class="timeline-content">
                <div class="time">{{ h.created_at?.slice(0,19).replace('T',' ') }}</div>
                <div class="title">
                  <strong>{{ h.operator }}</strong>
                  <template v-if="h.action === 'created'">创建了物料</template>
                  <template v-else-if="h.action === 'transitioned'">执行流转：{{ statusLabels[h.from_status] || h.from_status }} → <strong>{{ statusLabels[h.to_status] || h.to_status }}</strong></template>
                  <template v-else-if="h.action === 'attribute_updated'">更新了属性 <code>{{ h.field_key }}</code></template>
                  <template v-else>{{ h.action }}</template>
                </div>
                <div class="desc" v-if="h.comment">{{ h.comment }}</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '../stores/auth.js'
import StatusBadge from '../components/StatusBadge.vue'
import api from '../api.js'

const route = useRoute()
const auth = useAuthStore()
const loading = ref(true)
const item = ref({})
const availableActions = ref([])
const regenerating = ref(false)
const propDefMap = ref({})
const workflow = ref({ tasks: [] })

const statusLabels = {
  draft: '草稿', engineering_done: '工程部完成', qc_done: '质检部完成',
  warehouse_done: '仓储部完成', purchase_done: '采购部完成', finance_done: '财务部完成',
  strategic_purchase_done: '战略采购部完成', execution_purchase_done: '执行采购部完成',
  logistics_done: '物流部完成', pmc_done: 'PMC部完成', project_done: '项目部完成',
  approved: '已批准', rejected: '已驳回',
}

function attrDisplayName(key) {
  return propDefMap.value[key] || key
}

function segmentTypeLabel(type) {
  return { fixed: '固定值', field: '用户输入', lookup: '选项映射', autonum: '自动流水' }[type] || type
}

function formatDate(value) {
  return value ? value.slice(0, 19).replace('T', ' ') : '-'
}

async function fetchItem() {
  loading.value = true
  try {
    const [itemRes, actionsRes, propRes, workflowRes] = await Promise.all([
      api.get(`/items/${route.params.id}`),
      api.get('/workflow/available-actions', { params: { item_id: route.params.id } }).catch(() => ({ data: [] })),
      api.get('/property-defs'),
      api.get(`/workflow/items/${route.params.id}`).catch(() => ({ data: { tasks: [] } })),
    ])
    item.value = itemRes.data
    availableActions.value = actionsRes.data || []
    workflow.value = workflowRes.data || { tasks: [] }
    const map = {}
    for (const pd of propRes.data) map[pd.column_name] = pd.display_name
    propDefMap.value = map
  } catch {} finally { loading.value = false }
}

async function doTransition(act) {
  if (!confirm(`确认将物料流转至「${statusLabels[act.to_status] || act.to_status}」？`)) return
  try {
    await api.post(`/items/${route.params.id}/transition`, { comment: `${auth.displayName} 确认` })
    fetchItem()
  } catch (e) { alert(e.response?.data?.detail || '操作失败') }
}

async function regenerateDesc() {
  regenerating.value = true
  try {
    const res = await api.post(`/items/${route.params.id}/regenerate-description`)
    item.value.description = res.data.description
    item.value.description_en = res.data.description_en
  } catch (e) {
    alert(e.response?.data?.detail || '重新生成描述失败')
  } finally { regenerating.value = false }
}

async function returnTask(task) {
  try {
    const targets = (await api.get(`/workflow/tasks/${task.id}/return-targets`)).data || []
    if (!targets.length) return alert('没有可退回目标')
    const labels = targets.map((t, i) => `${i + 1}. ${t.node_name} (${t.role_name})`).join('\n')
    const selected = prompt(`选择退回目标序号：\n${labels}`)
    const idx = Number(selected) - 1
    if (!targets[idx]) return
    const reason = prompt('退回原因')
    if (!reason) return
    await api.post(`/workflow/tasks/${task.id}/return`, { target_task_id: targets[idx].id, reason })
    fetchItem()
  } catch (e) {
    alert(e.response?.data?.detail || '退回失败')
  }
}

onMounted(fetchItem)
</script>
