<script setup>
import { t as uiText } from '../i18n/index.js'

import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { publishCommand } from '../publish/client'
import { listEngagementContexts, stageExistingEngagementContext, stageEngagementContext } from '../engagement/context'
import { creationClient } from '../creationClient'
import { cleanReference, creationError, PLATFORM_CHOICES } from '../../../toolkit-web/web/src/creation/client.mjs'
const props = defineProps({ project: Object, ownerId: [String, Number] })
const emit = defineEmits(['changed'])
const router = useRouter(), intents = ref([]), attempts = ref([]), receipts = ref([]), contexts = ref([]), error = ref(''), busy = ref(false)
let epoch = 0
const names = Object.fromEntries(PLATFORM_CHOICES.map(row => [row.id, row.label]))
const states = { prepared: '等待核对', preparing: '正在填写', ready: '可确认提交', submitting: '正在提交，勿重复操作', unknown: '结果待核实', accepted: '平台已接受', failed: '失败', cancelled: '已取消', succeeded: '已完成', running: '进行中', pending: '等待执行' }
async function load() {
  const ticket = ++epoch; intents.value = []; attempts.value = []; receipts.value = []; contexts.value = []; error.value = ''; busy.value = true
  try {
    const history = await publishCommand('publish_history')
    if (ticket !== epoch) return
    intents.value = history.intents.filter(row => String(row.snapshot.projectId) === String(props.project.id))
    const ids = new Set(intents.value.map(row => row.intentId))
    attempts.value = history.attempts.filter(row => ids.has(row.intentId))
    receipts.value = history.receipts.filter(row => ids.has(row.intentId) || String(row.projectId) === String(props.project.id))
    const result = await listEngagementContexts(props.project.id)
    if (ticket === epoch) contexts.value = result.contexts || []
  } catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
watch(() => [props.ownerId, props.project.id], load, { immediate: true })
async function interact(receipt) {
  const ticket = epoch
  try { await stageEngagementContext({ receiptId: receipt.receiptId, projectId: props.project.id }); if (ticket === epoch) await router.push('/engagement/interaction') }
  catch (e) { if (ticket === epoch) error.value = creationError(e) }
}
function reopen(context) { stageExistingEngagementContext(context.contextId); router.push('/engagement/interaction') }
async function attach(context) {
  const ticket = epoch
  try {
    const source = cleanReference(context.receiptRef)
    if (!source) throw Error(uiText("此人工上下文没有原始发布回执，请在复盘中使用明确的人工链接"))
    const references = props.project.references.map(cleanReference)
    const same = row => ['namespace','id','version','device_ref'].every(key => (row[key] || '') === (source[key] || ''))
    if (!references.some(same)) references.push(source)
    const project = await creationClient.updateProject(props.project.id, { expected_rev: props.project.rev, references })
    if (ticket === epoch) emit('changed', project)
  } catch (e) { if (ticket === epoch) error.value = creationError(e) }
}
</script>
<template>
  <section class="creation-card">
    <div class="creation-section-heading"><div><h2>{{ $t("发布与互动记录") }}</h2><p>{{ $t("读取当前电脑和当前账号的实际记录；刷新不会提交或执行任务。") }}</p></div><el-button :loading="busy" @click="load">{{ $t("刷新记录") }}</el-button></div>
    <el-alert v-if="error" :title="$t(error)" type="error" :closable="false" />
    <p v-if="!intents.length && !busy" class="creation-muted">{{ $t("本机尚未找到这条作品的发布意图。先从“成片与交付”选择确切版本。") }}</p>
    <div v-for="intent in intents" :key="intent.intentId" class="creation-record"><span>{{ $t(names[intent.platform]) }} · {{ intent.snapshot.title || $t("未填写标题") }}<small>{{ $t("交付包") }} {{ intent.snapshot.packageRevisionId }} {{ $t("· 产物") }} {{ intent.snapshot.outputRevisionId }}</small><small v-for="attempt in attempts.filter(row => row.intentId === intent.intentId)" :key="attempt.attemptId">{{ $t(states[attempt.state] || attempt.state) }}{{ attempt.error ? ' · ' + attempt.error : '' }}</small></span></div>
    <div v-for="receipt in receipts" :key="receipt.receiptId" class="creation-record"><span>{{ $t(names[receipt.platform]) }} · {{ receipt.visibility === 'visible' ? $t("已核对公开作品") : $t("可见状态未核实") }}<small>{{ receipt.canonicalUrl }}</small><small>{{ $t("回执关联原发布意图；公开页不能证明媒体字节与交付包完全一致。") }}</small></span><el-button @click="interact(receipt)">{{ $t("核对目标并进入互动") }}</el-button></div>
    <h3>{{ $t("互动上下文") }}</h3><p v-if="!contexts.length" class="creation-muted">{{ $t("暂没有关联的本机互动记录。") }}</p>
    <div v-for="context in contexts" :key="context.contextId" class="creation-record"><span>{{ context.targetSnapshot ? $t(names[context.targetSnapshot.platform]) : $t("目标待核对") }} · {{ context.targetSnapshot?.contentId || $t("尚未解析作品") }}<small>{{ { external_manual: $t("人工链接"), receipt_manual: $t("人工登记的本机回执"), receipt_adapter: $t("本机适配器回执") }[context.sourceKind] || $t("来源待核对") }} · {{ context.batches.length }} {{ $t("个实际批次") }}</small><small v-for="batch in context.batches" :key="batch.batchId">{{ $t("批次") }} {{ batch.batchId }}：{{ batch.tasks.map(task => $t(states[task.status] || task.status)).join('、') }}</small></span><div class="creation-toolbar"><el-button @click="reopen(context)">{{ $t("查看原任务") }}</el-button><el-button v-if="context.receiptRef" :disabled="!!project.archived_at" @click="attach(context)">{{ $t("关联回执用于复盘") }}</el-button></div></div>
  </section>
</template>
