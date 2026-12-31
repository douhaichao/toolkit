<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { History, Upload, Video, ScanText } from '../../icons/index.js'
import VideoCloudInsightResult from '../../components/VideoCloudInsightResult.vue'
import VideoTranscriptResult from '../../components/VideoTranscriptResult.vue'
import { cloudInsightToTxt } from '../../components/videoCloudInsightText.js'
import { fullIdeaText, fullInsightToTxt, fullOcrSegments, fullOutputStatus, fullPromptText, fullShotText, fullStoryboardShots, fullTopicIdeas, isSelectedFullReport, normalizeFullTranscript, selectedFullOutputs } from '../../components/videoFullInsightText.js'
import { transcriptToTxt } from '../../components/videoTranscriptText.js'
import { DESKTOP_DL_WORKBENCH_DOWNLOADS } from '../../desktopDownloads.js'
import { canRetryInsightJob, cloudCapabilities, createInsightPoller, hasRequestedOutputs, insightRetrySource, isFullReportJob, isPollingStatus, makeInsightSource, retryQuoteJobId } from '../../videoInsightsState.js'
import { uploadTranscriptVideo } from '../../videoTranscriptUpload.js'
import { insightHistoryPage, insightHistoryTimestamp } from '../../videoInsightsHistory.js'
import * as client from '../../videoInsightsApi.js'
import api from '../../api'
import { useUser } from '../../store'
import InsightHandoff from '../../creation/InsightHandoff.vue'
import { creationEnabled } from '../../creation/features.mjs'
import { createInsightClient } from '../../creation/insight-client.mjs'
import { parseInsightAsset, openExactInsightReport } from '../../creation/insight-handoff.mjs'


