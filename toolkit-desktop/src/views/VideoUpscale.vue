<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("视频超清") }}</h2>
        <p class="subtitle">{{ $t("720P 低清视频 AI 超分辨率增强 → 1440P 高清，画面无损放大、音轨完整。CYOK 用你自己的阿里云 Key 跑超分（算力走你账户）、代理模式按视频时长收算力费；附件 OSS 上传每日有免费额度。") }}</p>
      </div>
    </header>

    <KeyModeBar ref="modeBar" />

    <!-- 计费条：附件存储费两模式统一（每日免费 N 次 + 超额 ¥/次）；代理模式另按秒收计算费 -->
    <div class="quota" v-if="quota">
      <div class="quota-main">
        <Sparkles :size="20" class="quota-icon" />
        <span>{{ $t("今日免费上传") }} <b>{{ ossRemaining }}</b>/{{ ossFree }} {{ $t("次") }}<template v-if="ossRemaining === 0">{{ $t("，超出") }} <b>¥{{ ossPrice }}</b>{{ $t("/次") }}</template></span>
        <template v-if="official">
          <span class="quota-sub">{{ $t("代理模式另按 ¥") }}{{ quota.proxy_price_per_sec }}{{ $t("/秒收算力费 · 余额 ¥") }}{{ balanceStr }}</span>
        </template>
        <template v-else>
          <span class="quota-sub">{{ $t("CYOK 模式：超分算力走你自己的阿里云 Key") }}</span>
        </template>
      </div>
      <el-tag v-if="!quota.enabled" size="small" type="warning" effect="light">{{ quota.reason || $t("暂未启用") }}</el-tag>
    </div>

    <!-- CYOK：首次使用需在阿里云开通「视频增强」服务，否则接口报 InvalidApi.NotPurchase -->
    <el-alert v-if="!official" type="warning" :closable="true" show-icon class="cyok-alert">
      <template #title>{{ $t("CYOK 模式：首次使用需先在阿里云开通「视频增强」服务") }}</template>
      <div class="cyok-alert-body">
        {{ $t("超分算力走你自己的阿里云账号，需先开通该服务（按量付费）后才能超清，否则会报「InvalidApi.NotPurchase」。") }}
        <a class="cyok-link" @click="openViapiPurchase">{{ $t("前往阿里云开通「视频增强」 →") }}</a>
      </div>
    </el-alert>

    <!-- 上传 / 进行中 -->
    <section class="uploader">
      <div class="up-inner">
        <div class="up-icon"><Sparkles :size="26" /></div>
        <div class="up-title">{{ $t("选择一段 720P 视频，一键 AI 超清") }}</div>
        <div class="up-desc">
          {{ $t("支持 MP4 / MOV / MKV / AVI / FLV / TS 等，≤") }} {{ quota?.max_mb || 1024 }}MB、≤ {{ quota?.max_seconds || 300 }}s。
          <template v-if="official">{{ $t("代理模式：用平台官方 Key，按视频时长实时从余额扣算力费（开始前会明示金额），附件 OSS 上传另计。") }}</template>
          <template v-else>{{ $t("CYOK 模式：用你自己的阿里云 Key 跑超分（算力走你账户）；附件 OSS 上传每日") }} {{ ossFree }} {{ $t("次免费、超出 ¥") }}{{ ossPrice }}{{ $t("/次。") }}</template>
        </div>
        <el-button type="primary" size="large" :loading="busy"
          :disabled="quota && quota.enabled === false" @click="pickAndRun">
          <template #icon><Upload :size="20" /></template>
          {{ busy ? busyLabel : $t("选择视频并开始超清") }}
        </el-button>
        <div v-if="!official && !keyReady" class="up-warn">
          <AlertCircle :size="20" /> {{ $t("CYOK 模式尚未配置阿里云 AccessKey，") }}<a @click="openModelSettings">{{ $t("去「设置 · 模型设置」填写") }}</a>{{ $t("，或切换为代理模式") }}
        </div>
      </div>
    </section>

    <!-- 当前任务进度 / 结果 -->
    <section v-if="activeJob" class="active card">
      <div class="card-head">
        <span class="card-title">{{ activeJob.filename || $t("超清任务") }}</span>
        <el-tag size="small" :type="statusType(activeJob.status)" effect="light">{{ statusLabel(activeJob.status) }}</el-tag>
      </div>

      <template v-if="activeJob.status === 'running' || activeJob.status === 'pending'">
        <el-progress :percentage="stagePercent(activeJob.stage)" :indeterminate="true" :duration="2"
          striped striped-flow :stroke-width="10" color="#9333ea" />
        <div class="stage-text"><Loader :size="20" class="spin" /> {{ stageLabel(activeJob.stage) }}</div>
      </template>

      <template v-else-if="activeJob.status === 'success'">
        <video class="result-video" :src="activeJob.video_url" controls preload="metadata"></video>
        <div class="result-actions">
          <el-button type="primary" @click="saveResult(activeJob)">
            <template #icon><DownloadIcon :size="20" /></template>
            {{ $t("保存成片到本地") }}
          </el-button>
          <span class="result-meta">
            {{ activeJob.billing === 'per_use' ? $t("本次已扣费 ¥{p0}", { p0: activeJob.cost }) : $t("本次免费") }}
          </span>
        </div>
      </template>

      <template v-else-if="activeJob.status === 'failed'">
        <el-alert type="error" :closable="false" show-icon :title="activeJob.error || $t(&quot;超分失败&quot;)" />
      </template>
    </section>

    <!-- 历史 -->
    <section class="history" v-if="jobs.length">
      <div class="section-title">{{ $t("超清记录") }}</div>
      <div class="job-list">
        <div v-for="j in jobs" :key="j.id" class="job-row">
          <div class="job-name">
            <component :is="statusIcon(j.status)" :size="20" :class="'ic-' + j.status" />
            <span class="ellip">{{ j.filename || ($t("任务 #") + j.id) }}</span>
          </div>
          <span class="job-time">{{ fmtTime(j.created_at) }}</span>
          <el-tag size="small" :type="statusType(j.status)" effect="light">{{ statusLabel(j.status) }}</el-tag>
          <div class="job-actions">
            <el-button v-if="j.status === 'success'" text size="small" @click="saveResult(j)">
              <DownloadIcon :size="20" /> {{ $t("保存") }}
            </el-button>
            <el-button text size="small" class="del-btn" @click="deleteJob(j)" :title="$t(&quot;删除记录&quot;)">
              <Trash2 :size="20" />
            </el-button>
          </div>
        </div>
      </div>
      <div v-if="total > pageSize" class="pager">
        <el-pagination layout="prev, pager, next" background small
          :total="total" :page-size="pageSize" :current-page="page" @current-change="loadJobs" />
      </div>
    </section>

  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { open } from '@tauri-apps/plugin-dialog'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { Sparkles, Upload, Download as DownloadIcon, Loader,
  AlertCircle, CheckCircle2, XCircle, Clock, Trash2 } from '../icons/index.js'
