<template>
  <div>
    <div class="page-header">
      <div><h2>流程模板</h2><div class="subtitle">维护节点、角色、字段权限、连线，并绑定到物料大类</div></div>
      <button class="btn btn-primary" @click="createTemplate">新建模板</button>
    </div>

    <div class="layout">
      <div class="card side">
        <div class="card-header"><h3>模板列表</h3></div>
        <div v-if="loading" class="card-body">加载中...</div>
        <div v-else class="list">
          <button v-for="tpl in templates" :key="tpl.id" class="list-item" :class="{ active: selected?.id === tpl.id }" @click="selectTemplate(tpl)">
            <span>{{ tpl.name }}</span>
            <span class="status-badge" :class="tpl.status === 'published' ? 'status-approved' : 'status-draft'">{{ tpl.status }}</span>
          </button>
        </div>
      </div>

      <div class="main">
        <div v-if="!selected" class="card"><div class="card-body"><div class="empty-state"><p>请选择或新建流程模板</p></div></div></div>
        <template v-else>
          <div class="card" style="margin-bottom:16px">
            <div class="card-header">
              <h3>模板信息</h3>
              <div class="flex gap-2">
                <button class="btn btn-sm btn-secondary" @click="cloneTemplate">复制新版本</button>
                <button class="btn btn-sm btn-primary" @click="publishTemplate" :disabled="selected.status === 'published'">发布</button>
              </div>
            </div>
            <div class="card-body">
              <div class="form-row">
                <div class="form-group">
                  <label>名称</label>
                  <input v-model="templateForm.name" class="form-control" :disabled="readonly" />
                </div>
                <div class="form-group">
                  <label>描述</label>
                  <input v-model="templateForm.description" class="form-control" :disabled="readonly" />
                </div>
                <div class="form-group" style="flex:0 0 180px">
                  <label>绑定物料大类</label>
                  <select v-model="bindCategoryId" class="form-control" :disabled="selected.status !== 'published'">
                    <option value="">请选择</option>
                    <option v-for="cat in categories" :key="cat.id" :value="cat.id">{{ cat.code }} - {{ cat.name }}</option>
                  </select>
                </div>
              </div>
              <div class="flex gap-2" style="justify-content:flex-end">
                <button class="btn btn-secondary" @click="saveTemplate" :disabled="readonly">保存模板</button>
                <button class="btn btn-primary" @click="bindTemplate" :disabled="selected.status !== 'published' || !bindCategoryId">绑定大类</button>
              </div>
            </div>
          </div>

          <div class="card" style="margin-bottom:16px">
            <div class="card-header"><h3>节点</h3></div>
            <div class="card-body">
              <div class="form-row">
                <div class="form-group"><label>节点键</label><input v-model="nodeForm.node_key" class="form-control" :disabled="readonly" /></div>
                <div class="form-group"><label>名称</label><input v-model="nodeForm.name" class="form-control" :disabled="readonly" /></div>
                <div class="form-group">
                  <label>类型</label>
                  <select v-model="nodeForm.node_type" class="form-control" :disabled="readonly">
                    <option value="start">start</option>
                    <option value="task">task</option>
                    <option value="parallel_split">parallel_split</option>
                    <option value="parallel_join">parallel_join</option>
                    <option value="end">end</option>
                  </select>
                </div>
                <div class="form-group">
                  <label>汇聚策略</label>
                  <select v-model="nodeForm.completion_policy" class="form-control" :disabled="readonly">
                    <option value="all">all</option>
                    <option value="any">any</option>
                  </select>
                </div>
                <div class="form-group" style="flex:0 0 100px"><label>X</label><input v-model.number="nodeForm.position_x" type="number" class="form-control" :disabled="readonly" /></div>
                <div class="form-group" style="flex:0 0 100px"><label>Y</label><input v-model.number="nodeForm.position_y" type="number" class="form-control" :disabled="readonly" /></div>
              </div>
              <div class="form-row">
                <div class="form-group">
                  <label>执行角色</label>
                  <select v-model="nodeForm.role_ids" class="form-control" multiple :disabled="readonly || nodeForm.node_type !== 'task'">
                    <option v-for="role in roles" :key="role.id" :value="role.id">{{ role.label }}</option>
                  </select>
                </div>
                <div class="form-group">
                  <label>字段权限</label>
                  <select v-model="nodeForm.attr_keys" class="form-control" multiple :disabled="readonly || nodeForm.node_type !== 'task'">
                    <option v-for="prop in props" :key="prop.column_name" :value="prop.column_name">{{ prop.display_name }}</option>
                  </select>
                </div>
              </div>
              <div class="flex gap-2" style="justify-content:flex-end">
                <button class="btn btn-secondary" @click="resetNodeForm" :disabled="readonly">清空</button>
                <button class="btn btn-primary" @click="saveNode" :disabled="readonly">{{ editingNodeId ? '保存节点' : '添加节点' }}</button>
              </div>
              <div class="table-wrap mt-3">
                <table>
                  <thead><tr><th>键</th><th>名称</th><th>类型</th><th>位置</th><th>角色</th><th>字段</th><th></th></tr></thead>
                  <tbody>
                    <tr v-for="node in selected.nodes" :key="node.id">
                      <td><code>{{ node.node_key }}</code></td>
                      <td>{{ node.name }}</td>
                      <td>{{ node.node_type }}</td>
                      <td>{{ node.position_x }}, {{ node.position_y }}</td>
                      <td>{{ node.role_names.join(', ') }}</td>
                      <td>{{ node.field_permissions.map(f => f.attr_key).join(', ') }}</td>
                      <td class="actions">
                        <button class="btn btn-sm btn-secondary" @click="editNode(node)" :disabled="readonly">编辑</button>
                        <button class="btn btn-sm btn-danger" @click="deleteNode(node)" :disabled="readonly">删除</button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-header"><h3>连线</h3></div>
            <div class="card-body">
              <div class="form-row">
                <div class="form-group">
                  <label>来源节点</label>
                  <select v-model="edgeForm.from_node_id" class="form-control" :disabled="readonly">
                    <option value="">请选择</option>
                    <option v-for="node in selected.nodes" :key="node.id" :value="node.id">{{ node.name }}</option>
                  </select>
                </div>
                <div class="form-group">
                  <label>目标节点</label>
                  <select v-model="edgeForm.to_node_id" class="form-control" :disabled="readonly">
                    <option value="">请选择</option>
                    <option v-for="node in selected.nodes" :key="node.id" :value="node.id">{{ node.name }}</option>
                  </select>
                </div>
                <div class="form-group">
                  <label>类型</label>
                  <select v-model="edgeForm.edge_type" class="form-control" :disabled="readonly">
                    <option value="forward">forward</option>
                    <option value="return">return</option>
                  </select>
                </div>
              </div>
              <div class="flex gap-2" style="justify-content:flex-end">
                <button class="btn btn-primary" @click="addEdge" :disabled="readonly">添加连线</button>
              </div>
              <div class="table-wrap mt-3">
                <table>
                  <thead><tr><th>来源</th><th>目标</th><th>类型</th><th></th></tr></thead>
                  <tbody>
                    <tr v-for="edge in selected.edges" :key="edge.id">
                      <td>{{ nodeName(edge.from_node_id) }}</td>
                      <td>{{ nodeName(edge.to_node_id) }}</td>
                      <td>{{ edge.edge_type }}</td>
                      <td class="actions"><button class="btn btn-sm btn-danger" @click="deleteEdge(edge)" :disabled="readonly">删除</button></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import api from '../api.js'