const user=useUser(), handoff=ref(null)
const handoffOwner=computed(()=>user.me?.id ? `${location.origin}|${user.me.id}` : '')
const handoffClient=createInsightClient(async(method,url,data,params)=>(await api.request({method,url,data,params})).data)
async function importProjectAsset(value,assertCurrent){
 if(!creationEnabled)throw Error('作品模块暂未开放')
 if(!capability.value.enabled)throw Error(capability.value.reason || '当前端暂不支持解析')
 let file
 if(value.sourceRef.storage_scope==='local'){
  file=await new Promise(resolve=>{const picker=document.createElement('input');picker.type='file';picker.accept='video/*';picker.onchange=()=>resolve(picker.files?.[0]);picker.oncancel=()=>resolve(null);picker.click()})
  assertCurrent();if(!file)throw Error('未选择原视频')
  const expected=value.fingerprint || (/^[a-f0-9]{64}$/.test(value.sourceRef.version)?'sha256:'+value.sourceRef.version:'')
  if(!expected)throw Error('原素材缺少可验证的内容指纹，请在原设备重新登记')
  const actual='sha256:'+Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer())),b=>b.toString(16).padStart(2,'0')).join('')
  assertCurrent();if(actual!==expected)throw Error('所选文件内容不符，未上传；请重新定位原版本')
 }else{
  const response=await api.post(`/api/v1/creation/projects/${value.projectId}/analysis/input/file`,{assetRef:value.assetRef},{responseType:'blob'})
  assertCurrent();file=new File([response.data],response.headers['x-media-filename']||'selected-video.mp4',{type:response.data.type})
 }
 if(caps.value?.max_bytes && file.size>caps.value.max_bytes)throw Error('视频超过当前解析大小上限')
 assertCurrent()
 const result=await uploadTranscriptVideo(file,{put:(...args)=>{assertCurrent();return fetch(...args)},createUpload:async body=>{assertCurrent();return client.createTranscriptUpload(body)},completeUpload:async(...args)=>{assertCurrent();return client.completeTranscriptUpload(...args)}})
 assertCurrent();uploaded.value={...result,name:file.name};form.file_id=result.file_id;form.source_kind='upload';retryId.value=null;retrySource.value=null
}
async function openCreationReport(){
 if(!creationEnabled || !route.query.creationReport)return false
 const owner=handoffOwner.value,context=contextEpoch,ticket=++reportEpoch
 const current=()=>!disposed && contextEpoch===context && reportEpoch===ticket && handoffOwner.value===owner
 poller.stop();job.value=null
 try{const reference=parseInsightAsset(route.query.creationReport);if(!reference)return false
  const report=await openExactInsightReport(reference,{readCloud:client.getInsightJob,readLocal:()=>{throw Error('这份报告只在原 Desktop 设备')},deviceRef:'',assertCurrent:()=>{if(!current())throw Error('账号或作品报告入口已切换')}})
  if(current())job.value=report;return true
 }catch(e){if(current())problem(e);return true}
}
const router = useRouter()
const route = useRoute()
const desktopUrl = DESKTOP_DL_WORKBENCH_DOWNLOADS[0]?.url || ''
const caps = ref(null)
const error = ref('')
const busy = ref(false)
const uploaded = ref(null)
const quote = ref(null)
const quoteInput = ref(null)
const confirmed = ref(false)
const requestId = ref(crypto.randomUUID())
const retryId = ref(null)
const retrySource = ref(null)
const job = ref(null)
const history = ref([])
const historyPage = ref(1)
const visibleHistory = computed(() => insightHistoryPage(history.value,historyPage.value))
const form = reactive({ source_kind:'link', file_id:'', url:'', requested_outputs:['transcript'], prompt_language:'zh' })
const source = computed(() => retrySource.value || makeInsightSource(form))
const capability = computed(() => cloudCapabilities(caps.value || {}))
const visualSelected = computed(() => form.requested_outputs.some(item => item === 'prompt' || item === 'storyboard'))
const canSubmit = computed(() => capability.value.enabled && !busy.value && (
  form.source_kind === 'upload' ? !!form.file_id : !!form.url.trim()
) && hasRequestedOutputs(source.value))
const quoteLabel = computed(() => {
  const outputs = source.value.requested_outputs
  if (outputs.length === 1 && outputs[0] === 'transcript') return '对白识别费用上限'
  if (!outputs.includes('transcript')) return '云端画面理解费用上限'
  return '所选功能费用上限'
})
const allOutputOptions = [
  {id:'transcript',label:'原文对白',description:'ASR 原文与真实时间轴'},
  {id:'prompt',label:'视频生成提示词',description:'根据画面生成可直接使用的整体提示词'},
  {id:'storyboard',label:'主要镜头参考',description:'主要画面与景别概述，不生成精确切镜时间'},
]
const outputOptions = computed(() => allOutputOptions.filter(option => capability.value.outputs.includes(option.id)))
const statuses = {
  pending:'等待处理', preparing:'准备媒体', understanding:'提取对白', analyzing:'整理结果',
  running:'处理中', success:'已完成', partial_success:'部分完成', failed:'失败', skipped:'未启用',
  blocked:'依赖未完成', not_requested:'未选择',
}
const stageLabels = {asr:'语音识别',visual:'云端画面理解',analysis:'提示词生成',ocr:'画面文字'}
let disposed = false,contextEpoch=0,reportEpoch=0

function problem(e) {
  const status = e.response?.status
  const labels = {
    401:'登录已过期，请重新登录。', 402:'余额不足，请前往账单充值。',
    403:'需要有效会员及工具权限。', 404:'任务或上传引用不可用，请重新选择。',
    409:'报价或请求状态已变化，请重新获取报价。', 422:'视频或链接不可用，请检查后重试。',
    429:'请求较多，请稍后重试。', 503:'对白提取服务暂未开放。',
  }
  error.value = labels[status] || (typeof e.response?.data?.detail === 'string' ? e.response.data.detail : e.message) || '网络失败，请稍后重试'
}

const poller = createInsightPoller({
  fetchJob:client.getInsightJob,
  onUpdate:value => { job.value = value },
  onError:problem,
})

watch(source, () => {
  quote.value = null
  quoteInput.value = null
  confirmed.value = false
  requestId.value = crypto.randomUUID()
}, {deep:true})

