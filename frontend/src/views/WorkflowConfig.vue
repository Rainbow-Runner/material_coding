<template>
  <div>
    <div class="page-header">
      <div>
        <h2>流程模板</h2>
        <div class="subtitle">维护流程图、节点角色、字段权限，并绑定到物料大类</div>
      </div>
      <button class="btn btn-primary" @click="createTemplate">新建模板</button>
    </div>

    <div class="workflow-shell">
      <aside class="card template-panel">
        <div class="card-header"><h3>模板列表</h3></div>
        <div v-if="loading" class="card-body">加载中...</div>
        <div v-else class="template-list">
          <button
            v-for="tpl in templates"
            :key="tpl.id"
            class="template-item"
            :class="{ active: selected?.id === tpl.id }"
            @click="selectTemplate(tpl)"
          >
            <span>{{ tpl.name }}</span>
            <span class="status-badge" :class="tpl.status === 'published' ? 'status-approved' : 'status-draft'">
              {{ tpl.status }}
            </span>
          </button>
        </div>
      </aside>

      <main class="workflow-main">
        <div v-if="!selected" class="card">
          <div class="card-body">
            <div class="empty-state"><p>请选择或新建流程模板</p></div>
          </div>
        </div>

        <template v-else>
          <section class="card template-card">
            <div class="card-header">
              <h3>模板信息</h3>
              <div class="flex gap-2">
                <button class="btn btn-sm btn-secondary" @click="cloneTemplate">复制新版本</button>
                <button class="btn btn-sm btn-primary" @click="publishTemplate" :disabled="readonly">发布</button>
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
                <div class="form-group" style="flex:0 0 200px">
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
          </section>

          <section class="editor-grid">
            <div class="card canvas-card">
              <div class="canvas-toolbar">
                <div>
                  <h3>流程画布</h3>
                  <div class="canvas-hint">{{ readonly ? '已发布模板只读' : '拖拽节点调整位置，拖拽节点手柄创建连线' }}</div>
                </div>
                <div class="canvas-actions">
                  <select v-model="quickNodeType" class="form-control compact" :disabled="readonly">
                    <option value="task">任务</option>
                    <option value="start">开始</option>
                    <option value="parallel_split">并行拆分</option>
                    <option value="parallel_join">并行汇聚</option>
                    <option value="end">结束</option>
                  </select>
                  <button class="btn btn-sm btn-secondary" @click="autoLayout" :disabled="readonly || !selected.nodes.length">自动排列</button>
                  <button class="btn btn-sm btn-primary" @click="createNodeFromCanvas" :disabled="readonly">新增节点</button>
                  <button class="btn btn-sm btn-danger" @click="deleteSelectedEdge" :disabled="readonly || !selectedEdge">删除连线</button>
                </div>
              </div>
              <div v-if="readonly" class="readonly-notice">
                <span>当前模板已发布，节点、端点和连线不可直接修改。</span>
                <button class="btn btn-sm btn-secondary" @click="cloneTemplate">复制新版本后编辑</button>
              </div>

              <VueFlow
                class="workflow-canvas"
                :nodes="flowNodes"
                :edges="flowEdges"
                :nodes-draggable="!readonly"
                :nodes-connectable="!readonly"
                :elements-selectable="true"
                :connection-line-type="ConnectionLineType.Step"
                fit-view-on-init
                @node-click="handleNodeClick"
                @node-drag-stop="handleNodeDragStop"
                @connect="handleConnect"
                @edge-click="handleEdgeClick"
              >
                <template #node-workflow="{ data }">
                  <div class="workflow-node-body" :class="`node-${data.node.node_type}`">
                    <Handle
                      v-for="handle in nodeHandles(data.node)"
                      :id="handle.id"
                      :key="handle.id"
                      :type="handle.type"
                      :position="handle.position"
                      :class="['flow-handle', `handle-${handle.id}`]"
                    />
                    <div class="node-title">{{ data.node.name }}</div>
                    <div class="node-meta">{{ nodeTypeLabel(data.node) }}</div>
                  </div>
                </template>
              </VueFlow>
            </div>

            <aside class="card detail-panel">
              <div class="card-header">
                <h3>{{ editingNodeId ? '节点属性' : '新建节点' }}</h3>
                <button class="btn btn-sm btn-secondary" @click="resetNodeForm" :disabled="readonly">清空</button>
              </div>
              <div class="card-body">
                <div class="form-group">
                  <label>节点键</label>
                  <input v-model="nodeForm.node_key" class="form-control" :disabled="readonly || Boolean(editingNodeId)" />
                </div>
                <div class="form-group">
                  <label>名称</label>
                  <input v-model="nodeForm.name" class="form-control" :disabled="readonly" />
                </div>
                <div class="form-row">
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
                </div>
                <div class="form-row">
                  <div class="form-group">
                    <label>X</label>
                    <input v-model.number="nodeForm.position_x" type="number" class="form-control" :disabled="readonly" />
                  </div>
                  <div class="form-group">
                    <label>Y</label>
                    <input v-model.number="nodeForm.position_y" type="number" class="form-control" :disabled="readonly" />
                  </div>
                </div>
                <div class="form-group">
                  <label>执行角色</label>
                  <div class="check-list" :class="{ disabled: readonly || nodeForm.node_type !== 'task' }">
                    <label v-for="role in roles" :key="role.id" class="check-row">
                      <input
                        type="checkbox"
                        :value="role.id"
                        :checked="nodeForm.role_ids.includes(role.id)"
                        :disabled="readonly || nodeForm.node_type !== 'task'"
                        @change="toggleRole(role.id)"
                      />
                      <span>{{ role.label }}</span>
                    </label>
                    <div v-if="!roles.length" class="text-muted">暂无角色</div>
                  </div>
                </div>
                <div class="form-group">
                  <label>字段权限</label>
                  <div class="field-permission-list" :class="{ disabled: readonly || nodeForm.node_type !== 'task' }">
                    <div class="field-permission-head">
                      <span>字段</span>
                      <span>可见</span>
                      <span>编辑</span>
                      <span>必填</span>
                      <span>锁定</span>
                    </div>
                    <div v-for="prop in props" :key="prop.column_name" class="field-permission-row">
                      <label class="field-name">
                        <input
                          type="checkbox"
                          :checked="Boolean(nodeForm.field_permissions[prop.column_name]?.visible)"
                          :disabled="readonly || nodeForm.node_type !== 'task'"
                          @change="toggleFieldPermission(prop.column_name, 'visible')"
                        />
                        <span>{{ prop.display_name }}</span>
                      </label>
                      <input
                        type="checkbox"
                        :checked="Boolean(nodeForm.field_permissions[prop.column_name]?.visible)"
                        :disabled="readonly || nodeForm.node_type !== 'task'"
                        @change="toggleFieldPermission(prop.column_name, 'visible')"
                      />
                      <input
                        type="checkbox"
                        :checked="Boolean(nodeForm.field_permissions[prop.column_name]?.editable)"
                        :disabled="readonly || nodeForm.node_type !== 'task'"
                        @change="toggleFieldPermission(prop.column_name, 'editable')"
                      />
                      <input
                        type="checkbox"
                        :checked="Boolean(nodeForm.field_permissions[prop.column_name]?.required)"
                        :disabled="readonly || nodeForm.node_type !== 'task'"
                        @change="toggleFieldPermission(prop.column_name, 'required')"
                      />
                      <input
                        type="checkbox"
                        :checked="Boolean(nodeForm.field_permissions[prop.column_name]?.lock_on_complete)"
                        :disabled="readonly || nodeForm.node_type !== 'task'"
                        @change="toggleFieldPermission(prop.column_name, 'lock_on_complete')"
                      />
                    </div>
                    <div v-if="!props.length" class="text-muted">暂无字段定义</div>
                  </div>
                </div>
                <div class="flex gap-2" style="justify-content:flex-end">
                  <button class="btn btn-danger" @click="deleteCurrentNode" :disabled="readonly || !editingNodeId">删除节点</button>
                  <button class="btn btn-primary" @click="saveNode" :disabled="readonly">{{ editingNodeId ? '保存节点' : '添加节点' }}</button>
                </div>
              </div>
            </aside>
          </section>

          <section class="card edge-card">
            <div class="card-header"><h3>连线明细</h3></div>
            <div class="table-wrap">
              <table>
                <thead><tr><th>来源</th><th>目标</th><th>类型</th><th></th></tr></thead>
                <tbody>
                  <tr v-for="edge in selected.edges" :key="edge.id" :class="{ selected: selectedEdge?.id === edge.id }">
                    <td>{{ nodeName(edge.from_node_id) }}</td>
                    <td>{{ nodeName(edge.to_node_id) }}</td>
                    <td>{{ edge.edge_type }}</td>
                    <td class="actions">
                      <button class="btn btn-sm btn-danger" @click="deleteEdge(edge)" :disabled="readonly">删除</button>
                    </td>
                  </tr>
                  <tr v-if="!selected.edges.length"><td colspan="4" class="text-muted">暂无连线</td></tr>
                </tbody>
              </table>
            </div>
          </section>
        </template>
      </main>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { ConnectionLineType, Handle, MarkerType, Position, VueFlow, useVueFlow } from '@vue-flow/core'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import api from '../api.js'