const loading = ref(true)
const templates = ref([])
const selected = ref(null)
const roles = ref([])
const props = ref([])
const categories = ref([])
const bindCategoryId = ref('')

const templateForm = reactive({ name: '', description: '' })
const nodeForm = reactive({ node_key: '', name: '', node_type: 'task', completion_policy: 'all', role_ids: [], attr_keys: [], position_x: 0, position_y: 0 })
const edgeForm = reactive({ from_node_id: '', to_node_id: '', edge_type: 'forward' })
const editingNodeId = ref(null)
const readonly = computed(() => selected.value?.status === 'published')

async function fetchAll(selectId = null) {
  loading.value = true
  const [tplRes, roleRes, propRes, catRes] = await Promise.all([
    api.get('/workflow/templates'),
    api.get('/roles'),
    api.get('/property-defs'),
    api.get('/categories'),
  ])
  templates.value = tplRes.data || []
  roles.value = roleRes.data || []
  props.value = propRes.data || []
  categories.value = catRes.data || []
  const next = templates.value.find(t => t.id === (selectId || selected.value?.id)) || templates.value[0] || null
  if (next) selectTemplate(next)
  loading.value = false
}

function selectTemplate(tpl) {
  selected.value = tpl
  templateForm.name = tpl.name
  templateForm.description = tpl.description || ''
  resetNodeForm()
  edgeForm.from_node_id = ''
  edgeForm.to_node_id = ''
}

async function createTemplate() {
  const name = prompt('模板名称')
  if (!name) return
  const res = await api.post('/workflow/templates', { name, description: '' })
  await fetchAll(res.data.id)
}

