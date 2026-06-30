<template>
  <div>
    <div class="page-header">
      <div>
        <h2 style="font-family:monospace">{{ item.item_code }}</h2>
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
      <div class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>基本信息</h3></div>
        <div class="card-body">
          <div class="detail-grid">
            <div class="detail-item"><div class="label">物料编码</div><div class="value" style="font-family:monospace;font-weight:600">{{ item.item_code }}</div></div>
            <div class="detail-item"><div class="label">物料大类</div><div class="value">{{ item.category_name }}</div></div>
            <div class="detail-item"><div class="label">当前状态</div><div class="value"><StatusBadge :status="item.status" /></div></div>
            <div class="detail-item"><div class="label">创建人</div><div class="value">{{ item.creator_name }}</div></div>
            <div class="detail-item"><div class="label">创建时间</div><div class="value">{{ item.created_at?.slice(0,16).replace('T',' ') }}</div></div>
            <div class="detail-item" v-if="item.description"><div class="label">描述</div><div class="value">{{ item.description }}</div></div>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px">
        <div class="card-header"><h3>属性信息</h3></div>
        <div class="card-body">
          <div v-if="!Object.keys(item.attributes || {}).length" class="text-muted" style="font-size:13px">暂无属性数据</div>
          <div v-else class="detail-grid">
            <div class="detail-item" v-for="(val, key) in item.attributes" :key="key">
              <div class="label">{{ key }}</div>
              <div class="value">{{ val || '-' }}</div>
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
import { ref, onMounted, computed } from 'vue'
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

const statusLabels = {
  draft: '草稿', engineering_done: '工程部完成', qc_done: '质检部完成',
  warehouse_done: '仓储部完成', purchase_done: '采购部完成', finance_done: '财务部完成',
  approved: '已批准', rejected: '已驳回',
}

async function fetchItem() {
  loading.value = true
  try {
    const [itemRes, actionsRes] = await Promise.all([
      api.get(`/items/${route.params.id}`),
      api.get('/workflow/available-actions', { params: { item_id: route.params.id } }).catch(() => ({ data: [] }))
    ])
    item.value = itemRes.data
    availableActions.value = actionsRes.data || []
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
  } catch (e) {
    alert(e.response?.data?.detail || '重新生成描述失败')
  } finally { regenerating.value = false }
}

onMounted(fetchItem)
</script>