const loading = ref(true)
const templates = ref([])
const selected = ref(null)
const roles = ref([])
const props = ref([])
const categories = ref([])
const bindCategoryId = ref('')
const selectedEdge = ref(null)
const quickNodeType = ref('task')

const templateForm = reactive({ name: '', description: '' })
const nodeForm = reactive({
  node_key: '',
  name: '',
  node_type: 'task',
  completion_policy: 'all',
  role_ids: [],
  field_permissions: {},
  position_x: 0,
  position_y: 0,
})
const editingNodeId = ref(null)
const readonly = computed(() => selected.value?.status === 'published')
const { fitView } = useVueFlow()

const flowNodes = computed(() => {
  return (selected.value?.nodes || []).map((node, index) => {
    const position = nodePosition(node, index)
    return {
      id: String(node.id),
      type: 'workflow',
      position,
      class: `workflow-node node-${node.node_type}`,
      data: { node },
      draggable: !readonly.value,
      connectable: !readonly.value,
    }
  })
})

const flowEdges = computed(() => {
  return (selected.value?.edges || []).map(edge => ({
    id: String(edge.id),
    source: String(edge.from_node_id),
    target: String(edge.to_node_id),
    sourceHandle: edgeSourceHandle(edge),
    targetHandle: edgeTargetHandle(edge),
    type: 'step',
    label: edge.edge_type === 'return' ? '退回' : '',
    animated: edge.edge_type === 'return',
    markerEnd: { type: MarkerType.ArrowClosed },
    class: `workflow-edge edge-${edge.edge_type}`,
    pathOptions: { offset: edge.edge_type === 'return' ? 42 : 28 },
    data: { edge },
  }))
})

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
  await nextTick()
  fitView({ padding: 0.18, duration: 200 })
}