async function loadHistory() {
  try {
    const rows = await client.listInsightJobs()
    if (!disposed) {
      history.value = rows
      historyPage.value = 1
    }
  } catch (e) { problem(e) }
}

function historyTime(value) {
  const timestamp = insightHistoryTimestamp(value)
  return timestamp == null ? '时间未知' : new Date(timestamp).toLocaleString('zh-CN',{hour12:false})
}

function openJob(id) {
  reportEpoch++
  poller.stop()
  job.value = null
  error.value = ''
  retryId.value = null
  retrySource.value = null
  router.replace({query:{...route.query,job:String(id)}})
  poller.start(id)
}

async function upload(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || busy.value) return
  if (caps.value?.max_bytes && file.size > caps.value.max_bytes) {
    error.value = `视频超过大小上限（${Math.round(caps.value.max_bytes / 1024 / 1024)}MB）`
    return
  }
  busy.value = true
  error.value = ''
  try {
    const result = await uploadTranscriptVideo(file, {
      createUpload:client.createTranscriptUpload,
      completeUpload:client.completeTranscriptUpload,
    })
    uploaded.value = {...result,name:file.name}
    form.file_id = result.file_id
    form.source_kind = 'upload'
  } catch (e) { problem(e) }
  finally { busy.value = false }
}

async function getQuote() {
  busy.value = true
  error.value = ''
  confirmed.value = false
  const snapshot = JSON.parse(JSON.stringify(source.value))
  try {
    const result = await client.quoteInsight(snapshot,retryQuoteJobId(retryId.value,job.value))
    if (JSON.stringify(source.value) === JSON.stringify(snapshot)) {
      quote.value = result
      quoteInput.value = snapshot
    }
  } catch (e) { problem(e) }
  finally { busy.value = false }
}

async function submit() {
  const submitOwner=handoffOwner.value,submitProject=(creationEnabled?String(route.query.creationProject||''):''),submitTicket=contextEpoch,originalHandoff=handoff.value
  const trackCreated=originalHandoff?.captureTracker?.()
  const current=()=>!disposed && submitTicket===contextEpoch && submitOwner===handoffOwner.value && submitProject===(creationEnabled?String(route.query.creationProject||''):'')
  if (busy.value || !confirmed.value || !quote.value) return
  busy.value = true
  error.value = ''
  try {
    const input = {...quoteInput.value,quote_id:quote.value.quote_id,request_id:requestId.value}
    const result = retryId.value
      ? await client.retryInsightJob(retryId.value,input)
      : await client.createInsightJob(input)
    if(trackCreated)trackCreated(result.id,false)
    if(!current())return
    quote.value = null
    confirmed.value = false
    retryId.value = null
    retrySource.value = null
    requestId.value = crypto.randomUUID()
    if(!trackCreated)originalHandoff?.track(result.id,false)
    openJob(result.id)
    await loadHistory()
  } catch (e) {
    if(current()){problem(e);if ([409,422].includes(e.response?.status)) quote.value = null}
  } finally { if(current())busy.value = false }
}

function prepareRetry() {
  if (!job.value) return
  retryId.value = job.value.id
  retrySource.value = insightRetrySource(job.value)
  Object.assign(form, makeInsightSource(job.value.source || {}))
  quote.value = null
  requestId.value = crypto.randomUUID()
  window.scrollTo({top:0,behavior:'smooth'})
}

function chooseOutputs(outputs) {
  form.requested_outputs = outputs.filter(output => capability.value.outputs.includes(output))
}

async function copy(text, label = '内容') {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success(`${label}已复制`)
  } catch { ElMessage.error('复制失败，请选中文本手动复制') }
}

function downloadText(content, name) {
  const url = URL.createObjectURL(new Blob([content],{type:'text/plain;charset=utf-8'}))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url),1000)
}

