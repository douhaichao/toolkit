<script setup>
import { ref, watch } from 'vue'
import { creationError } from './client.mjs'
const props = defineProps({ client: Object, ownerId: [String, Number], project: Object })
const emit = defineEmits(['open-record'])
const activity = ref(null), error = ref(''), busy = ref(false)
let epoch = 0
const labels = { completed: '原任务已完成', attention_required: '有记录需要处理', in_progress: '仍在处理中', stopped: '已停止', empty: '尚未关联执行记录', needs_device_check: '需在原设备核实', needs_review: '请在原工具查看' }
async function load() {
  const ticket = ++epoch; activity.value = null; error.value = ''; busy.value = true
  try { const result = await props.client.getProjectActivity(props.project.id); if (ticket === epoch) activity.value = result }
  catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
watch(() => [props.ownerId, props.project.id, props.project.rev], load, { immediate: true })
</script>
<template>
  <section class="creation-card">
    <div class="creation-section-heading"><div><h2>{{ $t("任务与费用") }}</h2><p>{{ $t("保留各原工具的状态，费用以实际钱包记录为准。") }}</p></div><el-button :loading="busy" @click="load">{{ $t("刷新") }}</el-button></div>
    <el-alert v-if="error" :title="$t(error)" type="error" :closable="false" />
    <template v-if="activity">
      <p>{{ $t(labels[activity.state] || '请逐项核实') }}</p>
      <div v-for="row in activity.records" :key="`${row.reference.namespace}:${row.reference.id}:${row.reference.version}`" class="creation-record"><span>{{ row.title }} #{{ $t(row.reference.id) }}<small>{{ $t("原状态：") }}{{ $t(row.originalStatus) }} · {{ $t(labels[row.category]) }}<template v-if="row.trust === 'local_reported'">{{ $t(" · 本机提供的记录") }}</template><template v-else-if="row.trust === 'client_reported'">{{ $t(" · 客户端执行记录，非账单凭证") }}</template></small></span><el-button v-if="['generation_attempt','video_insight','local_insight'].includes(row.reference.namespace)" link @click="emit('open-record', row.reference)">{{ $t("核实原记录") }}</el-button></div>
      <div class="creation-toolbar"><span>{{ $t("已结算 ¥") }}{{ $t(activity.fees.settled) }}</span><span>{{ $t("待结算预扣 ¥") }}{{ $t(activity.fees.reserved) }}</span><span>{{ $t("已退款 ¥") }}{{ $t(activity.fees.refunded) }}</span></div>
      <p class="creation-muted">{{ $t(activity.fees.note) }}</p>
      <p v-if="activity.fees.unlinkedCount || activity.fees.unknownExternalCount || activity.fees.partialRecordCount" class="creation-muted">{{ $t("尚未匹配账单：") }}{{ $t(activity.fees.unlinkedCount) }}{{ $t(" 项；仅有部分账单：") }}{{ $t(activity.fees.partialRecordCount || 0) }}{{ $t(" 项；需在供应商侧核对的本机执行：") }}{{ $t(activity.fees.unknownExternalCount) }}{{ $t(" 项。") }}</p>
      <details v-if="activity.fees.transactions.length"><summary>{{ $t("查看已关联账单") }}</summary><div v-for="bill in activity.fees.transactions" :key="bill.id" class="creation-record"><span>{{ $t(bill.title || '钱包流水') }} #{{ $t(bill.id) }}<small>{{ $t(bill.status) }}{{ $t(" · 预扣 ¥") }}{{ $t(bill.amount) }}<template v-if="bill.finalCost !== null">{{ $t(" · 结算 ¥") }}{{ $t(bill.finalCost) }}</template></small></span></div></details>
    </template>
  </section>
</template>
