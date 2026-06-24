<template>
  <div>
    <div class="page-header">
      <div><h2>编码规则</h2><div class="subtitle">按物料大类配置分段编码规则</div></div>
    </div>
    <div class="card">
      <div class="card-body" v-if="loading">加载中...</div>
      <div v-else-if="!rules.length" class="card-body"><div class="empty-state"><p>暂无编码规则</p></div></div>
      <template v-else v-for="rule in rules" :key="rule.id">
        <div style="padding:16px 20px;border-bottom:1px solid var(--gray-200)">
          <div class="flex items-center justify-between">
            <div>
              <strong>{{ rule.rule_name }}</strong>
              <span class="text-muted" style="margin-left:8px;font-size:12px">大类 ID: {{ rule.category_id }}</span>
              <span class="status-badge" :class="rule.active ? 'status-approved' : 'status-draft'" style="margin-left:8px">{{ rule.active ? '已启用' : '未启用' }}</span>
            </div>
          </div>
          <div class="mt-2 flex gap-2" style="flex-wrap:wrap">
            <div v-for="seg in rule.segments" :key="seg.seq" class="segment-card" style="margin-bottom:0;flex:0 1 auto">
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
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api.js'

const rules = ref([])
const loading = ref(true)

function segTypeLabel(seg) {
  const map = { fixed: '固定值', field: '输入值', lookup: '查表映射', autonum: '自动流水' }
  return map[seg.segment_type] || seg.segment_type
}

onMounted(async () => {
  rules.value = (await api.get('/coding-rules')).data
  loading.value = false
})
</script>
