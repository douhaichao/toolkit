<template>
  <section class="observation-panel" aria-labelledby="observation-title">
    <header class="panel-heading">
      <div><h2 id="observation-title">{{ $t("观察与复盘") }}</h2><p>{{ $t("留下真实观察，选择依据，再开始下一条作品。数据来自你的记录，未自动连接平台。") }}</p></div>
      <button type="button" :disabled="busy || loading" data-test="refresh-observations" @click="refresh">{{ $t("刷新记录") }}</button>
    </header>
    <p v-if="loading" role="status">{{ $t("正在读取当前账号的观察与复盘…") }}</p>
    <p v-if="error" class="notice error" role="alert">{{ $t(error) }}</p>
    <p v-if="persistenceWarning" class="notice" role="alert">{{ $t(persistenceWarning) }}</p>
    <p v-if="status" class="notice" role="status">{{ $t(status) }}</p>
    <p v-if="project.archived_at" class="notice">{{ $t("作品已归档，历史仍可阅读。恢复作品后可继续保存。") }}</p>
    <div v-if="pending.length" class="notice">
      <strong>{{ $t("有待确认的保存请求") }}</strong><p>{{ $t("已保留原请求与操作标识。先查询结果，未保存时可用原请求重试。") }}</p>
      <div v-for="item in pending" :key="item.body.operationId" class="actions">
        <span>{{ $t(kindLabel(item.kind)) }}</span>
        <button type="button" :disabled="busy" @click="recover(item)">{{ $t("查询原结果") }}</button>
        <button type="button" :disabled="busy || readOnly" @click="retry(item)">{{ $t("重试原请求") }}</button>
      </div>
    </div>

    <details open class="section-card">
      <summary>{{ $t("记录一项观察") }}</summary>
      <form data-test="observation-form" @submit.prevent="saveObservation">
        <fieldset :disabled="busy || readOnly">
          <div class="field-grid">
            <label>{{ $t("平台") }}<select v-model="draft.platform"><option v-for="p in OBSERVATION_PLATFORMS" :key="p.id" :value="p.id">{{ $t(p.label) }}</option></select></label>
            <label>{{ $t("指标") }}<select v-model="draft.metricKey"><option v-for="metric in metrics" :key="metric.metricKey" :value="metric.metricKey">{{ $t(metric.label) }}</option></select></label>
            <label class="span-two">{{ $t("规范作品链接") }}<input v-model="draft.canonicalUrl" data-test="observation-url" type="url" required :placeholder="$t(&quot;平台官方作品链接，不接受短链&quot;)" /></label>
            <label v-if="draft.metricKey === 'followers'">{{ $t("稳定平台账号 UID") }}<input v-model="draft.accountUid" required :placeholder="$t(&quot;填写 UID，不使用昵称&quot;)" /></label>
            <label>{{ $t("统计口径") }}<select v-model="draft.statisticKind"><option value="cumulative">{{ $t("累计快照") }}</option><option value="interval">{{ $t("指定区间") }}</option></select></label>
            <label>{{ $t("实际观察时间（含时区）") }}<input v-model="draft.observedAt" required placeholder="2026-09-16T12:00:00+08:00" /></label>
            <template v-if="draft.statisticKind === 'interval'">
              <label>{{ $t("区间开始（含时区）") }}<input v-model="draft.windowStart" required :placeholder="$t(&quot;ISO 时间，含时区&quot;)" /></label>
              <label>{{ $t("区间结束（含时区）") }}<input v-model="draft.windowEnd" required :placeholder="$t(&quot;ISO 时间，含时区&quot;)" /></label>
            </template>
            <label>{{ $t("获取状态") }}<select v-model="draft.valueState"><option value="reported">{{ $t("已报告数值") }}</option><option value="not_collected">{{ $t("未获取") }}</option><option value="unavailable">{{ $t("不可获取") }}</option></select></label>
            <label v-if="draft.valueState === 'reported'">{{ $t("数值（允许真实 0）") }}<input v-model="draft.value" data-test="observation-value" type="number" min="0" max="9007199254740991" step="1" required /></label>
            <label>{{ $t("来源说明") }}<input v-model="draft.sourceLabel" required maxlength="300" :placeholder="$t(&quot;例如：本人于后台查看并记录&quot;)" /></label>
            <label>{{ $t("确切输出版本（未知保持未关联）") }}<select v-model="draft.outputRevisionId" data-test="observation-output"><option value="">{{ $t("未关联输出") }}</option><option v-for="output in sources.outputs" :key="output.outputRevisionId" :value="String(output.outputRevisionId)">#{{ $t(output.outputRevisionId) }} · {{ $t(output.mediaKind || '未知类型') }} · {{ $t(output.createdAt) }}</option></select></label>
            <label v-if="receiptOptions.length">{{ $t("本机发布记录（描述引用）") }}<select v-model="draft.receiptRef"><option :value="null">{{ $t("未关联发布记录") }}</option><option v-for="receipt in receiptOptions" :key="receipt.id" :value="receipt">{{ $t(receipt.id) }} · {{ $t(receipt.device_ref) }} / {{ $t(receipt.version) }}</option></select></label>
            <label class="span-two">{{ $t("备注") }}<textarea v-model="draft.note" data-test="observation-note" maxlength="4000" rows="2" /></label>
          </div>
          <p class="help">{{ $t("人工链接关系尚未核实。账号粉丝属于账号快照，不表示这条作品带来的新增粉丝；未获取不等于 0。") }}</p>
          <button class="primary" data-test="save-observation" :disabled="busy || readOnly || !metrics.length" type="submit">{{ $t(busy === 'observation' ? '正在保存…' : '保存观察') }}</button>
        </fieldset>
      </form>
    </details>

    <details class="section-card">
      <summary>{{ $t("从 CSV 导入") }}</summary>
      <p>{{ $t("UTF-8 模板 v1，一行一个指标快照。最多 1 MiB、1000 行；先预览再明确选择，错误和冲突行不会自动导入。") }}</p>
      <div class="actions"><button type="button" :disabled="busy" @click="downloadTemplate">{{ $t("下载空白模板") }}</button><label class="file-label">{{ $t("选择 CSV") }}<input :key="scopeKey" type="file" accept=".csv,text/csv" :disabled="busy || readOnly" @change="selectFile" /></label></div>
      <div v-if="importPreview" class="preview-area">
        <p>{{ $t("预览 ") }}{{ $t(importPreview.rows.length) }}{{ $t(" 行，已选 ") }}{{ $t(selectedRows.length) }}{{ $t(" 行。取消不会写入观察。") }}</p>
        <ul class="preview-list"><li v-for="row in importPreview.rows" :key="row.row"><label class="check-label"><input v-model="selectedRows" type="checkbox" :value="row.row" :disabled="!['valid','duplicate'].includes(row.status) || !!busy" /><span>{{ $t("第 ") }}{{ $t(row.row) }}{{ $t(" 行 · ") }}{{ $t(rowStatus(row.status)) }} · {{ $t(row.snapshot ? metricLabel(row.snapshot.metricKey) : '') }} {{ $t(row.error || '') }}</span></label></li></ul>
        <div class="actions"><button type="button" :disabled="busy || !selectedRows.length || readOnly" @click="confirmImport">{{ $t("确认导入所选 ") }}{{ $t(selectedRows.length) }}{{ $t(" 行") }}</button><button type="button" :disabled="busy" @click="importPreview = null; selectedRows = []">{{ $t("取消预览") }}</button></div>
      </div>
      <h3>{{ $t("已保存的导入批次") }}</h3>
      <p v-if="!imports.length" class="empty">{{ $t("还没有导入批次。重开页面后可在此查询已经保存的结果。") }}</p>
      <ul v-else class="plain-list"><li v-for="batch in imports" :key="batch.importId">{{ $t("批次 ") }}{{ $t(batch.importId) }} · {{ $t(batch.results.length) }}{{ $t(" 行已处理 · ") }}{{ $t(batch.excludedRows.length) }}{{ $t(" 行已明确排除") }}<details><summary>{{ $t("逐行结果") }}</summary><p v-for="row in batch.results" :key="row.row">{{ $t("第 ") }}{{ $t(row.row) }}{{ $t(" 行：") }}{{ $t(rowStatus(row.status)) }}{{ $t("，观察 #") }}{{ $t(row.observationId) }}{{ $t(" / 修订 ") }}{{ $t(row.revision) }}</p></details></li></ul>
    </details>

    <section class="section-card" aria-labelledby="saved-observation-title">
      <div class="section-heading"><h3 id="saved-observation-title">{{ $t("已保存的观察") }}</h3><div class="actions"><label class="check-label"><input v-model="showArchived" type="checkbox" @change="refresh" />{{ $t("查看已归档") }}</label><button type="button" :disabled="busy || !observations.length" @click="downloadExport">{{ $t("导出 CSV") }}</button></div></div>
      <p v-if="!observations.length" class="empty">{{ $t("还没有观察记录。填入规范作品链接和实际观察，或先预览 CSV。") }}</p>
      <p v-else class="help">{{ $t("只在相同平台、对象、定义、单位与区间长度内排列比较。累计快照不相加，缺失不补零，不推断因果。") }}</p>
      <div v-for="group in groups" :key="group.key" class="comparison-group">
        <h4>{{ $t(platformLabel(group.rows[0].platform)) }} · {{ $t(metricLabel(group.rows[0].metricKey)) }} · {{ $t(group.rows[0].subjectScope === 'account' ? '账号 UID' : '作品 ID') }} {{ $t(group.rows[0].subjectRef) }}</h4>
        <p class="help">{{ $t("定义 ") }}{{ $t(group.rows[0].definitionVersion) }}{{ $t(" · 单位 count · ") }}{{ $t(group.rows[0].statisticKind === 'cumulative' ? '累计快照' : '区间快照') }}</p>
        <article v-for="row in group.rows" :key="row.id" class="observation-row">
          <div class="row-title"><strong>{{ $t(displayValue(row)) }}</strong><span>{{ $t("实际观察 ") }}{{ $t(row.observedAt) }}</span><span>{{ $t("修订 ") }}{{ $t(row.revision) }}</span></div>
          <p v-if="row.windowStart" class="help">{{ $t("区间：") }}{{ $t(row.windowStart) }}{{ $t(" 至 ") }}{{ $t(row.windowEnd) }}</p>
          <p>{{ $t(row.source === 'csv' ? 'CSV 导入' : '人工录入') }} · {{ row.sourceLabel }} · {{ $t(row.authorStatus === 'unverified' ? '作者关系未核实' : row.authorStatus) }} · {{ $t(row.outputRevisionId ? `输出版本 #${row.outputRevisionId}` : '未关联输出') }}</p>
          <p v-if="row.receiptRef" class="help">{{ $t("本机发布记录 ") }}{{ $t(row.receiptRef.id) }} / {{ $t(row.receiptRef.version) }}{{ $t(" · 设备 ") }}{{ $t(row.receiptRef.device_ref) }}{{ $t(" · 本机声明，需在原设备核对作品与作者关系") }}</p>
          <p v-if="row.note">{{ row.note }}</p>
          <a :href="row.canonicalUrl" target="_blank" rel="noopener noreferrer">{{ $t("打开记录的作品链接") }}</a>
          <div class="actions"><button type="button" :disabled="busy" @click="showHistory(row)">{{ $t("查看修订历史") }}</button><button type="button" :disabled="busy || readOnly" @click="startCorrection(row)">{{ $t("纠正或补充关联") }}</button><button type="button" :disabled="busy || readOnly" @click="archiveObservation(row)">{{ $t(row.archived ? '恢复观察' : '归档观察') }}</button></div>
          <div v-if="historyId === row.id" class="history"><p v-for="version in history" :key="version.revision">{{ $t("修订 ") }}{{ $t(version.revision) }}：{{ $t(displayValue(version)) }} · {{ version.correctionReason || $t("首次记录") }} · {{ $t(version.outputRevisionId ? `输出 #${version.outputRevisionId}` : '未关联输出') }} · {{ version.note }}</p></div>
          <form v-if="correction?.id === row.id" class="correction" @submit.prevent="saveCorrection">
            <fieldset :disabled="busy || readOnly"><legend>{{ $t("纠正修订 ") }}{{ $t(correction.expectedRev) }}{{ $t("（旧证据继续保留）") }}</legend><div class="field-grid">
              <label>{{ $t("获取状态") }}<select v-model="correction.valueState"><option value="reported">{{ $t("已报告数值") }}</option><option value="not_collected">{{ $t("未获取") }}</option><option value="unavailable">{{ $t("不可获取") }}</option></select></label>
              <label v-if="correction.valueState === 'reported'">{{ $t("数值") }}<input v-model="correction.value" type="number" min="0" step="1" required /></label>
              <label>{{ $t("确切输出版本") }}<select v-model="correction.outputRevisionId"><option value="">{{ $t("未关联输出") }}</option><option v-for="output in sources.outputs" :key="output.outputRevisionId" :value="String(output.outputRevisionId)">#{{ $t(output.outputRevisionId) }} · {{ $t(output.mediaKind || '未知类型') }} · {{ $t(output.createdAt) }}</option></select></label>
              <label v-if="receiptOptions.length || correction.receiptRef">{{ $t("本机发布记录（描述引用）") }}<select v-model="correction.receiptRef"><option :value="null">{{ $t("未关联发布记录") }}</option><option v-for="receipt in receiptOptions" :key="receipt.id" :value="receipt">{{ $t(receipt.id) }} · {{ $t(receipt.device_ref) }} / {{ $t(receipt.version) }}</option></select></label>
              <label>{{ $t("修订原因") }}<input v-model="correction.correctionReason" required maxlength="1000" /></label>
              <label class="span-two">{{ $t("备注") }}<textarea v-model="correction.note" maxlength="4000" /></label>
            </div><div class="actions"><button type="submit">{{ $t("保存新修订") }}</button><button type="button" @click="correction = null">{{ $t("取消编辑") }}</button></div></fieldset>
          </form>
        </article>
      </div>
    </section>

    <section class="section-card" aria-labelledby="review-title">
      <h3 id="review-title">{{ $t("把观察写成复盘") }}</h3>
      <p class="help">{{ $t(review ? `已保存修订 ${review.revision}` : '尚未保存复盘') }}{{ $t("。选择具体观察修订；后来纠正数值不会改写旧证据。") }}</p>
      <div v-if="review && reviewExpectedRev !== review.revision" class="notice"><p>{{ $t("已保存复盘更新到了修订 ") }}{{ $t(review.revision) }}{{ $t("，你的草稿仍基于修订 ") }}{{ $t(reviewExpectedRev) }}{{ $t("。请先保留需要的文字，再载入新版本并合并。") }}</p><button type="button" :disabled="busy" @click="applyReview(review)">{{ $t("放弃当前草稿并载入已保存复盘") }}</button></div>
      <form data-test="review-form" @submit.prevent="saveReview">
        <fieldset :disabled="busy || readOnly"><div class="field-grid">
          <label class="span-two">{{ $t("复盘正文") }}<textarea data-test="review-body" v-model="reviewDraft.body" rows="3" maxlength="12000" /></label>
          <label>{{ $t("保留什么") }}<textarea v-model="reviewDraft.keep" rows="2" maxlength="4000" /></label><label>{{ $t("改变什么") }}<textarea v-model="reviewDraft.change" rows="2" maxlength="4000" /></label>
        </div>
        <fieldset class="evidence-options"><legend>{{ $t("明确选择观察依据") }}</legend><p v-if="!evidenceOptions.length" class="help">{{ $t("记录观察后可选择依据，也可以先保存文字复盘。") }}</p><label v-for="row in evidenceOptions" :key="evidenceKey(row)" class="check-label"><input v-model="selectedEvidence" type="checkbox" :value="evidenceKey(row)" /><span>#{{ $t(row.id) }}{{ $t(" / 修订 ") }}{{ $t(row.revision) }} · {{ $t(metricLabel(row.metricKey)) }} {{ $t(displayValue(row)) }} · {{ $t(row.observedAt) }} {{ $t(row.hasNewRevision ? '（已有新修订，当前仍引用旧证据）' : '') }}</span></label></fieldset>
        <details><summary>{{ $t("添加用户提供的反馈") }}</summary><div class="field-grid"><label>{{ $t("反馈原文") }}<textarea v-model="reviewDraft.feedbackText" maxlength="4000" /></label><label>{{ $t("反馈来源说明") }}<input v-model="reviewDraft.feedbackSource" maxlength="300" :placeholder="$t(&quot;手工粘贴，不是自动评论收件箱&quot;)" /></label></div></details>
        <button type="submit">{{ $t(busy === 'review' ? '正在保存…' : '保存复盘') }}</button></fieldset>
      </form>
      <details><summary @click="loadReviewHistory">{{ $t("查看已保存复盘历史") }}</summary><article v-for="version in reviewHistory" :key="version.revision"><h4>{{ $t("修订 ") }}{{ $t(version.revision) }}</h4><p>{{ version.body }}</p><p>{{ $t("保留：") }}{{ version.keep }}{{ $t("；调整：") }}{{ version.change }}</p><p>{{ $t("依据：") }}{{ $t(version.evidence.map(e=>`观察 #${e.observationId} / 修订 ${e.revision}`).join('、') || '无观察引用') }}</p></article></details><details v-if="review?.feedback?.length"><summary>{{ $t("已保存的用户反馈") }}</summary><p v-for="(feedback,index) in review.feedback" :key="index">{{ feedback.text }} · {{ feedback.sourceLabel }}{{ $t("（用户提供）") }}</p></details>
    </section>

    <section v-if="origin" class="section-card"><h3>{{ $t("这条作品的创作起点") }}</h3><p>{{ $t("来自作品 #") }}{{ $t(origin.derivedFromProjectId) }}{{ $t(" / 复盘修订 ") }}{{ $t(origin.reviewRevision) }}。</p><p>{{ $t("保留：") }}{{ origin.selectedSources?.review?.keep || $t("未填写") }}</p><p>{{ $t("调整：") }}{{ origin.selectedSources?.review?.change || $t("未填写") }}</p><p v-if="origin.selectedSources?.script">{{ $t("脚本原版本 #") }}{{ $t(origin.selectedSources.script.source.versionId) }}{{ $t(" → 本作品独立脚本 #") }}{{ $t(origin.selectedSources.script.target.docId) }}{{ $t(" / 版本 #") }}{{ $t(origin.selectedSources.script.target.versionId) }}{{ $t("。原文在创建时复制，后续修改互不影响。") }}</p><p v-if="origin.selectedSources?.outputs?.length">{{ $t("明确带入原产物版本：") }}{{ $t(origin.selectedSources.outputs.map(row=>'#'+row.outputRevisionId).join('、')) }}{{ $t("；可用性仍按原设备和来源核对。") }}</p></section>
    <section class="section-card" aria-labelledby="next-title">
      <h3 id="next-title">{{ $t("基于复盘开始下一条") }}</h3><p>{{ $t("预览名称、目的、证据与选定引用，再创建独立作品。只带入明确选择的资源。") }}</p>
      <p v-if="!review" class="help">{{ $t("请先保存复盘。") }}</p>
      <p v-if="reviewDirty" class="notice">{{ $t("当前复盘有未保存或版本冲突的修改，请先保存或明确载入已保存修订，再预览下一条。") }}</p><form v-else-if="review" data-test="derive-form" @submit.prevent="previewNext"><fieldset :disabled="busy || readOnly"><div class="field-grid"><label>{{ $t("新作品名称") }}<input v-model="nextDraft.title" required maxlength="200" /></label><label>{{ $t("新目的") }}<textarea v-model="nextDraft.goal" maxlength="2000" /></label></div>
        <fieldset class="evidence-options"><legend>{{ $t("选定源作品资源") }}</legend><p v-if="!project.references?.length" class="help">{{ $t("源作品没有资源引用，可仅带入复盘依据与目的。") }}</p><label v-for="(reference,index) in project.references || []" :key="referenceKey(reference)" class="check-label"><input v-model="selectedReferences" type="checkbox" :value="referenceKey(reference)" /><span>{{ $t(reference.namespace) }} #{{ $t(reference.id) }} / {{ $t(reference.version) }} · {{ $t(availabilityLabel(reference.availability)) }}</span></label></fieldset>
        <div class="field-grid"><label>{{ $t("明确选择要继承的脚本文档") }}<select data-test="derive-script-doc" v-model="scriptDocId" @change="loadScriptVersions"><option value="">{{ $t("不继承脚本") }}</option><option v-for="doc in sources.scripts" :key="doc.docId" :value="String(doc.docId)">{{ doc.title }} {{ $t(doc.archivedAt ? '（已归档，历史可读）' : '') }}</option></select></label><label v-if="scriptDocId">{{ $t("确切已保存版本") }}<select data-test="derive-script-version" v-model="scriptVersionId"><option value="">{{ $t("尚未选择，不继承脚本") }}</option><option v-for="version in scriptVersions" :key="version.versionId" :value="String(version.versionId)">{{ $t("版本 #") }}{{ $t(version.versionId) }} · {{ $t(version.createdAt) }}</option></select></label></div><details v-if="selectedScript" open><summary>{{ $t("查看选定脚本原文（复制为新作品独立稿）") }}</summary><pre class="source-text">{{ selectedScript.body }}</pre><p class="help">{{ $t("只复制这个版本的正文；不默认使用当前最新版，不修改原稿。") }}</p></details>
        <fieldset class="evidence-options"><legend>{{ $t("明确选择源作品的真实产物版本") }}</legend><p v-if="!sources.outputs.length" class="help">{{ $t("当前没有已登记产物；未知不默认绑定任何输出。") }}</p><article v-for="output in sources.outputs" :key="output.outputRevisionId"><label class="check-label"><input v-model="selectedOutputs" type="checkbox" :value="output.outputRevisionId" /><span>{{ $t("输出 #") }}{{ $t(output.outputRevisionId) }} · {{ $t(output.mediaKind || '未知类型') }} · {{ $t(output.createdAt) }}</span></label><details><summary>{{ $t("查看此版本记录的真实产物") }}</summary><p v-for="(asset,index) in output.assets || []" :key="index">{{ $t(asset.reference.namespace) }} #{{ $t(asset.reference.id) }} / {{ $t(asset.reference.version) }} · {{ $t(asset.reference.storage_scope === 'local' ? '本机声明，需原设备核对：'+asset.reference.device_ref : '云端来源记录') }} · {{ $t(asset.fingerprint) }}</p></details></article></fieldset>
        <button type="submit">{{ $t("预览下一条作品") }}</button></fieldset></form>
      <div v-if="derivationPreview" class="preview-area"><h4>{{ derivationPreview.title }}</h4><p>{{ derivationPreview.goal || $t("未填写新目的") }}</p><p>{{ $t("依据：复盘修订 ") }}{{ $t(derivationPreview.reviewRevision) }}，{{ $t(derivationPreview.evidence.length) }}{{ $t(" 条观察证据；") }}{{ $t(derivationPreview.references.length) }}{{ $t(" 项资源。") }}</p><p v-if="derivationPreview.review">{{ $t("保留：") }}{{ derivationPreview.review.keep || $t("未填写") }}{{ $t("；调整：") }}{{ derivationPreview.review.change || $t("未填写") }}</p><p v-if="derivationPreview.scriptVersion">{{ $t("将复制脚本 #") }}{{ $t(derivationPreview.scriptVersion.docId) }}{{ $t(" / 版本 #") }}{{ $t(derivationPreview.scriptVersion.versionId) }}{{ $t(" 为新作品独立脚本。") }}</p><p v-if="derivationPreview.outputs?.length">{{ $t("产物版本：") }}{{ $t(derivationPreview.outputs.map(row=>'#'+row.outputRevisionId).join('、')) }}</p><p v-for="warning in derivationPreview.warnings" :key="warning" class="notice">{{ $t(warning) }}</p><label v-if="derivationPreview.warnings.length" class="check-label"><input v-model="acknowledgeUnavailable" type="checkbox" />{{ $t("我确认将以上资源保留为待核对参考") }}</label><div class="actions"><button type="button" class="primary" :disabled="busy || readOnly || (derivationPreview.warnings.length > 0 && !acknowledgeUnavailable)" @click="createNext">{{ $t("确认创建下一条") }}</button><button type="button" :disabled="busy" @click="derivationPreview = null">{{ $t("取消预览") }}</button></div></div>
    </section>
  </section>