function downloadTxt() {
  downloadText(transcriptToTxt(job.value?.transcript || {}),`视频对白-${job.value?.id || '结果'}.txt`)
}
function downloadCloudTxt() { downloadText(cloudInsightToTxt(job.value || {}),`视频理解-${job.value?.id || '结果'}.txt`) }
function downloadFullTxt() { downloadText(fullInsightToTxt(job.value || {}),`视频理解历史-${job.value?.id || '结果'}.txt`) }

onMounted(async () => {
  try {
    caps.value = await client.getInsightCapabilities()
    const supported = cloudCapabilities(caps.value).outputs
    form.requested_outputs = form.requested_outputs.filter(output => supported.includes(output))
    if (!form.requested_outputs.length && supported.length) form.requested_outputs = [supported.includes('transcript') ? 'transcript' : supported[0]]
  }
  catch (e) { problem(e) }
  if (disposed) return
  await loadHistory()
  if (!disposed && await openCreationReport()) return
  if (!disposed && route.query.job) openJob(route.query.job)
})
watch(()=>[handoffOwner.value,...(creationEnabled?[route.query.creationProject,route.query.creationAsset,route.query.creationReport]:[])],()=>{contextEpoch++;reportEpoch++;poller.stop();job.value=null;busy.value=false;form.file_id='';uploaded.value=null;quote.value=null;quoteInput.value=null;confirmed.value=false;if(!disposed&&creationEnabled&&route.query.creationReport)openCreationReport()},{flush:'sync'})
onBeforeUnmount(() => { disposed = true; poller.stop() })
</script>