import { api, statFile, putFileToUrl, downloadAbsoluteToFile, ApiError, pickerDir, openExternal } from '../api'
import { getSecret, hasSecret } from '../localKeys'
import { isOfficialMode, onKeyModeChanged } from '../keyMode'
import { useUser } from '../store'
import { openModelSettings, onKeysSaved } from '../uiBus'
import KeyModeBar from '../components/KeyModeBar.vue'

const user = useUser()
const modeBar = ref(null)
const official = ref(isOfficialMode())

const VIDEO_EXT = ['mp4', 'mov', 'm4v', 'mkv', 'avi', 'flv', 'ts', 'mpg', 'mpeg', 'mxf', 'webm']

const keyReady = ref(false)
const uploading = ref(false)
const starting = ref(false)
const activeJob = ref(null)
const jobs = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 8
const quota = ref(null)
let pollTimer = null

const busy = computed(() => uploading.value || starting.value ||
  (activeJob.value && (activeJob.value.status === 'running' || activeJob.value.status === 'pending')))
const busyLabel = computed(() => uploading.value ? translate("上传中…") : starting.value ? translate("启动中…") : translate("处理中…"))

// 附件存储额度（两模式统一：每日免费 N 次 + 超额 ¥/次）
const ossFree = computed(() => Number(quota.value?.oss?.free_daily ?? 50))
const ossRemaining = computed(() => Number(quota.value?.oss?.free_remaining ?? 0))
const ossPrice = computed(() => Number(quota.value?.oss?.price_per_use ?? 0.1))
const balanceStr = computed(() => Number(quota.value?.balance || 0).toFixed(2))

function loadKey() {
  official.value = isOfficialMode()
  keyReady.value = hasSecret('aliyun_ak') && hasSecret('aliyun_sk')
}

// CYOK 超分算力走用户自己的阿里云账号，首次需在阿里云开通「视频增强（videoenhan）」服务，
// 否则接口报 InvalidApi.NotPurchase(403)。这里引导用户用系统浏览器打开开通页。
const VIAPI_PURCHASE_URL = 'https://www.aliyun.com/'
function openViapiPurchase() {
  openExternal(VIAPI_PURCHASE_URL).catch(() => window.open(VIAPI_PURCHASE_URL, '_blank'))
}