</template>

<script setup>
import { computed, ref, watch, onBeforeUnmount, nextTick } from 'vue'
import { cleanReference, creationError } from './client.mjs'
import { OBSERVATION_PLATFORMS, comparisonGroups, contentIdFromUrl, createIntentStore, createObservationDraftStore, displayValue } from './observation-client.mjs'
const props = defineProps({ client: { type: Object, required: true }, ownerId: { type: [String, Number], required: true }, project: { type: Object, required: true } })
const emit = defineEmits(['created-project'])
const sources=ref({scripts:[],outputs:[]}),origin=ref(null),scriptVersions=ref([]),scriptDocId=ref(''),scriptVersionId=ref(''),selectedOutputs=ref([]),reviewHistory=ref([])
const selectedScript=computed(()=>scriptVersions.value.find(row=>String(row.versionId)===scriptVersionId.value))
const reviewDirty=computed(()=>!!review.value && (reviewExpectedRev.value!==review.value.revision || reviewDraft.value.body!==review.value.body || reviewDraft.value.keep!==review.value.keep || reviewDraft.value.change!==review.value.change || !!reviewDraft.value.feedbackText || JSON.stringify([...selectedEvidence.value].sort())!==JSON.stringify((review.value.evidence||[]).map(e=>`${e.observationId}:${e.revision}`).sort())))
const reviewExpectedRev = ref(0), reviewSavedFeedback = ref([])
const metrics = ref([]), observations = ref([]), imports = ref([]), review = ref(null)
const loading = ref(false), busy = ref(''), error = ref(''), status = ref(''), pending = ref([]), showArchived = ref(false)
const importPreview = ref(null), selectedRows = ref([]), correction = ref(null), historyId = ref(null), history = ref([])
const draft = ref(emptyDraft()), reviewDraft = ref(emptyReview()), selectedEvidence = ref([]), selectedReferences = ref([])
const nextDraft = ref({ title: '', goal: '' }), derivationPreview = ref(null), derivationBody = ref(null), acknowledgeUnavailable = ref(false)
let epoch = 0, intentStore, draftStore, restoringDraft=false
const persistenceWarning=ref('')
const scopeKey = computed(() => `${props.ownerId}:${props.project.id}`)
const readOnly = computed(() => !!props.project.archived_at || !props.ownerId || loading.value)
const receiptOptions = computed(() => (props.project.references || []).filter(ref => ref.namespace === 'local_receipt' && ref.storage_scope === 'local'))
const groups = computed(() => comparisonGroups(observations.value))
const evidenceOptions = computed(() => {
  const rows = new Map(observations.value.map(row => [evidenceKey(row), row]))
  for (const evidence of review.value?.evidence || []) rows.set(`${evidence.observationId}:${evidence.revision}`, { ...evidence.snapshot, hasNewRevision: evidence.hasNewRevision })
  return [...rows.values()]
})
function emptyDraft() { return { platform: 'douyin', metricKey: 'views', canonicalUrl: '', accountUid: '', statisticKind: 'cumulative', observedAt: new Date().toISOString(), windowStart: '', windowEnd: '', valueState: 'reported', value: '', sourceLabel: '本人手工记录', outputRevisionId: '', receiptRef: null, note: '' } }
function emptyReview() { return { body: '', keep: '', change: '', feedbackText: '', feedbackSource: '' } }
function evidenceKey(row) { return `${row.id}:${row.revision}` }
function platformLabel(id) { return OBSERVATION_PLATFORMS.find(row => row.id === id)?.label || id }
function metricLabel(id) { return metrics.value.find(row => row.metricKey === id)?.label || id }
function rowStatus(value) { return ({ valid: '有效', duplicate: '重复（未累加）', conflict: '冲突', error: '错误', created: '已保存' })[value] || value }
function kindLabel(kind) { return ({ observation: '保存观察', review: '保存复盘', import: '导入 CSV', derive: '创建下一条' })[kind] || '观察修订' }
function availabilityLabel(value) { return ({ available: '原记录可访问', device_required: '需原设备核对', missing: '原记录不可访问', changed: '版本已变化', expired: '已过期' })[value] || '提交前重新核对' }
function syncPending() { pending.value = intentStore?.pending() || []; if(intentStore?.warning())persistenceWarning.value=intentStore.warning() }
function applyReview(row) { reviewExpectedRev.value = row?.revision || 0; reviewSavedFeedback.value = row?.feedback || []; review.value = row; reviewDraft.value = { ...emptyReview(), body: row?.body || '', keep: row?.keep || '', change: row?.change || '' }; selectedEvidence.value = (row?.evidence || []).map(e => `${e.observationId}:${e.revision}`) }
async function fetchRecords(token, applyDraft = false) {
  const client = props.client, projectId = props.project.id, archived = showArchived.value
  const [metricResult, rows, batches, savedReview,sourceResult,originResult] = await Promise.all([client.metrics(), client.listObservations(projectId, { archived }), client.listImports(projectId), client.getReview(projectId),client.derivationSources?.(projectId)||Promise.resolve({scripts:[],outputs:[]}),client.origin?.(projectId)||Promise.resolve(null)])
  if (token !== epoch) return
  sources.value=sourceResult;origin.value=originResult
  metrics.value = metricResult.rows; observations.value = rows.rows; imports.value = batches.rows
  if (applyDraft) applyReview(savedReview)
  else review.value = savedReview
}
async function refresh() { const token = epoch; loading.value = true; error.value = ''; try { await fetchRecords(token) } catch (err) { if (token === epoch) error.value = creationError(err) } finally { if (token === epoch) loading.value = false } }
watch(scopeKey, async () => {
  const token = ++epoch
  restoringDraft=true;persistenceWarning.value=''
  sources.value={scripts:[],outputs:[]};origin.value=null;scriptVersions.value=[];scriptDocId.value='';scriptVersionId.value='';selectedOutputs.value=[];reviewHistory.value=[]
  reviewExpectedRev.value = 0; reviewSavedFeedback.value = []; observations.value = []; imports.value = []; metrics.value = []; review.value = null; draft.value = emptyDraft(); reviewDraft.value = emptyReview(); selectedEvidence.value = []; selectedReferences.value = []; importPreview.value = null; selectedRows.value = []; correction.value = null; history.value = []; historyId.value = null; derivationPreview.value = null; derivationBody.value = null; acknowledgeUnavailable.value = false; nextDraft.value = { title: '', goal: '' }; error.value = ''; status.value = ''; busy.value = ''; showArchived.value = false
  let storage
  try { storage = globalThis.localStorage } catch { storage = null }
  intentStore = createIntentStore(storage, props.ownerId, props.project.id); syncPending()
  draftStore=createObservationDraftStore(storage,props.ownerId,props.project.id);const localDraft=draftStore.read();persistenceWarning.value=draftStore.warning()
  if (!props.ownerId) return
  loading.value = true
  try { await fetchRecords(token, true);if(token===epoch && localDraft){draft.value={...emptyDraft(),...localDraft.draft};reviewDraft.value={...emptyReview(),...localDraft.reviewDraft};reviewExpectedRev.value=localDraft.reviewExpectedRev??reviewExpectedRev.value;reviewSavedFeedback.value=localDraft.reviewSavedFeedback||[];selectedEvidence.value=localDraft.selectedEvidence||[];nextDraft.value=localDraft.nextDraft||{title:'',goal:''};selectedReferences.value=localDraft.selectedReferences||[];selectedOutputs.value=localDraft.selectedOutputs||[];scriptDocId.value=localDraft.scriptDocId||'';if(scriptDocId.value)await loadScriptVersions(localDraft.scriptVersionId||'');status.value='已恢复当前账户草稿；版本冲突时仍需重新核对。'} } catch (err) { if (token === epoch) error.value = creationError(err) } finally { if (token === epoch){if(error.value&&localDraft){draft.value={...emptyDraft(),...localDraft.draft};reviewDraft.value={...emptyReview(),...localDraft.reviewDraft};reviewExpectedRev.value=localDraft.reviewExpectedRev??0;reviewSavedFeedback.value=localDraft.reviewSavedFeedback||[];selectedEvidence.value=localDraft.selectedEvidence||[];nextDraft.value=localDraft.nextDraft||{title:'',goal:''};selectedReferences.value=localDraft.selectedReferences||[];selectedOutputs.value=localDraft.selectedOutputs||[];scriptDocId.value=localDraft.scriptDocId||'';scriptVersionId.value=localDraft.scriptVersionId||'';status.value='网络读取未完成，当前账户的本地文字草稿仍已恢复。'}loading.value=false;await nextTick();restoringDraft=false} }
}, { immediate: true })
async function execute(kind, payload, send, onSuccess) {
  if (busy.value || readOnly.value) return
  const token = epoch, store = intentStore
  busy.value = kind; error.value = ''; status.value = ''
  try {
    const body = store.begin(kind, payload); syncPending()
    const result = await send(body)
    store.complete(kind)
    if (token !== epoch) return
    syncPending(); onSuccess?.(result); status.value = '已保存，可关闭后重新读取。'
    await fetchRecords(token)
  } catch (err) {
    if (token === epoch) { error.value = creationError(err); const code = err?.response?.status || err?.status; if ([400,401,403,404,409,422].includes(code)) store.complete(kind); syncPending() }
  } finally { if (token === epoch) busy.value = '' }
}
function saveObservation() {
  const item = draft.value, account = item.metricKey === 'followers'
  const body = { platform: item.platform, canonicalUrl: item.canonicalUrl, metricKey: item.metricKey, definitionVersion: '1', unit: 'count', statisticKind: item.statisticKind, subjectScope: account ? 'account' : 'content', subjectRef: account ? item.accountUid : contentIdFromUrl(item.platform, item.canonicalUrl), observedAt: item.observedAt, windowStart: item.statisticKind === 'interval' ? item.windowStart : null, windowEnd: item.statisticKind === 'interval' ? item.windowEnd : null, valueState: item.valueState, value: item.valueState === 'reported' && item.value !== '' ? Number(item.value) : null, sourceLabel: item.sourceLabel, outputRevisionId: item.outputRevisionId ? Number(item.outputRevisionId) : null, note: item.note, receiptRef: cleanReference(item.receiptRef) }
  const client = props.client, id = props.project.id
  return execute('observation', body, payload => client.saveObservation(id, payload), () => { draft.value = emptyDraft() })
}
async function selectFile(event) {
  const file = event.target.files?.[0]; if (!file || busy.value) return
  const token = epoch, client = props.client, id = props.project.id
  busy.value = 'preview'; error.value = ''; importPreview.value = null; selectedRows.value = []
  try { if (file.size > 1048576) throw new Error('CSV 超过 1 MiB，请减少行数。'); const text = await file.text(); if (token !== epoch) return; const result = await client.previewImport(id, { csvText: text }); if (token === epoch) importPreview.value = result } catch (err) { if (token === epoch) error.value = creationError(err) } finally { if (token === epoch) { busy.value = ''; event.target.value = '' } }
}
function confirmImport() { const client = props.client, id = props.project.id; return execute('import', { previewId: importPreview.value.previewId, selectedRows: [...selectedRows.value].sort((a,b) => a-b) }, body => client.importRows(id, body), () => { importPreview.value = null; selectedRows.value = [] }) }
function startCorrection(row) { correction.value = { id: row.id, expectedRev: row.revision, valueState: row.valueState, value: row.value ?? '', outputRevisionId: row.outputRevisionId ? String(row.outputRevisionId) : '', note: row.note, receiptRef: row.receiptRef || null, correctionReason: '' } }
function saveCorrection() { const item = correction.value, client = props.client; return execute(`correction-${item.id}`, { expectedRev: item.expectedRev, valueState: item.valueState, value: item.valueState === 'reported' && item.value !== '' ? Number(item.value) : null, outputRevisionId: item.outputRevisionId ? Number(item.outputRevisionId) : null, note: item.note, receiptRef: cleanReference(item.receiptRef), correctionReason: item.correctionReason }, body => client.correctObservation(item.id, body), () => { correction.value = null }) }
function archiveObservation(row) { const client = props.client; return execute(`correction-${row.id}`, { expectedRev: row.revision, archived: !row.archived, correctionReason: row.archived ? '用户恢复观察' : '用户归档观察' }, body => client.correctObservation(row.id, body)) }
async function showHistory(row) { const token = epoch; error.value = ''; try { const result = await props.client.observationHistory(row.id); if (token === epoch) { historyId.value = row.id; history.value = result.rows } } catch (err) { if (token === epoch) error.value = creationError(err) } }
function saveReview() {
  const client = props.client, id = props.project.id, form = reviewDraft.value
  const feedback = reviewSavedFeedback.value.map(({ text, sourceLabel }) => ({ text, sourceLabel }))
  if (form.feedbackText) feedback.push({ text: form.feedbackText, sourceLabel: form.feedbackSource })
  return execute('review', { expectedRev: reviewExpectedRev.value, body: form.body, keep: form.keep, change: form.change, evidence: selectedEvidence.value.map(key => { const [observationId, revision] = key.split(':').map(Number); return { observationId, revision } }), feedback }, body => client.saveReview(id, body), applyReview)
}
async function previewNext() {
  if (busy.value || !review.value || reviewDirty.value) return
  const token = epoch, client = props.client, id = props.project.id
  if(scriptVersionId.value&&!selectedScript.value){error.value='选定脚本版本尚未成功读取，请重新选择并查看原文后再预览。';return}
  if(selectedReferences.value.some(key=>!props.project.references.some(ref=>referenceKey(ref)===key))){error.value='选定资源已从原作品移除，请重新选择再预览。';return}
  const body = { reviewRevision: review.value.revision, title: nextDraft.value.title, goal: nextDraft.value.goal, references: selectedReferences.value.map(key => cleanReference(props.project.references.find(ref=>referenceKey(ref)===key))), scriptVersion:selectedScript.value?{docId:selectedScript.value.docId,versionId:selectedScript.value.versionId,bodySha256:selectedScript.value.bodySha256}:null,outputRevisionIds:[...selectedOutputs.value], acknowledgeUnavailable: false }
  busy.value = 'preview'; error.value = ''; derivationPreview.value = null
  try { const result = await client.previewDerive(id, { ...body, operationId: 'preview' }); if (token === epoch) { derivationBody.value = body; derivationPreview.value = result; acknowledgeUnavailable.value = false } } catch (err) { if (token === epoch) error.value = creationError(err) } finally { if (token === epoch) busy.value = '' }
}
function referenceKey(ref){return JSON.stringify([ref.namespace,ref.id,ref.version,ref.storage_scope,ref.device_ref||''])}
async function loadScriptVersions(restoreVersion=''){const token=epoch,client=props.client,id=props.project.id,docId=scriptDocId.value;scriptVersions.value=[];scriptVersionId.value='';error.value='';if(!docId)return;try{const result=await client.scriptVersions(id,Number(docId));if(token===epoch && docId===scriptDocId.value){scriptVersions.value=result.rows;if(typeof restoreVersion==='string'&&result.rows.some(row=>String(row.versionId)===restoreVersion))scriptVersionId.value=restoreVersion}}catch(err){if(token===epoch)error.value=creationError(err)}}
async function loadReviewHistory(){const token=epoch;try{const result=await props.client.reviewHistory(props.project.id);if(token===epoch)reviewHistory.value=result.rows}catch(err){if(token===epoch)error.value=creationError(err)}}
watch([nextDraft,selectedReferences,selectedOutputs,scriptVersionId,reviewDirty],()=>{derivationPreview.value=null;derivationBody.value=null},{deep:true})
watch([draft,reviewDraft,nextDraft,selectedEvidence,selectedReferences,selectedOutputs,scriptDocId,scriptVersionId,reviewExpectedRev,reviewSavedFeedback],()=>{if(restoringDraft||!draftStore)return;draftStore.save({draft:draft.value,reviewDraft:reviewDraft.value,nextDraft:nextDraft.value,selectedEvidence:selectedEvidence.value,selectedReferences:selectedReferences.value,selectedOutputs:selectedOutputs.value,scriptDocId:scriptDocId.value,scriptVersionId:scriptVersionId.value,reviewExpectedRev:reviewExpectedRev.value,reviewSavedFeedback:reviewSavedFeedback.value});persistenceWarning.value=draftStore.warning()},{deep:true})
onBeforeUnmount(()=>{epoch++})
function createNext() { const client = props.client, id = props.project.id; return execute('derive', { ...derivationBody.value, acknowledgeUnavailable: acknowledgeUnavailable.value }, body => client.derive(id, body), result => { derivationPreview.value = null; emit('created-project', result.project) }) }
async function recover(item) {
  if (busy.value) return
  const token = epoch, store = intentStore; busy.value = 'recover'; error.value = ''
  try { const result = await props.client.operation(item.body.operationId); store.complete(item.kind); if (token !== epoch) return; syncPending(); status.value = '已恢复原保存结果，没有重复创建。'; if (item.kind === 'derive') emit('created-project', result.project); await fetchRecords(token) } catch (err) { if (token === epoch) error.value = (err?.response?.status || err?.status) === 404 ? '未查到已提交结果。可重试原请求，原操作标识保持不变。' : creationError(err) } finally { if (token === epoch) busy.value = '' }
}
function retry(item) {
  const client = props.client, id = props.project.id, { operationId, ...body } = item.body
  const send = payload => item.kind === 'observation' ? client.saveObservation(id,payload) : item.kind === 'review' ? client.saveReview(id,payload) : item.kind === 'import' ? client.importRows(id,payload) : item.kind === 'derive' ? client.derive(id,payload) : client.correctObservation(Number(item.kind.split('-')[1]),payload)
  return execute(item.kind, body, send, result => { if (item.kind === 'derive') emit('created-project', result.project); if (item.kind === 'review') applyReview(result) })
}
async function download(source) {
  const token = epoch; error.value = ''
  try { const result = await source(); if (token !== epoch) return; const url = URL.createObjectURL(new Blob(['\uFEFF',result.content], { type: 'text/csv;charset=utf-8' })); const link = document.createElement('a'); link.href = url; link.download = result.filename; link.click(); URL.revokeObjectURL(url) } catch (err) { if (token === epoch) error.value = creationError(err) }
}
function downloadTemplate() { return download(() => props.client.template()) }
function downloadExport() { return download(() => props.client.exportObservations(props.project.id)) }
</script>

