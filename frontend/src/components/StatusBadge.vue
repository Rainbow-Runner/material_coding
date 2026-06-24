<template>
  <span class="status-badge" :class="'status-' + status">
    {{ labels[status] || status }}
  </span>
</template>

<script setup>
defineProps({ status: String })
const labels = {
  draft: '草稿',
  engineering_done: '工程部完成',
  qc_done: '质检部完成',
  warehouse_done: '仓储部完成',
  purchase_done: '采购部完成',
  finance_done: '财务部完成',
  approved: '已批准',
  rejected: '已驳回',
}
</script>