async function loadQuota() {
  try { quota.value = await api.get('/api/video-upscale/quota') } catch (_) { /* 忽略 */ }
}
async function loadJobs(p = page.value) {
  try {
    const r = await api.get('/api/video-upscale/jobs', { limit: pageSize, offset: (p - 1) * pageSize })
    jobs.value = r.rows || []
    total.value = r.total || 0
    page.value = p
    // 当前页被删空且非第一页 → 回退一页
    if (!jobs.value.length && p > 1) return loadJobs(p - 1)
  } catch (_) { /* 忽略 */ }
}

async function deleteJob(j) {
  try {
    await ElMessageBox.confirm(translate("删除这条超清记录？（不影响已保存到本地的成片）"), translate("删除记录"),
      { confirmButtonText: translate("删除"), cancelButtonText: translate("取消"), type: 'warning' })
  } catch (_) { return }
  try {
    await api.del(`/api/video-upscale/jobs/${j.id}`)
    if (activeJob.value && activeJob.value.id === j.id) activeJob.value = null
    await loadJobs()
    ElMessage.success(translate("已删除"))
  } catch (e) { ElMessage.error(e.message || translate("删除失败")) }
}

async function promptSubscribe(msg) {
  try {
    await ElMessageBox.confirm(msg || translate("免费次数已用完，需充值或开通套餐后继续，现在去开通？"), translate("需要开通/充值"),
      { confirmButtonText: translate("去开通"), cancelButtonText: translate("取消"), type: 'warning' })
    user.openSubscribe('plans')
  } catch (_) { /* 用户取消 */ }
}

async function pickAndRun() {
  if (busy.value) return
  // CYOK 需已配阿里云 AK/SK（超分计算 SuperResolveVideo 用它签名）；代理模式无需（用平台 Key）
  if (!official.value && !keyReady.value) {
    ElMessage.warning(translate("CYOK 模式请先在「设置 · 模型设置」填写你的阿里云 AccessKey，或切换为代理模式"))
    openModelSettings()
    return
  }
  let picked
  try {
    picked = await open({ multiple: false, filters: [{ name: translate("视频"), extensions: VIDEO_EXT }], defaultPath: await pickerDir('video') })
  } catch (_) { return }
  if (!picked) return

  const filename = picked.split(/[\\/]/).pop() || 'video.mp4'
  uploading.value = true
  try {
    // 1) 本机大小预校验
    const size = await statFile(picked)
    const maxBytes = (quota.value?.max_mb || 1024) * 1024 * 1024
    if (size > maxBytes) {
      uploading.value = false
      return ElMessage.error(translate("文件 {p0}MB 超过上限（{p1}MB）", { p0: (size / 1024 / 1024).toFixed(0), p1: quota.value?.max_mb || 1024 }))
    }
    // 2) 向后端换取上海 OSS 预签名 PUT 直链，并建任务
    const pre = await api.post('/api/video-upscale/presign', { filename, size })
    // 3) 源视频直传 OSS（不经我方服务器，省带宽）
    const r = await putFileToUrl(pre.put_url, picked)
    if (!r || !r.ok) throw new Error(translate("源视频直传失败（HTTP {p0}）", { p0: r?.status || 0 }))
    uploading.value = false
    activeJob.value = { id: pre.id, filename, status: 'pending', stage: 'uploaded' }
    // 4) 启动超分（平台 Key，服务端计费）
    await startJob(pre.id)
    await loadJobs(1)
  } catch (e) {
    uploading.value = false
    if (e instanceof ApiError && e.status === 402) return promptSubscribe()
    ElMessage.error(e.message || translate("上传失败"))
  }
}