<style scoped>
.source-text{white-space:pre-wrap;overflow-wrap:anywhere;max-height:320px;overflow:auto;background:#F8F9FC;padding:16px;border-radius:8px;font:inherit}.observation-panel{display:grid;gap:24px;color:#0E1318;font-size:16px;line-height:1.6}.panel-heading,.section-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:16px}.panel-heading h2{font-size:24px;font-weight:700;margin:0 0 8px}.panel-heading p,p{margin:8px 0;color:#4B4D52}.section-card{background:#fff;border:1px solid #E4E7EC;border-radius:16px;padding:24px;min-width:0}.section-card>summary,h3{font-size:18px;font-weight:600;margin:0 0 16px;color:#0E1318}summary{cursor:pointer;min-height:44px;display:list-item}h4{font-size:16px;margin:8px 0;font-weight:600;overflow-wrap:anywhere}fieldset{border:0;margin:0;padding:0;min-width:0}.field-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin:16px 0}.span-two{grid-column:1/-1}label{display:flex;flex-direction:column;gap:6px;font-size:15px;font-weight:600}input,select,textarea,button{font:inherit;box-sizing:border-box}input,select,textarea{width:100%;min-height:44px;border:1px solid #D0D5DD;border-radius:10px;padding:9px 12px;background:#fff;color:#0E1318;font-size:16px;font-weight:400}textarea{resize:vertical}button{min-height:44px;border:1px solid #D0D5DD;border-radius:10px;padding:9px 16px;font-size:15px;font-weight:600;background:#fff;color:#4B4D52;cursor:pointer}button:hover:not(:disabled){background:#FAF8FF;border-color:#6941C6;color:#6941C6}.primary{background:linear-gradient(135deg,#2563EB,#9333EA);border-color:transparent;color:#fff}.primary:hover:not(:disabled){background:linear-gradient(135deg,#1D4ED8,#7E22CE);color:#fff}button:disabled,fieldset:disabled{opacity:.6;cursor:not-allowed}input:focus-visible,select:focus-visible,textarea:focus-visible,button:focus-visible,summary:focus-visible,a:focus-visible{outline:3px solid #6941C6;outline-offset:3px}.help,.empty{font-size:14px;color:#686B70}.empty{padding:24px 0}.notice{padding:16px;border-radius:12px;background:#F0EBFF;color:#4B4D52}.error{background:#FFF2F2;color:#B53333}.actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0}.check-label{display:flex;flex-direction:row;gap:10px;align-items:flex-start;font-size:14px;font-weight:400;min-height:44px;padding:8px 0}.check-label input{width:20px;min-height:20px;flex:0 0 20px;margin:3px 0}.evidence-options{margin:16px 0}.evidence-options legend{font-size:15px;font-weight:600}.preview-area,.history,.correction{background:#F8F9FC;border-radius:12px;padding:16px;margin-top:16px}.preview-list,.plain-list{list-style:none;margin:0;padding:0}.preview-list{max-height:360px;overflow:auto}.plain-list>li{padding:12px 0;border-bottom:1px solid #E4E7EC}.comparison-group{border-top:1px solid #E4E7EC;padding:16px 0}.observation-row{padding:16px 0;border-bottom:1px solid #E4E7EC;overflow-wrap:anywhere}.row-title{display:flex;gap:16px;flex-wrap:wrap;align-items:baseline}.row-title strong{font-size:24px;font-variant-numeric:tabular-nums}.row-title span{font-size:14px;color:#686B70}.observation-row a{color:#2563EB;font-size:14px}.file-label{font-size:14px}.file-label input{padding:6px}.section-heading h3{margin:0}.section-heading .actions{margin:0}@media(max-width:760px){.field-grid{grid-template-columns:minmax(0,1fr)}.span-two{grid-column:auto}.section-card{padding:16px}.panel-heading,.section-heading{flex-direction:column}.actions button{flex:1}.row-title{gap:8px}.notice{padding:12px}}
</style>
