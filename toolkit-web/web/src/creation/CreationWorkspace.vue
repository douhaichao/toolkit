<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessageBox } from '../i18n/messages.js'
import { creationError, REFERENCE_LABELS, AVAILABILITY_LABELS, cleanReference } from './client.mjs'
import { createDraftStore, submitProjectDraft } from './drafts.mjs'
import AssetPicker from './AssetPicker.vue'
import ScriptPanel from './ScriptPanel.vue'
import ObservationPanel from './ObservationPanel.vue'
import ActivityPanel from './ActivityPanel.vue'
import OutputPanel from './OutputPanel.vue'
import TemplatesPanel from './TemplatesPanel.vue'
import PlatformVariants from '../views/creation/PlatformVariants.vue'
import './creation.css'
const props = defineProps({ initialTab: String, client: Object, ownerId: [Number, String], projectId: { type: Number, default: 0 }, clientKind: { type: String, default: 'web' }, importLocal: Function, storageScope: { type: String, default: () => location.origin } })
const emit = defineEmits(['navigate', 'publish'])
const rows = ref([]), total = ref(0), page = ref(1), archived = ref(false), project = ref(null), title = ref(''), goal = ref(''), busy = ref(false), error = ref(''), dialog = ref(false), newTitle = ref(''), newGoal = ref(''), drafts = ref([]), activeTab = ref('assets'), metadataBaseRev = ref(0), metadataDirty = ref(false), metadataConflict = ref(false)
let epoch = 0
const accountKey = computed(() => props.ownerId ? `${props.storageScope}|${props.ownerId}` : '')
const store = computed(() => props.ownerId ? createDraftStore(localStorage, props.ownerId, { scope: props.storageScope }) : null)
function syncDrafts() { try { drafts.value = store.value?.list() || [] } catch (e) { error.value = creationError(e) } }
function metadataKey() { return `xiats.creation.metadata.v1.${encodeURIComponent(accountKey.value)}.${props.projectId}` }
function acceptProject(value) {
  project.value = value; title.value = value.title; goal.value = value.goal; metadataBaseRev.value = value.rev; metadataDirty.value = false; metadataConflict.value = false
  try {
    const raw = localStorage.getItem(metadataKey())
    if (raw) {
      const draft = JSON.parse(raw)
      title.value = draft.title; goal.value = draft.goal; metadataBaseRev.value = draft.baseRev
      metadataDirty.value = title.value !== value.title || goal.value !== value.goal
      metadataConflict.value = metadataDirty.value && draft.baseRev !== value.rev
    }
  } catch { error.value = '本机作品草稿无法读取，已展示服务端记录。' }
}
function keepMetadata() {
  if (!project.value) return
  metadataDirty.value = title.value !== project.value.title || goal.value !== project.value.goal
  try { localStorage.setItem(metadataKey(), JSON.stringify({ title: title.value, goal: goal.value, baseRev: metadataBaseRev.value })) }
  catch { error.value = '本机草稿存储不可用，请复制正在编辑的作品信息后再离开。' }
}
async function rebaseMetadata() {
  const ticket = epoch
  try {
    const latest = await props.client.getProject(props.projectId)
    if (ticket !== epoch) return
    await ElMessageBox.confirm(`服务端名称：${latest.title}\n服务端目标：${latest.goal || '未填写'}\n继续会保留你当前输入，下一次保存将覆盖以上两个字段。`, '合并作品信息', { confirmButtonText: '保留我的编辑', cancelButtonText: '返回对照' })
    if (ticket !== epoch) return
    project.value = latest; metadataBaseRev.value = latest.rev; metadataConflict.value = false; keepMetadata()
  } catch (e) { if (ticket === epoch && e !== 'cancel' && e !== 'close') error.value = creationError(e) }
}
async function load() {
  const ticket = ++epoch; rows.value = []; project.value = null; title.value = ''; goal.value = ''; metadataDirty.value = false; metadataConflict.value = false; error.value = ''; syncDrafts()
  if (!props.ownerId) return
  busy.value = true
  try {
    if (props.projectId) { const result = await props.client.getProject(props.projectId); if (ticket === epoch) acceptProject(result) }
    else { const result = await props.client.listProjects({ archived: archived.value, limit: 24, offset: (page.value - 1) * 24 }); if (ticket === epoch) { rows.value = result.rows; total.value = result.total } }
  } catch (e) { if (ticket === epoch) error.value = creationError(e, '作品暂时无法加载，请稍后重试。') }
  finally { if (ticket === epoch) busy.value = false }
}
watch(() => [props.ownerId, props.storageScope, props.projectId, archived.value, page.value], load, { immediate: true })
watch(() => props.initialTab, value => { if (['assets','script','templates','variants','outputs','observation','activity','execution'].includes(value)) activeTab.value = value }, {immediate:true})
function openActivity(reference) { if (reference.namespace === 'generation_attempt') go('human', {attemptId: Number(reference.id)}); else go('insights', {reportRef: cleanReference(reference), assetRef: undefined}) }
function go(tool, extra = {}) { emit('navigate', { tool, projectId: props.projectId, ...(tool === 'insights' && project.value?.selected_ref ? { assetRef: cleanReference(project.value.selected_ref) } : {}), ...extra }) }
async function projectRevision(value) {
  const ticket = epoch
  if (value.id !== project.value?.id) return
  try { const latest = await props.client.getProject(value.id); if (ticket === epoch) acceptProject(latest) }
  catch (e) { if (ticket === epoch) error.value = creationError(e) }
}
async function register(draft) {
  const ticket = epoch; const activeStore = store.value; busy.value = true; error.value = ''
  try {
    const result = await submitProjectDraft(props.client, activeStore, draft.id, () => ticket === epoch)
    if (ticket === epoch) { dialog.value = false; syncDrafts(); go('projects', { projectId: result.id }) }
  } catch (e) { if (ticket === epoch) { error.value = creationError(e); syncDrafts() } }
  finally { if (ticket === epoch) busy.value = false }
}
async function create() {
  try { const draft = store.value.create({ title: newTitle.value, goal: newGoal.value }); dialog.value = false; await register(draft) }
  catch (e) { error.value = creationError(e) }
}
async function saveMetadata() {
  keepMetadata()
  const ticket = epoch; busy.value = true; error.value = ''
  try { const value = await props.client.updateProject(project.value.id, { expected_rev: metadataBaseRev.value, title: title.value, goal: goal.value }); if (ticket === epoch) { localStorage.removeItem(metadataKey()); acceptProject(value) } }
  catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
async function archive(row) {
  const ticket = epoch
  try { await ElMessageBox.confirm(row.archived_at ? '恢复作品记录；已失效的原素材仍需在原位置核对。' : '归档后可从归档列表恢复，原文件、账单和平台内容都会保留。', row.archived_at ? '恢复作品' : '归档作品', { type: 'info' }) }
  catch { return }
  if (ticket !== epoch) return
  busy.value = true; error.value = ''
  try { const result = await props.client.archiveProject(row.id, row.rev, !row.archived_at); if (ticket === epoch) { if (props.projectId) acceptProject(result); else await load() } }
  catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
async function reviseReference(reference, index, direction = 0) {
  const ticket = epoch; busy.value = true; error.value = ''
  try {
    const references = project.value.references.map(cleanReference)
    if (direction) {
      const next = index + direction
      if (next < 0 || next >= references.length) return
      ;[references[index], references[next]] = [references[next], references[index]]
    }
    const result = await props.client.updateProject(project.value.id, { expected_rev: project.value.rev, references, selected_ref: direction ? cleanReference(project.value.selected_ref) : cleanReference(reference) })
    if (ticket === epoch) acceptProject(result)
  } catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
async function removeReference(reference) {
  const ticket = epoch; busy.value = true; error.value = ''
  const same = row => row.namespace === reference.namespace && row.id === reference.id && row.version === reference.version && row.device_ref === reference.device_ref
  try { const result = await props.client.updateProject(project.value.id, { expected_rev: project.value.rev, references: project.value.references.filter(row => !same(row)).map(cleanReference), selected_ref: same(project.value.selected_ref || {}) ? null : cleanReference(project.value.selected_ref) }); if (ticket === epoch) acceptProject(result) }
  catch (e) { if (ticket === epoch) error.value = creationError(e) }
  finally { if (ticket === epoch) busy.value = false }
}
</script>

<template>
  <div class="creation-page">
    <header class="creation-heading"><div><el-button v-if="projectId" link @click="go('projects', { projectId: 0 })">{{ $t("返回我的作品") }}</el-button><h1>{{ project?.title || (projectId ? $t("作品详情") : $t("我的作品")) }}</h1><p>{{ $t(projectId ? '素材、脚本与创作结果，都围绕这条作品继续。' : '从一个想法开始，也可以接着完成上次的创作。') }}</p></div><el-button v-if="!projectId" type="primary" :disabled="!ownerId" @click="newTitle = ''; newGoal = ''; dialog = true">{{ $t("新建作品") }}</el-button><el-button :loading="busy" @click="load">{{ $t("刷新") }}</el-button></header>
    <el-alert v-if="error" :title="$t(error)" type="error" :closable="false" show-icon />
    <el-alert v-if="!ownerId" :title="$t(&quot;正在确认当前账号，请稍候。&quot;)" type="info" :closable="false" />
    <template v-else-if="!projectId">
      <section v-if="drafts.length" class="creation-card"><h2>{{ $t("本机待保存草稿") }}</h2><p class="creation-muted">{{ $t("联网后继续保存，会先核实上一次结果。") }}</p><div v-for="draft in drafts" :key="draft.id" class="creation-record"><span>{{ draft.payload.title }}<small>{{ $t(draft.pending ? '保存结果待核实' : '尚未登记') }}</small></span><el-button :disabled="busy" @click="register(draft)">{{ $t("继续保存") }}</el-button></div></section>
      <div class="creation-toolbar"><el-radio-group v-model="archived" @change="page = 1"><el-radio-button :value="false">{{ $t("正在创作") }}</el-radio-button><el-radio-button :value="true">{{ $t("已归档") }}</el-radio-button></el-radio-group><span class="creation-muted">{{ $t(total) }}{{ $t(" 条真实作品") }}</span></div>
      <el-skeleton v-if="busy" :rows="5" animated />
      <el-empty v-else-if="!rows.length && !error" :description="$t(archived ? '还没有归档作品' : '创建第一条作品，把素材和创作过程放在一起')" />
      <div class="creation-project-grid"><article v-for="row in rows" :key="row.id" class="creation-project-card"><span class="creation-eyebrow">{{ $t(row.archived_at ? '已归档' : '创作项目') }}</span><button class="creation-project-title" type="button" @click="go('projects', { projectId: row.id })">{{ row.title }}</button><p>{{ row.goal || $t("还没有填写创作目标") }}</p><small>{{ $t(row.references.length) }}{{ $t(" 项关联 · ") }}{{ $t(String(row.updated_at || '').replace('T', ' ').slice(0, 16)) }}</small><div class="creation-toolbar"><el-button type="primary" plain @click="go('projects', { projectId: row.id })">{{ $t(row.archived_at ? '查看作品' : '继续创作') }}</el-button><el-button link @click="archive(row)">{{ $t(row.archived_at ? '恢复' : '归档') }}</el-button></div></article></div>
      <el-pagination v-if="total > 24" v-model:current-page="page" :page-size="24" :total="total" layout="prev, pager, next" />
    </template>
    <template v-else-if="project">
      <el-alert v-if="project.archived_at" :title="$t(&quot;作品已归档，历史记录仍可查看。恢复后可以继续编辑。&quot;)" type="info" :closable="false" />
      <section class="creation-card"><div class="creation-project-meta"><el-input v-model="title" @input="keepMetadata" :aria-label="$t(&quot;作品名称&quot;)" maxlength="200" :disabled="!!project.archived_at" /><el-input v-model="goal" @input="keepMetadata" :aria-label="$t(&quot;创作目标&quot;)" :placeholder="$t(&quot;希望对谁说什么？准备发布到哪些平台？&quot;)" type="textarea" :rows="2" maxlength="2000" :disabled="!!project.archived_at" /></div><div class="creation-toolbar"><el-button :loading="busy" :disabled="!!project.archived_at || !title.trim()" @click="saveMetadata">{{ $t("保存作品信息") }}</el-button><span v-if="metadataDirty" class="creation-muted">{{ $t("本机草稿已保留") }}</span><el-button v-if="metadataConflict || metadataDirty" link @click="rebaseMetadata">{{ $t("核对最新信息并合并") }}</el-button><el-button link @click="archive(project)">{{ $t(project.archived_at ? '恢复作品' : '归档作品') }}</el-button></div></section>
      <el-tabs v-model="activeTab" class="creation-tabs"><el-tab-pane :label="$t(&quot;素材与来源&quot;)" name="assets"><AssetPicker :key="`${accountKey}-${project.id}`" :client="client" :owner-id="accountKey" :project="project" :import-local="importLocal" @changed="acceptProject" /><section class="creation-card"><h2>{{ $t("已关联的内容") }}</h2><el-empty v-if="!project.references.length" :description="$t(&quot;选择素材后，会在这里保留来源和版本&quot;)" :image-size="60" /><div v-for="(reference, index) in project.references" :key="`${reference.namespace}:${reference.id}:${reference.version}:${reference.device_ref || ''}`" class="creation-record"><span>{{ $t(index + 1) }}. {{ $t(REFERENCE_LABELS[reference.namespace] || reference.kind || '来源记录') }} #{{ $t(reference.id) }}<small>{{ $t(AVAILABILITY_LABELS[reference.availability] || '需在原工具核对') }}{{ $t(" · 版本 ") }}{{ $t(reference.version) }}</small></span><div class="creation-toolbar"><el-button link :disabled="busy || !!project.archived_at" @click="reviseReference(reference, index)">{{ $t(project.selected_ref?.namespace === reference.namespace && project.selected_ref?.id === reference.id && project.selected_ref?.version === reference.version ? '当前选定' : '选定') }}</el-button><el-button link :disabled="busy || !!project.archived_at || index === 0" @click="reviseReference(reference, index, -1)">{{ $t("上移") }}</el-button><el-button link :disabled="busy || !!project.archived_at || index === project.references.length - 1" @click="reviseReference(reference, index, 1)">{{ $t("下移") }}</el-button><el-button link :disabled="busy || !!project.archived_at" @click="removeReference(reference)">{{ $t("移除关联") }}</el-button></div></div><el-button :disabled="!!project.archived_at" @click="go('insights')">{{ $t("继续视频理解") }}</el-button></section></el-tab-pane><el-tab-pane :label="$t(&quot;创作脚本&quot;)" name="script"><ScriptPanel :key="`${accountKey}-${project.id}`" :client="client" :owner-id="accountKey" :project="project" @continue="extra => go('human', extra)" /></el-tab-pane><el-tab-pane v-if="client.templates" :label="$t(&quot;模板与品牌&quot;)" name="templates"><TemplatesPanel v-if="activeTab === 'templates'" :key="`${accountKey}-${project.id}`" :client="client.templates" :owner-id="accountKey" :project="project" @project-revision="projectRevision" /></el-tab-pane><el-tab-pane v-if="client.variants" :label="$t(&quot;平台版本&quot;)" name="variants"><PlatformVariants v-if="activeTab === 'variants'" :key="`${accountKey}-${project.id}`" :client="client.variants" :owner-id="accountKey" :project="project" /></el-tab-pane><el-tab-pane v-if="client.outputs" :label="$t(&quot;成片与交付&quot;)" name="outputs"><OutputPanel v-if="activeTab === 'outputs'" :key="`${accountKey}-${project.id}`" :client="client.outputs" :owner-id="accountKey" :project="project" @publish="bundle => emit('publish', bundle)" @continue-tool="extra => extra.attempt ? go('human', { attemptId: extra.attempt.attemptId }) : activeTab = 'script'" /></el-tab-pane><el-tab-pane v-if="client.observation" :label="$t(&quot;观察与复盘&quot;)" name="observation"><ObservationPanel :client="client.observation" :owner-id="accountKey" :project="project" @created-project="value => go('projects', {projectId: value.id})" /></el-tab-pane><el-tab-pane v-if="$slots.execution" :label="$t(&quot;发布与互动&quot;)" name="execution"><slot name="execution" :project="project" :changed="acceptProject" /></el-tab-pane><el-tab-pane :label="$t(&quot;任务与费用&quot;)" name="activity"><ActivityPanel :client="client" :owner-id="accountKey" :project="project" @open-record="openActivity" /></el-tab-pane></el-tabs>
    </template>
    <el-dialog v-model="dialog" :title="$t(&quot;开始一条新作品&quot;)" width="min(520px, 94vw)" :close-on-click-modal="false"><el-form label-position="top" @submit.prevent="create"><el-form-item :label="$t(&quot;作品名称&quot;)"><el-input v-model="newTitle" maxlength="200" autofocus :placeholder="$t(&quot;例如：一分钟介绍我的新产品&quot;)" /></el-form-item><el-form-item :label="$t(&quot;创作目标&quot;)"><el-input v-model="newGoal" type="textarea" :rows="3" maxlength="2000" :placeholder="$t(&quot;受众、观点和目标平台（可选）&quot;)" /></el-form-item></el-form><template #footer><el-button @click="dialog = false">{{ $t("取消") }}</el-button><el-button type="primary" :disabled="!newTitle.trim()" :loading="busy" @click="create">{{ $t("创建作品") }}</el-button></template></el-dialog>
  </div>
</template>