async function startJob(jobId) {
  starting.value = true
  try {
    let payload
    if (official.value) {
      // 代理模式：无需 AK/SK；先按视频时长向用户明示扣费金额并确认（服务端探测时长为准）
      const perSec = Number(quota.value?.proxy_price_per_sec || 0)
      const dur = activeJob.value?.duration || 0
      const est = dur ? Math.max(Math.ceil(perSec * dur * 100 - 1e-9) / 100, 0.5) : 0
      const bal = Number(quota.value?.balance || 0)
      const store = ossRemaining.value > 0
        ? translate("今日免费上传还剩 {p0} 次。", { p0: ossRemaining.value })
        : translate("今日免费上传已用完，附件另收 OSS 存储费 ¥{p0}/次。", { p0: ossPrice.value.toFixed(2) })
      const msg = (est
        ? translate("本视频约 {p0} 秒，预计扣算力费 ¥{p1}（¥{p2}/秒）。", { p0: Math.round(dur), p1: est.toFixed(2), p2: perSec })
        : translate("按视频时长 ¥{p0}/秒 实时扣算力费（成片后以服务端探测时长为准）。", { p0: perSec }))
        + store + translate("当前余额 ¥{p0}。", { p0: bal.toFixed(2) })
      try {
        await ElMessageBox.confirm(msg + translate("\n扣费明细见「个人中心 · 余额与账单」，任务失败自动退回。"),
          translate("视频超清 · 扣费确认"), { confirmButtonText: translate("确认扣费并开始"), cancelButtonText: translate("取消"), type: 'warning' })
      } catch (_) { starting.value = false; return }
      payload = { mode: 'official' }
    } else {
      const ak = await getSecret('aliyun_ak')
      const sk = await getSecret('aliyun_sk')
      if (!ak || !sk) {
        starting.value = false
        ElMessage.warning(translate("未找到阿里云 AccessKey，请在「设置 · 模型设置」配置，或切换为代理模式"))
        return openModelSettings()
      }
      // CYOK：超分计算走你自己的阿里云 AK/SK；仅附件 OSS 上传费在今日免费额度用完后按 ¥price/次收
      if (ossRemaining.value === 0 && ossPrice.value > 0) {
        try {
          await ElMessageBox.confirm(
            translate("今日免费上传次数已用完，本次将收附件 OSS 存储费 ¥{p0}（超分算力走你自己的阿里云账户）。当前余额 ¥{p1}。", { p0: ossPrice.value.toFixed(2), p1: balanceStr.value }),
            translate("附件存储费确认"), { confirmButtonText: translate("确认并开始"), cancelButtonText: translate("取消"), type: 'warning' })
        } catch (_) { starting.value = false; return }
      }
      payload = { mode: 'cyok', access_key_id: ak, access_key_secret: sk }
    }
    const r = await api.post(`/api/video-upscale/jobs/${jobId}/start`, payload)
    activeJob.value = { ...(activeJob.value || {}), id: jobId, status: r.status, stage: r.stage }
    poll(jobId)
  } catch (e) {
    if (e instanceof ApiError && e.status === 402) {
      starting.value = false
      return ElMessage.error(e.message || translate("余额不足，请到网页端「余额与账单」充值"))
    }
    ElMessage.error(e.message || translate("启动失败"))
  } finally {
    starting.value = false
    modeBar.value?.refresh()
  }
}

function stopPoll() { if (pollTimer) { clearTimeout(pollTimer); pollTimer = null } }
function poll(jobId) {
  stopPoll()
  const tick = async () => {
    try {
      const j = await api.get(`/api/video-upscale/jobs/${jobId}`)
      activeJob.value = j
      if (j.status === 'success' || j.status === 'failed') {
        if (j.status === 'success') ElMessage.success(translate("超清完成！"))
        else ElMessage.error(j.error || translate("超分失败"))
        await Promise.all([loadJobs(), loadQuota()])
        return
      }
    } catch (_) { /* 保持轮询 */ }
    pollTimer = setTimeout(tick, 2500)
  }
  pollTimer = setTimeout(tick, 1500)
}

async function saveResult(job) {
  if (!job.video_url) return
  const base = (job.filename || `upscale-${job.id}`).replace(/\.[^.]+$/, '')
  try {
    const dest = await downloadAbsoluteToFile(job.video_url, `${base}-1440P.mp4`)
    if (dest) ElMessage.success(translate("已保存到：") + dest)
  } catch (e) {
    ElMessage.error(translate("保存失败：") + (e.message || translate("成片链接可能已过期，请重新超清")))
  }
}

// ---------- 展示辅助 ----------
const STAGE_LABEL = {
  uploaded: "等待处理", uploading_oss: "上传到云端…", super_resolving: "AI 超分处理中…",
  transferring: "转存成片…", done: "完成",
}
function stageLabel(s) { return translate(STAGE_LABEL[s] || "处理中…") }
function stagePercent(s) { return { uploading_oss: 20, super_resolving: 65, transferring: 92, done: 100 }[s] || 8 }
const STATUS = {
  pending: { l: "待处理", t: 'info', i: Clock }, running: { l: "处理中", t: 'warning', i: Loader },
  success: { l: "已完成", t: 'success', i: CheckCircle2 }, failed: { l: "失败", t: 'danger', i: XCircle },
}
function statusLabel(s) { return translate((STATUS[s] || {}).l || s) }
function statusType(s) { return (STATUS[s] || {}).t || 'info' }
function statusIcon(s) { return (STATUS[s] || {}).i || Clock }
function fmtTime(s) { return (s || '').replace('T', ' ').slice(0, 16) }