async function saveTemplate() {
  const res = await api.put(`/workflow/templates/${selected.value.id}`, { ...templateForm })
  await fetchAll(res.data.id)
}

async function cloneTemplate() {
  const res = await api.post(`/workflow/templates/${selected.value.id}/clone`)
  await fetchAll(res.data.id)
}

async function publishTemplate() {
  if (!confirm('发布后不可直接修改，确认发布？')) return
  const res = await api.post(`/workflow/templates/${selected.value.id}/publish`)
  await fetchAll(res.data.id)
}

async function bindTemplate() {
  await api.post(`/workflow/categories/${bindCategoryId.value}/bind`, {
    category_id: Number(bindCategoryId.value),
    workflow_template_id: selected.value.id,
  })
  alert('绑定成功')
}

function resetNodeForm() {
  nodeForm.node_key = ''
  nodeForm.name = ''
  nodeForm.node_type = 'task'
  nodeForm.completion_policy = 'all'
  nodeForm.role_ids = []
  nodeForm.attr_keys = []
  nodeForm.position_x = 0
  nodeForm.position_y = 0
  editingNodeId.value = null
}

function nodePayload() {
  if (!nodeForm.node_key || !nodeForm.name) return alert('请填写节点键和名称')
  const field_permissions = nodeForm.attr_keys.map(attr_key => ({
    attr_key,
    visible: true,
    editable: true,
    required: true,
    lock_on_complete: true,
  }))
  return {
    node_key: nodeForm.node_key,
    name: nodeForm.name,
    node_type: nodeForm.node_type,
    completion_policy: nodeForm.completion_policy,
    role_ids: nodeForm.node_type === 'task' ? nodeForm.role_ids.map(Number) : [],
    field_permissions: nodeForm.node_type === 'task' ? field_permissions : [],
    position_x: Number(nodeForm.position_x || 0),
    position_y: Number(nodeForm.position_y || 0),
  }
}

async function saveNode() {
  const payload = nodePayload()
  if (!payload) return
  if (editingNodeId.value) {
    await api.put(`/workflow/nodes/${editingNodeId.value}`, payload)
  } else {
    await api.post(`/workflow/templates/${selected.value.id}/nodes`, payload)
  }
  await fetchAll(selected.value.id)
  resetNodeForm()
}

function editNode(node) {
  editingNodeId.value = node.id
  nodeForm.node_key = node.node_key
  nodeForm.name = node.name
  nodeForm.node_type = node.node_type
  nodeForm.completion_policy = node.completion_policy
  nodeForm.role_ids = [...(node.role_ids || [])]
  nodeForm.attr_keys = (node.field_permissions || []).map(fp => fp.attr_key)
  nodeForm.position_x = node.position_x || 0
  nodeForm.position_y = node.position_y || 0
}

async function deleteNode(node) {
  if (!confirm(`删除节点 ${node.name}？`)) return
  await api.delete(`/workflow/nodes/${node.id}`)
  await fetchAll(selected.value.id)
}

async function addEdge() {
  if (!edgeForm.from_node_id || !edgeForm.to_node_id) return alert('请选择来源和目标节点')
  await api.post(`/workflow/templates/${selected.value.id}/edges`, {
    from_node_id: Number(edgeForm.from_node_id),
    to_node_id: Number(edgeForm.to_node_id),
    edge_type: edgeForm.edge_type,
    condition: {},
  })
  edgeForm.from_node_id = ''
  edgeForm.to_node_id = ''
  await fetchAll(selected.value.id)
}

async function deleteEdge(edge) {
  if (!confirm('删除该连线？')) return
  await api.delete(`/workflow/edges/${edge.id}`)
  await fetchAll(selected.value.id)
}

function nodeName(id) {
  return selected.value?.nodes?.find(n => n.id === id)?.name || id
}

onMounted(fetchAll)
</script>

<style scoped>
.layout { display:grid; grid-template-columns:280px 1fr; gap:16px; align-items:start; }
.side { position:sticky; top:16px; }
.list { padding:8px; display:flex; flex-direction:column; gap:6px; }
.list-item { border:1px solid var(--gray-200); background:white; border-radius:var(--radius); padding:10px 12px; display:flex; justify-content:space-between; align-items:center; cursor:pointer; text-align:left; }
.list-item.active { border-color:var(--primary); background:var(--gray-50); }
select[multiple] { min-height:96px; }
@media (max-width: 900px) { .layout { grid-template-columns:1fr; } .side { position:static; } }
</style>