function selectTemplate(tpl) {
  selected.value = tpl
  selectedEdge.value = null
  templateForm.name = tpl.name
  templateForm.description = tpl.description || ''
  resetNodeForm()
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
  nodeForm.field_permissions = {}
  nodeForm.position_x = nextNodePosition().x
  nodeForm.position_y = nextNodePosition().y
  editingNodeId.value = null
}

function nodePayload() {
  if (!nodeForm.node_key || !nodeForm.name) {
    alert('请填写节点键和名称')
    return null
  }
  const field_permissions = Object.entries(nodeForm.field_permissions)
    .filter(([, permission]) => permission.visible || permission.editable || permission.required || permission.lock_on_complete)
    .map(([attr_key, permission]) => ({
    attr_key,
    visible: Boolean(permission.visible || permission.editable || permission.required),
    editable: Boolean(permission.editable),
    required: Boolean(permission.required),
    lock_on_complete: Boolean(permission.lock_on_complete),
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
  try {
    if (editingNodeId.value) {
      await api.put(`/workflow/nodes/${editingNodeId.value}`, payload)
    } else {
      await api.post(`/workflow/templates/${selected.value.id}/nodes`, payload)
    }
    await fetchAll(selected.value.id)
    resetNodeForm()
  } catch (err) {
    alert(`保存节点失败：${requestError(err)}`)
  }
}

async function createNodeFromCanvas() {
  if (readonly.value) {
    alert('已发布模板不能直接新增节点，请复制新版本后编辑')
    return
  }
  const type = quickNodeType.value
  const name = prompt('节点名称')
  if (!name) return
  const keyBase = name.toLowerCase().replace(/[^a-z0-9_]+/g, '_').replace(/^_+|_+$/g, '') || type
  const nodeKey = uniqueNodeKey(keyBase)
  const pos = nextNodePosition()
  const payload = {
    node_key: nodeKey,
    name,
    node_type: type,
    completion_policy: 'all',
    role_ids: [],
    field_permissions: [],
    position_x: pos.x,
    position_y: pos.y,
  }
  try {
    const res = await api.post(`/workflow/templates/${selected.value.id}/nodes`, payload)
    await fetchAll(selected.value.id)
    const created = selected.value?.nodes?.find(n => n.id === res.data.id)
    if (created) editNode(created)
  } catch (err) {
    alert(`新增节点失败：${requestError(err)}`)
  }
}

function editNode(node) {
  editingNodeId.value = node.id
  nodeForm.node_key = node.node_key
  nodeForm.name = node.name
  nodeForm.node_type = node.node_type
  nodeForm.completion_policy = node.completion_policy
  nodeForm.role_ids = [...(node.role_ids || [])]
  nodeForm.field_permissions = {}
  for (const fp of node.field_permissions || []) {
    nodeForm.field_permissions[fp.attr_key] = {
      visible: Boolean(fp.visible),
      editable: Boolean(fp.editable),
      required: Boolean(fp.required),
      lock_on_complete: Boolean(fp.lock_on_complete),
    }
  }
  nodeForm.position_x = node.position_x || 0
  nodeForm.position_y = node.position_y || 0
}

function toggleRole(roleId) {
  const id = Number(roleId)
  if (nodeForm.role_ids.includes(id)) {
    nodeForm.role_ids = nodeForm.role_ids.filter(item => item !== id)
  } else {
    nodeForm.role_ids = [...nodeForm.role_ids, id]
  }
}

function ensureFieldPermission(attrKey) {
  if (!nodeForm.field_permissions[attrKey]) {
    nodeForm.field_permissions[attrKey] = {
      visible: false,
      editable: false,
      required: false,
      lock_on_complete: false,
    }
  }
  return nodeForm.field_permissions[attrKey]
}

function toggleFieldPermission(attrKey, key) {
  const permission = ensureFieldPermission(attrKey)
  permission[key] = !permission[key]
  if (['editable', 'required'].includes(key) && permission[key]) {
    permission.visible = true
  }
  if (key === 'visible' && !permission.visible) {
    permission.editable = false
    permission.required = false
    permission.lock_on_complete = false
  }
  if (key === 'lock_on_complete' && permission.lock_on_complete) {
    permission.visible = true
  }
}

async function deleteCurrentNode() {
  const node = selected.value?.nodes?.find(n => n.id === editingNodeId.value)
  if (!node) return
  await deleteNode(node)
}

async function deleteNode(node) {
  if (!confirm(`删除节点 ${node.name}？`)) return
  try {
    await api.delete(`/workflow/nodes/${node.id}`)
    await fetchAll(selected.value.id)
    resetNodeForm()
  } catch (err) {
    alert(`删除节点失败：${requestError(err)}`)
  }
}

async function handleConnect(connection) {
  if (readonly.value || !connection.source || !connection.target) return
  if (connection.source === connection.target) {
    alert('不能连接到自身')
    return
  }
  const exists = selected.value.edges.some(edge =>
    String(edge.from_node_id) === String(connection.source) &&
    String(edge.to_node_id) === String(connection.target) &&
    edge.edge_type === 'forward'
  )
  if (exists) return
  try {
    await api.post(`/workflow/templates/${selected.value.id}/edges`, {
      from_node_id: Number(connection.source),
      to_node_id: Number(connection.target),
      edge_type: 'forward',
      condition: {},
    })
    await fetchAll(selected.value.id)
  } catch (err) {
    alert(`新增连线失败：${requestError(err)}`)
  }
}

async function handleNodeDragStop(event) {
  if (readonly.value) return
  const node = event.node
  if (!node?.id) return
  await api.put(`/workflow/nodes/${node.id}`, {
    position_x: Math.round(node.position.x),
    position_y: Math.round(node.position.y),
  })
  await fetchAll(selected.value.id)
}

function handleNodeClick(event) {
  const node = event.node?.data?.node
  if (node) editNode(node)
}

function handleEdgeClick(event) {
  selectedEdge.value = event.edge?.data?.edge || null
}

async function deleteSelectedEdge() {
  if (!selectedEdge.value) return
  await deleteEdge(selectedEdge.value)
}

async function deleteEdge(edge) {
  if (!confirm('删除该连线？')) return
  try {
    await api.delete(`/workflow/edges/${edge.id}`)
    selectedEdge.value = null
    await fetchAll(selected.value.id)
  } catch (err) {
    alert(`删除连线失败：${requestError(err)}`)
  }
}

async function autoLayout() {
  if (readonly.value) return
  const layout = buildLayeredLayout()
  try {
    await Promise.all(layout.map(({ id, x, y }) => api.put(`/workflow/nodes/${id}`, {
      position_x: x,
      position_y: y,
    })))
    await fetchAll(selected.value.id)
  } catch (err) {
    alert(`自动排列失败：${requestError(err)}`)
  }
}

function buildLayeredLayout() {
  const nodes = selected.value.nodes || []
  const edges = selected.value.edges || []
  const incoming = new Map(nodes.map(node => [node.id, 0]))
  const outgoing = new Map(nodes.map(node => [node.id, []]))
  edges.filter(edge => edge.edge_type === 'forward').forEach(edge => {
    incoming.set(edge.to_node_id, (incoming.get(edge.to_node_id) || 0) + 1)
    outgoing.get(edge.from_node_id)?.push(edge.to_node_id)
  })
  const queue = nodes.filter(node => (incoming.get(node.id) || 0) === 0)
  const layer = new Map(queue.map(node => [node.id, 0]))
  while (queue.length) {
    const current = queue.shift()
    for (const next of outgoing.get(current.id) || []) {
      layer.set(next, Math.max(layer.get(next) || 0, (layer.get(current.id) || 0) + 1))
      incoming.set(next, (incoming.get(next) || 0) - 1)
      if (incoming.get(next) === 0) {
        const nextNode = nodes.find(node => node.id === next)
        if (nextNode) queue.push(nextNode)
      }
    }
  }
  const grouped = new Map()
  nodes.forEach((node, index) => {
    const level = layer.get(node.id) ?? index
    if (!grouped.has(level)) grouped.set(level, [])
    grouped.get(level).push(node)
  })
  return nodes.map((node, index) => {
    const level = layer.get(node.id) ?? index
    const group = grouped.get(level) || [node]
    const row = group.findIndex(n => n.id === node.id)
    return {
      id: node.id,
      x: 80 + level * 260,
      y: 80 + row * 140,
    }
  })
}

function nodePosition(node, index) {
  if (node.position_x || node.position_y) {
    return { x: node.position_x || 0, y: node.position_y || 0 }
  }
  return {
    x: 80 + (index % 4) * 240,
    y: 80 + Math.floor(index / 4) * 140,
  }
}

function nextNodePosition() {
  const count = selected.value?.nodes?.length || 0
  return {
    x: 80 + (count % 4) * 240,
    y: 80 + Math.floor(count / 4) * 140,
  }
}

function uniqueNodeKey(base) {
  const existing = new Set((selected.value?.nodes || []).map(node => node.node_key))
  let key = base
  let i = 1
  while (existing.has(key)) {
    key = `${base}_${i++}`
  }
  return key
}

function nodeName(id) {
  return selected.value?.nodes?.find(n => n.id === id)?.name || id
}

function nodeTypeLabel(node) {
  return {
    start: '开始',
    task: '任务',
    parallel_split: '拆分',
    parallel_join: `汇聚:${node.completion_policy}`,
    end: '结束',
  }[node.node_type] || node.node_type
}

function nodeHandles(node) {
  const handles = []
  const add = (id, type, position) => handles.push({ id, type, position })
  if (node.node_type !== 'start') {
    add('in-left', 'target', Position.Left)
  }
  if (!['start', 'end'].includes(node.node_type)) {
    add('in-top', 'target', Position.Top)
    add('in-bottom', 'target', Position.Bottom)
  }
  if (node.node_type !== 'end') {
    add('out-right', 'source', Position.Right)
  }
  if (!['start', 'end'].includes(node.node_type)) {
    add('out-top', 'source', Position.Top)
    add('out-bottom', 'source', Position.Bottom)
  }
  return handles
}

function edgeSourceHandle(edge) {
  const from = selected.value?.nodes?.find(n => n.id === edge.from_node_id)
  const to = selected.value?.nodes?.find(n => n.id === edge.to_node_id)
  if (edge.edge_type === 'return') {
    return shouldRouteAbove(from, to) ? 'out-top' : 'out-bottom'
  }
  if (from?.node_type === 'parallel_split') {
    return isTargetBelow(from, to) ? 'out-bottom' : 'out-right'
  }
  return 'out-right'
}

function edgeTargetHandle(edge) {
  const from = selected.value?.nodes?.find(n => n.id === edge.from_node_id)
  const to = selected.value?.nodes?.find(n => n.id === edge.to_node_id)
  if (edge.edge_type === 'return') {
    return shouldRouteAbove(from, to) ? 'in-top' : 'in-bottom'
  }
  if (to?.node_type === 'parallel_join') {
    return isTargetBelow(from, to) ? 'in-top' : 'in-left'
  }
  return 'in-left'
}

function isTargetBelow(from, to) {
  return Number(to?.position_y || 0) > Number(from?.position_y || 0) + 40
}

function shouldRouteAbove(from, to) {
  return Number(to?.position_y || 0) <= Number(from?.position_y || 0)
}

function requestError(err) {
  return err?.response?.data?.detail || err?.message || '未知错误'
}

onMounted(fetchAll)
</script>

<style scoped>
.workflow-shell { display:grid; grid-template-columns:280px 1fr; gap:16px; align-items:start; }
.template-panel { position:sticky; top:16px; }
.template-list { padding:8px; display:flex; flex-direction:column; gap:6px; }
.template-item {
  border:1px solid var(--gray-200);
  background:white;
  border-radius:var(--radius);
  padding:10px 12px;
  display:flex;
  justify-content:space-between;
  align-items:center;
  cursor:pointer;
  text-align:left;
}
.template-item.active { border-color:var(--primary); background:var(--gray-50); }
.workflow-main { min-width:0; }
.template-card { margin-bottom:16px; }
.editor-grid { display:grid; grid-template-columns:minmax(0, 1fr) 340px; gap:16px; align-items:start; }
.canvas-card { overflow:hidden; }
.canvas-toolbar {
  height:58px;
  padding:10px 14px;
  border-bottom:1px solid var(--gray-200);
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:12px;
}
.canvas-toolbar h3 { font-size:14px; font-weight:600; color:var(--gray-700); }
.canvas-hint { font-size:12px; color:var(--gray-400); margin-top:2px; }
.canvas-actions { display:flex; align-items:center; gap:8px; flex-wrap:wrap; justify-content:flex-end; }
.form-control.compact { width:120px; height:30px; padding:4px 8px; font-size:12px; }
.readonly-notice {
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:12px;
  padding:10px 14px;
  border-bottom:1px solid #f0dba4;
  background:#fff9e8;
  color:#8a6514;
  font-size:12px;
}
.workflow-canvas {
  height:620px;
  background:
    linear-gradient(90deg, rgba(228,231,235,.55) 1px, transparent 1px),
    linear-gradient(rgba(228,231,235,.55) 1px, transparent 1px),
    #fbfcfd;
  background-size:24px 24px;
}
.detail-panel { position:sticky; top:16px; }
.detail-panel .form-group { margin-bottom:12px; }
.check-list {
  max-height:150px;
  overflow:auto;
  border:1px solid var(--gray-200);
  border-radius:var(--radius);
  background:#fff;
  padding:6px;
}
.check-row {
  display:flex;
  align-items:center;
  gap:8px;
  min-height:28px;
  padding:4px 6px;
  border-radius:4px;
  cursor:pointer;
  font-size:13px;
}
.check-row:hover { background:var(--gray-50); }
.check-row input { flex:0 0 auto; }
.field-permission-list {
  max-height:260px;
  overflow:auto;
  border:1px solid var(--gray-200);
  border-radius:var(--radius);
  background:#fff;
}
.field-permission-head,
.field-permission-row {
  display:grid;
  grid-template-columns:minmax(118px, 1fr) 42px 42px 42px 42px;
  align-items:center;
  gap:4px;
}
.field-permission-head {
  position:sticky;
  top:0;
  z-index:1;
  min-height:30px;
  padding:0 8px;
  background:var(--gray-50);
  border-bottom:1px solid var(--gray-200);
  color:var(--gray-400);
  font-size:11px;
  font-weight:600;
}
.field-permission-row {
  min-height:34px;
  padding:4px 8px;
  border-bottom:1px solid var(--gray-100);
}
.field-permission-row:last-child { border-bottom:none; }
.field-permission-row:hover { background:var(--gray-50); }
.field-name {
  display:flex;
  align-items:center;
  gap:6px;
  min-width:0;
  cursor:pointer;
  font-size:12px;
}
.field-name span {
  overflow:hidden;
  text-overflow:ellipsis;
  white-space:nowrap;
}
.field-permission-row > input,
.field-permission-head > span:not(:first-child) {
  justify-self:center;
}
.check-list.disabled,
.field-permission-list.disabled {
  opacity:.65;
  background:var(--gray-50);
}
.edge-card { margin-top:16px; }
tr.selected td { background:var(--primary-light); }

:deep(.workflow-node) {
  border:none;
  background:transparent;
  box-shadow:none;
}
:deep(.workflow-node.selected) {
  box-shadow:none;
}
:deep(.workflow-node.selected .workflow-node-body) {
  border-color:var(--primary);
  box-shadow:0 0 0 3px rgba(36,144,239,.18);
}
:deep(.workflow-node-body) {
  position:relative;
  width:154px;
  min-height:62px;
  border:1px solid #cdd0d5;
  border-radius:8px;
  background:#fff;
  color:var(--gray-700);
  box-shadow:var(--shadow-sm);
  display:flex;
  flex-direction:column;
  align-items:center;
  justify-content:center;
  text-align:center;
  padding:10px 12px;
}
:deep(.node-title) {
  max-width:128px;
  font-size:12px;
  font-weight:600;
  line-height:1.3;
  overflow-wrap:anywhere;
}
:deep(.node-meta) {
  margin-top:3px;
  font-size:11px;
  color:var(--gray-400);
  line-height:1.2;
}
:deep(.node-start),
:deep(.node-end) {
  width:118px;
  border-radius:999px;
  background:#eef8f0;
  border-color:#91c89c;
}
:deep(.node-end) {
  background:#fff3f3;
  border-color:#e9a5a5;
}
:deep(.node-parallel_split),
:deep(.node-parallel_join) {
  width:128px;
  min-height:72px;
  border-radius:14px;
  background:#fff9e8;
  border-color:#e6c36a;
}
:deep(.flow-handle) {
  width:9px;
  height:9px;
  border:2px solid #fff;
  background:#6c7278;
  box-shadow:0 0 0 1px rgba(76,81,87,.2);
}
:deep(.flow-handle:hover) {
  background:var(--primary);
}
:deep(.handle-out-right) {
  right:-5px;
}
:deep(.handle-in-left) {
  left:-5px;
}
:deep(.handle-in-top) {
  top:-5px;
  left:42%;
}
:deep(.handle-out-top) {
  top:-5px;
  left:58%;
}
:deep(.handle-in-bottom) {
  bottom:-5px;
  left:42%;
}
:deep(.handle-out-bottom) {
  bottom:-5px;
  left:58%;
}
:deep(.vue-flow__connection-path) {
  stroke:var(--primary);
  stroke-width:2;
}
:deep(.edge-return path) {
  stroke:#e85555;
  stroke-dasharray:6 4;
}
:deep(.edge-forward path) {
  stroke:#6c7278;
}
:deep(.workflow-edge path) {
  stroke-width:2;
}
:deep(.vue-flow__edge.selected path) {
  stroke:var(--primary);
  stroke-width:2.5;
}

@media (max-width: 1100px) {
  .workflow-shell,
  .editor-grid { grid-template-columns:1fr; }
  .template-panel,
  .detail-panel { position:static; }
  .workflow-canvas { height:520px; }
}
</style>