let offKeysSaved = null
let offKeyMode = null
function onModeChange() { loadKey(); loadQuota() }
onMounted(() => { loadKey(); loadQuota(); loadJobs(); offKeysSaved = onKeysSaved(loadKey); offKeyMode = onKeyModeChanged(onModeChange) })
onBeforeUnmount(() => { stopPoll(); offKeysSaved?.(); offKeyMode?.() })
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 920px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; }

.quota {
  display: flex; align-items: center; justify-content: space-between; gap: var(--space-md);
  padding: 12px var(--space-lg); margin-bottom: var(--space-lg);
  background: linear-gradient(135deg, #f5f0ff 0%, #eff4ff 100%);
  border: 1px solid var(--color-border-secondary); border-radius: var(--radius-lg);
}
.quota-main { display: flex; align-items: center; gap: 8px; font-size: var(--font-meta); color: var(--color-text-secondary); }
.quota-main b { color: #7c3aed; font-variant-numeric: tabular-nums; }
.quota-icon { color: #9333ea; }
.quota-sub { color: var(--color-text-tertiary); font-size: var(--font-meta); margin-left: 6px; }

.cyok-alert { margin-bottom: var(--space-lg); }
.cyok-alert-body { font-size: var(--font-meta); line-height: 1.7; margin-top: 2px; }
.cyok-link { color: var(--color-text-brand); cursor: pointer; font-weight: 600; margin-left: 4px; white-space: nowrap; }

.uploader {
  background: var(--color-fill-white); border: 1px dashed var(--color-border-primary);
  border-radius: var(--radius-lg); padding: var(--space-2xl); margin-bottom: var(--space-lg);
}
.up-inner { display: flex; flex-direction: column; align-items: center; text-align: center; gap: var(--space-sm); }
.up-icon {
  width: 56px; height: 56px; border-radius: var(--radius-lg); margin-bottom: var(--space-xs);
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #a855f7, #7c3aed); color: #fff; box-shadow: var(--grad-shadow);
}
.up-title { font-size:var(--font-card-title); font-weight: 600; color: var(--color-text-primary); }
.up-desc { font-size: var(--font-body); color: var(--color-text-tertiary); max-width: 560px; line-height: 1.7; margin-bottom: var(--space-sm);  font-weight: 400;}
.up-warn { font-size: var(--font-meta); color: var(--color-warning-normal); display: flex; align-items: center; gap: 4px; margin-top: 4px; }
.up-warn a { color: var(--color-text-brand); cursor: pointer; font-weight: 600; }

.card {
  background: var(--color-fill-white); border: 1px solid var(--color-border-secondary);
  border-radius: var(--radius-lg); padding: var(--space-lg); margin-bottom: var(--space-lg);
  box-shadow: var(--shadow-bottom);
}
.card-head { display: flex; align-items: center; gap: var(--space-sm); margin-bottom: var(--space-md); }
.card-title { font-size: var(--font-body); font-weight: 600; color: var(--color-text-primary); }
.stage-text { display: flex; align-items: center; gap: 6px; font-size: var(--font-meta); color: var(--color-text-secondary); margin-top: 10px; }
.result-video { width: 100%; max-height: 420px; border-radius: var(--radius-m); background: #000; margin-bottom: var(--space-md); }
.result-actions { display: flex; align-items: center; gap: var(--space-md); }
.result-meta { font-size: var(--font-meta); color: var(--color-text-tertiary); }

.section-title { font-size:var(--font-section-title); font-weight:700; color: var(--color-text-primary); margin-bottom: var(--space-md); }
.job-list { display: flex; flex-direction: column; gap: 2px; }
.job-row {
  display: flex; align-items: center; gap: var(--space-md);
  padding: 10px var(--space-md); border-radius: var(--radius-m);
  background: var(--color-fill-white); border: 1px solid var(--color-border-secondary);
}
.job-name { display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; font-size: var(--font-meta); color: var(--color-text-primary); }
.ellip { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.job-time { font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.job-actions { display: flex; align-items: center; gap: 2px; min-width: 96px; justify-content: flex-end; }
.del-btn { color: var(--color-text-tertiary); }
.del-btn:hover { color: var(--color-error-normal); }
.pager { display: flex; justify-content: center; margin-top: var(--space-md); }
.ic-success { color: var(--color-success-normal); }
.ic-failed { color: var(--color-error-normal); }
.ic-running, .ic-pending { color: var(--color-text-tertiary); }

.spin { animation: up-spin .9s linear infinite; }
@keyframes up-spin { to { transform: rotate(360deg); } }
</style>