<template>
  <main class="transcript-page">
    <header class="heading">
      <div class="heading-icon"><ScanText :size="32" weight="fill" /></div>
      <div><h1>{{ $t("视频理解与提示词") }}</h1><p>{{ $t("输入抖音、快手、小红书、B站等视频链接，或上传本地视频；按需提取对白、创作提示词与镜头参考。") }}</p></div>
    </header>
    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon class="notice" />
    <el-alert v-if="caps && !capability.enabled" :title="capability.reason" type="info" :closable="false" class="notice" />

    <InsightHandoff v-if="creationEnabled" ref="handoff" :client="handoffClient" :owner-id="handoffOwner" :project-id="route.query.creationProject" :asset-query="route.query.creationAsset" :report="job" :enabled="capability.enabled" :busy="busy" :import-asset="importProjectAsset" />
    <div class="workspace">
      <section class="panel input-panel">
        <h2>{{ retryId ? `重试任务 #${retryId}` : $t('选择需要的结果') }}</h2>
        <p v-if="retryId" class="muted">{{ $t("将使用原任务来源和功能选择，仅为未完成阶段重新报价。") }}</p>
        <p class="muted">{{ $t("任务在后台处理，离开页面后仍可从账号历史继续查看。") }}</p>
        <el-alert :title="$t(&quot;需要更细致的分镜、表情动作、镜头分析和可编辑生成提示词？使用 Desktop 完整分析。官方模式无需自行配置 Key。&quot;)" type="info" :closable="false" show-icon />
        <a v-if="desktopUrl" class="desktop-link" :href="desktopUrl" target="_blank" rel="noopener">{{ $t("下载 Windows Desktop") }}</a>

        <el-form label-position="top" :disabled="busy || !capability.enabled || !!retryId">
          <el-form-item :label="$t(&quot;需要的结果&quot;)">
            <div class="preset-row">
              <el-button v-if="capability.outputs.includes('transcript')" size="small" @click="chooseOutputs(['transcript'])">{{ $t("仅对白") }}</el-button>
              <el-button v-if="capability.outputs.includes('transcript') && capability.outputs.includes('prompt')" size="small" @click="chooseOutputs(['transcript','prompt'])">{{ $t("对白 + 提示词") }}</el-button>
              <el-button v-if="capability.outputs.includes('prompt') && capability.outputs.includes('storyboard')" size="small" @click="chooseOutputs(['prompt','storyboard'])">{{ $t("提示词 + 镜头参考") }}</el-button>
            </div>
            <el-checkbox-group v-model="form.requested_outputs" class="output-options">
              <label v-for="item in outputOptions" :key="item.id" class="output-option">
                <el-checkbox :value="item.id">{{ $t(item.label) }}</el-checkbox>
                <small>{{ $t(item.description) }}</small>
              </label>
            </el-checkbox-group>
            <p v-if="!form.requested_outputs.length" class="selection-error">{{ $t("至少选择一项结果后才能报价。") }}</p>
            <p v-else-if="!form.requested_outputs.includes('transcript') && visualSelected" class="muted">{{ $t("将根据画面生成，不包含原声对白。") }}</p>
          </el-form-item>
          <el-form-item v-if="visualSelected" :label="$t(&quot;生成语言&quot;)">
            <el-radio-group v-model="form.prompt_language"><el-radio-button value="zh">{{ $t("中文") }}</el-radio-button><el-radio-button value="en">English</el-radio-button></el-radio-group>
          </el-form-item>
          <el-form-item :label="$t(&quot;视频来源&quot;)">
            <el-radio-group v-model="form.source_kind">
              <el-radio-button value="link">{{ $t("平台链接") }}</el-radio-button>
              <el-radio-button value="upload">{{ $t("本地视频") }}</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <template v-if="form.source_kind === 'link'">
            <el-form-item :label="$t(&quot;分享链接&quot;)">
              <el-input v-model="form.url" type="textarea" :rows="4" :placeholder="$t(&quot;粘贴抖音、小红书、B站、快手等平台的完整分享文案，系统会自动识别网址和平台&quot;)" />
            </el-form-item>
          </template>
          <template v-else>
            <label class="upload-zone" :class="{disabled:busy || !capability.enabled}">
              <Upload :size="22" />
              <span>{{ $t(uploaded?.name || (form.file_id ? '已选择视频，可重新上传' : '选择本地视频')) }}</span>
              <small>{{ $t("文件直传临时存储，不经过业务服务器中转；约 24 小时后清理") }}</small>
              <input :aria-label="$t(&quot;选择本地视频&quot;)" type="file" accept="video/mp4,video/quicktime,video/webm" :disabled="busy || !capability.enabled" @change="upload" />
            </label>
          </template>
        </el-form>

        <div v-if="quote" class="quote-box">
          <h3>{{ $t("本次费用") }}</h3>
          <p><span>{{ $t(quoteLabel) }}</span><strong>¥{{ $t(Number(quote.max_total || 0).toFixed(2)) }}</strong></p>
          <p v-for="stage in quote.stages || []" :key="stage.stage || stage.id"><span>{{ $t(stageLabels[stage.stage || stage.id] || stage.stage || stage.id) }}</span><strong>{{ $t(stage.max_cost == null ? '已计入' : `¥${Number(stage.max_cost).toFixed(2)}`) }}</strong></p>
          <p v-if="quote.attachment_max"><span>{{ $t("平台链接准备上限") }}</span><strong>¥{{ $t(Number(quote.attachment_max).toFixed(2)) }}</strong></p>
          <p class="muted">{{ $t("各阶段按实际用量结算，报价有效 10 分钟。") }}</p>
          <el-checkbox v-model="confirmed">{{ $t("确认费用并开始处理") }}</el-checkbox>
        </div>
        <el-button v-if="!quote" type="primary" class="main-action" :disabled="!canSubmit" :loading="busy" @click="getQuote">{{ $t("获取费用报价") }}</el-button>
        <el-button v-else type="primary" class="main-action" :disabled="!confirmed" :loading="busy" @click="submit">{{ $t(retryId ? '确认费用并重试' : '确认费用并开始') }}</el-button>
      </section>

      <section class="results">
        <section class="panel history-panel">
          <div class="row"><h2><History :size="18" />{{ $t(" 视频理解历史") }}</h2><el-button text @click="loadHistory">{{ $t("刷新") }}</el-button></div>
          <p class="muted">{{ $t("最近 30 条记录 · 每页 10 条 · 按创建时间倒序") }}</p>
          <div v-if="visibleHistory.total" class="history-list" :aria-label="$t(&quot;选择历史结果&quot;)">
            <button v-for="item in visibleHistory.rows" :key="item.id" type="button" class="history-item" :class="{selected:String(job?.id) === String(item.id)}" :aria-pressed="String(job?.id) === String(item.id)" @click="openJob(item.id)">
              <span><strong>{{ $t("任务 #") }}{{ $t(item.id) }}</strong><small>{{ $t(historyTime(item.created_at)) }}</small></span>
              <span class="history-status">{{ $t(statuses[item.status] || item.status) }}</span>
            </button>
          </div>
          <p v-else class="history-empty muted">{{ $t("暂无视频理解历史，完成任务后可在这里查看。") }}</p>
          <nav v-if="visibleHistory.total" class="history-pagination" :aria-label="$t(&quot;历史分页&quot;)">
            <el-button size="small" :disabled="visibleHistory.page === 1" @click="historyPage = visibleHistory.page - 1">{{ $t("上一页") }}</el-button>
            <span class="muted" aria-live="polite">{{ $t("第 ") }}{{ $t(visibleHistory.page) }} / {{ $t(visibleHistory.pageCount) }}{{ $t(" 页 · 共 ") }}{{ $t(visibleHistory.total) }}{{ $t(" 条") }}</span>
            <el-button size="small" :disabled="visibleHistory.page === visibleHistory.pageCount" @click="historyPage = visibleHistory.page + 1">{{ $t("下一页") }}</el-button>
          </nav>
        </section>

        <section v-if="job" class="panel report-panel">
          <div class="row"><h2>{{ $t("任务 #") }}{{ $t(job.id) }}</h2><el-tag :type="job.status === 'failed' ? 'danger' : job.status === 'success' ? 'success' : job.status === 'partial_success' ? 'warning' : 'info'">{{ $t(statuses[job.status] || job.status) }}</el-tag><el-button text @click="poller.start(job.id)">{{ $t("刷新") }}</el-button></div>
          <p v-if="isPollingStatus(job.status)" class="muted" aria-live="polite">{{ $t("正在后台处理，可以离开页面，任务会继续。") }}</p>
          <el-alert v-if="job.error" :title="job.error" type="warning" :closable="false" />
          <p v-for="stage in job.attempts?.at(-1)?.stages || []" :key="stage.stage || stage.id" class="stage-line">{{ $t(stageLabels[stage.stage || stage.id] || stage.stage || stage.id) }}：{{ $t(statuses[stage.status] || stage.status) }}{{ $t(" · 实扣 ¥") }}{{ $t(Number(stage.cost || 0).toFixed(2)) }}</p>
          <el-button v-if="canRetryInsightJob(job)" @click="prepareRetry">{{ $t("准备重试并重新报价") }}</el-button>
          <VideoTranscriptResult v-if="(job.result_kind === 'transcript' && job.status === 'success') || (job.result_kind === 'cloud_insight' && job.requested_outputs?.includes('transcript') && job.output_statuses?.transcript === 'success')" :result="job.transcript" :desktop-url="desktopUrl" :report-id="job.id" :report-version="job.attempt_no" @copy="copy" @download="downloadTxt" />
          <VideoCloudInsightResult v-if="job.result_kind === 'cloud_insight' && (job.requested_outputs?.some(item => item === 'prompt' || item === 'storyboard') || (job.requested_outputs?.includes('transcript') && job.output_statuses?.transcript !== 'success'))" :job="job" :desktop-url="desktopUrl" @copy="copy" @download="downloadCloudTxt" />
          <section v-else-if="isFullReportJob(job)" class="legacy-report">
            <el-alert :title="$t(&quot;这是历史视频理解报告，可继续阅读；详细分镜等完整能力请使用 Desktop。&quot;)" type="info" :closable="false" />
            <div class="result-actions"><el-button @click="copy(fullInsightToTxt(job),'全部结果')">{{ $t("复制全部") }}</el-button><el-button @click="downloadFullTxt">{{ $t("下载 TXT") }}</el-button></div>
            <template v-if="!isSelectedFullReport(job)">
              <h3>{{ $t(job.analysis?.positioning || '历史视频理解报告') }}</h3>
              <p>{{ job.analysis?.summary }}</p>
              <h3 v-if="fullPromptText(job)">{{ $t("视频生成提示词") }}</h3>
              <div v-if="fullPromptText(job)" class="legacy-prompt">{{ fullPromptText(job) }}</div>
            </template>
            <template v-else>
              <VideoTranscriptResult v-if="selectedFullOutputs(job).includes('transcript') && fullOutputStatus(job,'transcript') === 'success'" :result="normalizeFullTranscript(job)" :desktop-url="desktopUrl" :report-id="job.id" :report-version="job.attempt_no" @copy="copy" @download="downloadFullTxt" />
              <section v-else-if="selectedFullOutputs(job).includes('transcript')" class="saved-output"><h3>{{ $t("原文对白") }}</h3><p>{{ $t(statuses[fullOutputStatus(job,'transcript')] || fullOutputStatus(job,'transcript')) }}</p></section>
              <section v-if="selectedFullOutputs(job).includes('prompt')" class="saved-output">
                <h3>{{ $t("视频生成提示词") }}</h3><div class="legacy-prompt">{{ fullOutputStatus(job,'prompt') === 'success' ? fullPromptText(job) : (statuses[fullOutputStatus(job,'prompt')] || fullOutputStatus(job,'prompt')) }}</div>
              </section>
              <section v-if="selectedFullOutputs(job).includes('storyboard')" class="saved-output">
                <h3>{{ $t("分镜分析") }}</h3>
                <template v-if="fullOutputStatus(job,'storyboard') === 'success'">
                  <p v-if="job.analysis?.storyboard_text">{{ job.analysis.storyboard_text }}</p>
                  <p v-if="job.visual_evidence?.summary">{{ job.visual_evidence.summary }}</p>
                  <article v-for="(shot,index) in fullStoryboardShots(job)" :key="shot.shot_id || index" class="saved-card"><pre>{{ fullShotText(shot,index) }}</pre></article>
                </template>
                <p v-else>{{ $t(statuses[fullOutputStatus(job,'storyboard')] || fullOutputStatus(job,'storyboard')) }}</p>
              </section>
              <section v-if="selectedFullOutputs(job).includes('ocr')" class="saved-output">
                <h3>{{ $t("画面文字") }}</h3>
                <template v-if="fullOutputStatus(job,'ocr') === 'success'"><p v-if="!fullOcrSegments(job).length">{{ $t("未识别到画面文字") }}</p><article v-for="(segment,index) in fullOcrSegments(job)" :key="segment.evidence_id || index" class="saved-card"><p>{{ segment.text }}</p></article></template>
                <p v-else>{{ $t(statuses[fullOutputStatus(job,'ocr')] || fullOutputStatus(job,'ocr')) }}</p>
              </section>
              <section v-if="selectedFullOutputs(job).includes('creative_plan')" class="saved-output">
                <h3>{{ $t("创作方案") }}</h3>
                <template v-if="fullOutputStatus(job,'creative_plan') === 'success'"><p v-if="!fullTopicIdeas(job).length">{{ $t("暂无创作方案") }}</p><article v-for="(idea,index) in fullTopicIdeas(job)" :key="idea.title || index" class="saved-card"><pre>{{ fullIdeaText(idea,index) }}</pre></article></template>
                <p v-else>{{ $t(statuses[fullOutputStatus(job,'creative_plan')] || fullOutputStatus(job,'creative_plan')) }}</p>
              </section>
            </template>
          </section>
        </section>
        <section v-else class="panel empty-panel"><Video :size="42" /><h2>{{ $t("从一段视频开始") }}</h2><p>{{ $t("选择需要的结果，完成后可复制或下载 TXT。") }}</p></section>
      </section>
    </div>
  </main>
</template>

<style scoped>
.history-list{display:grid;gap:6px}.history-item{display:flex;align-items:center;justify-content:space-between;gap:16px;width:100%;padding:9px 12px;border:1px solid var(--color-border-secondary);border-radius:10px;background:var(--color-bg-primary,white);color:inherit;font:inherit;text-align:left;cursor:pointer}.history-item>span:first-child{display:grid;gap:2px;min-width:0}.history-item strong{font-size: var(--font-size-body);font-weight:500}.history-item small{font-size: var(--font-size-meta)}.history-item:hover,.history-item.selected{border-color:var(--el-color-primary);background:var(--el-color-primary-light-9)}.history-item:focus-visible{outline:2px solid var(--el-color-primary);outline-offset:2px}.history-status{flex:none;font-size: var(--font-size-meta);color:var(--color-text-secondary)}.history-pagination{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:14px}.history-empty{padding:16px 0;margin:0}
.transcript-page{max-width:1440px;margin:auto;color:var(--color-text-primary);line-height:1.6}.heading{display:flex;gap:16px;align-items:center;margin-bottom:24px}.heading-icon{display:grid;place-items:center;flex:none;width:56px;height:56px;border-radius:50%;background:var(--color-category-insights);color:white}.heading h1{margin:0;font-size: var(--font-size-page-title)}.heading p{margin:4px 0;color:var(--color-text-secondary)}.workspace{display:grid;grid-template-columns:380px minmax(0,1fr);gap:24px;align-items:start}.panel{padding:24px;background:white;border:1px solid var(--color-border-secondary);border-radius:var(--radius-lg);box-shadow:none;min-width:0}.panel h2{font-size: var(--font-size-card-title);margin:0 0 12px}.notice{margin-bottom:16px}.muted,small{color:var(--color-text-tertiary);font-size: var(--font-size-meta)}.desktop-link{display:inline-block;margin:10px 0 18px;color:var(--el-color-primary)}.preset-row{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}.output-options{display:grid;width:100%;gap:8px}.output-option{display:grid;padding:10px 12px;border:1px solid var(--color-border-secondary);border-radius:10px}.output-option small{padding-left:24px}.selection-error{margin:8px 0 0;color:var(--color-error-normal);font-size: var(--font-size-meta)}.upload-zone{position:relative;display:flex;flex-direction:column;gap:8px;align-items:center;padding:24px 12px;border:1px dashed var(--color-border-secondary);border-radius:12px;background:var(--color-fill-primary);cursor:pointer;text-align:center}.upload-zone input{position:absolute;inset:0;opacity:0;width:100%;height:100%;cursor:pointer}.disabled{opacity:.6;cursor:default}.main-action{width:100%;margin-top:20px;min-height:42px}.quote-box{background:var(--color-fill-primary);padding:16px;border-radius:12px;margin-top:20px}.quote-box p{display:flex;justify-content:space-between;gap:12px}.quote-box .muted{display:block}.results{display:grid;gap:20px}.row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.row h2{display:flex;align-items:center;gap:8px;margin:0;flex:1}.history-panel .el-select{width:100%;margin-top:12px}.report-panel{display:grid;gap:18px}.stage-line{padding:12px;border-radius:10px;background:var(--color-fill-primary)}.legacy-report,.saved-output{display:grid;gap:12px}.result-actions{display:flex;gap:8px;flex-wrap:wrap}.legacy-prompt,.saved-card{font-size:var(--font-size-reading);line-height:var(--line-height-reading);white-space:pre-wrap;padding:18px;border-radius:12px;background:var(--color-fill-primary)}.saved-card pre{margin:0;white-space:pre-wrap;font:inherit}.empty-panel{text-align:center;padding:64px 24px;color:var(--color-text-secondary)}.empty-panel svg{color:#2563eb;margin-bottom:16px}@media(max-width:900px){.workspace{grid-template-columns:1fr}.heading h1{font-size: var(--font-size-page-title)}}@media(max-width:480px){.panel{padding:16px}.heading{align-items:flex-start}.heading-icon{width:44px;height:44px}}
</style>
