<script setup>
// 视频超清（720P→1440P 超分）· 纯代理模式：选视频 → 直传上海 OSS → 服务端超分 → 成片下载。
// 仅 official（代理）模式，页面不出现 CYOK / 阿里云 AK/SK / 模式切换。地基复用 api / mediaIo / WalletBar。
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from '../../i18n/messages.js'
import {
  MonitorPlay, Upload, Download, Sparkles, Trash2,
  CheckCircle2, XCircle, Loader, Clock,
} from '../../icons/index.js'
import api, { apiErr } from '../../api'
import { pickFile, downloadUrl } from '../../mediaIo'
import RechargeDialog from '../../components/RechargeDialog.vue'
import WsLayout from '../../components/workspace/WsLayout.vue'
import HowToDemo from '../../components/workspace/HowToDemo.vue'

const rechargeVisible = ref(false)

const quota = ref(null)          // GET /quota
const loadingQuota = ref(true)

const file = ref(null)           // 选中的本地 File
const uploadPct = ref(0)         // 直传进度 0-100

const job = ref(null)            // 当前任务视图
const busy = ref(false)          // 全流程忙（禁用主按钮）
let pollTimer = null

const history = ref([])
const loadingHistory = ref(false)

// 能力可用：viapi 可用 + 代理开关开
const available = computed(() =>
  !!(quota.value && quota.value.enabled && quota.value.proxy_enabled))
const maxMb = computed(() => (quota.value && quota.value.max_mb) || 0)
const pricePerSec = computed(() => (quota.value && quota.value.proxy_price_per_sec) || 0)
const balance = computed(() => (quota.value && quota.value.balance) || 0)
const ossFreeRemaining = computed(() => (quota.value && quota.value.oss && quota.value.oss.free_remaining) || 0)
const ossFreeDaily = computed(() => (quota.value && quota.value.oss && quota.value.oss.free_daily) || 0)
const freeRemaining = computed(() => (quota.value && quota.value.free_remaining) || 0)

// 当前流程阶段（本地上传阶段 + 服务端 stage）
const STAGE_LABEL = {
  uploaded: '待处理',
  uploading_oss: '上传中',
  super_resolving: '超分中',
  transferring: '转存中',
  done: '已完成',
}
const stageText = computed(() => {
  if (!job.value) return ''
  return STAGE_LABEL[job.value.stage] || job.value.stage || ''
})
const isRunning = computed(() =>
  !!(job.value && (job.value.status === 'running' || job.value.status === 'pending')))
const succeeded = computed(() => !!(job.value && job.value.status === 'success'))

const canStart = computed(() =>
  available.value && !!file.value && !busy.value && !isRunning.value)

function fmtSize(n) {
  if (!n) return '0 B'
  const u = ['B', 'KB', 'MB', 'GB']
  let i = 0, v = Number(n)
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++ }
  return v.toFixed(v >= 10 || i === 0 ? 0 : 1) + ' ' + u[i]
}
function fmtTime(t) {
  if (!t) return ''
  return String(t).replace('T', ' ').slice(0, 16)
}

async function loadQuota() {
  loadingQuota.value = true
  try {
    const { data } = await api.get('/api/video-upscale/quota')
    quota.value = data
  } catch (e) {
    ElMessage.error(apiErr(e, '加载额度失败'))
  } finally {
    loadingQuota.value = false
  }
}

async function loadHistory() {
  loadingHistory.value = true
  try {
    const { data } = await api.get('/api/video-upscale/jobs', { params: { limit: 10, offset: 0 } })
    history.value = data.rows || []
  } catch (_) {
  } finally {
    loadingHistory.value = false
  }
}

function pickVideo() {
  pickFile('video/*').then((f) => {
    if (!f) return
    if (maxMb.value && f.size > maxMb.value * 1024 * 1024) {
      ElMessage.warning(`视频超过大小上限（${maxMb.value}MB），请压缩后重试`)
      return
    }
    file.value = f
    job.value = null
    uploadPct.value = 0
  })
}

// 浏览器直传 OSS：签名不含 Content-Type，PUT 绝不能带 Content-Type header。
// 用 XHR send(ArrayBuffer) 避免自动带 Content-Type，进度绑到 xhr.upload.onprogress。
function putToOss(putUrl, buf) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', putUrl)
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) uploadPct.value = Math.round((e.loaded / e.total) * 100)
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) { uploadPct.value = 100; resolve() }
      else reject(new Error(`上传失败（HTTP ${xhr.status}）`))
    }
    xhr.onerror = () => reject(new Error('上传网络错误，请重试'))
    xhr.send(buf)   // 传 ArrayBuffer，不会自动设置 Content-Type
  })
}

async function onStart() {
  if (!canStart.value) return
  const price = Number(pricePerSec.value).toFixed(2)
  try {
    await ElMessageBox.confirm(
      `视频超清将超分到 <b>1440P</b>，按视频时长计费约 <b>¥${price}/秒</b> + 附件存储费。<br/>确认开始？`,
      '开始超清',
      { dangerouslyUseHTMLString: true, confirmButtonText: '确认开始', cancelButtonText: '取消', type: 'warning' },
    )
  } catch (_) { return }

  busy.value = true
  uploadPct.value = 0
  job.value = null
  const f = file.value
  try {
    // a. 签发直传链接 + 建任务
    const { data: pre } = await api.post('/api/video-upscale/presign', { filename: f.name, size: f.size })
    const jobId = pre.id
    // b. 读为 ArrayBuffer 后 XHR 直传（关键：不带 Content-Type）
    const buf = await f.arrayBuffer()
    await putToOss(pre.put_url, buf)
    // c. 启动超分（代理模式）
    await api.post(`/api/video-upscale/jobs/${jobId}/start`, { mode: 'official' })
    job.value = { id: jobId, filename: f.name, status: 'running', stage: 'uploading_oss' }
    // d. 轮询
    startPoll(jobId)
  } catch (e) {
    busy.value = false
    if (e && e.response && e.response.status === 402) {
      ElMessage.warning('余额不足，请充值后再试')
      rechargeVisible.value = true
      return
    }
    ElMessage.error(apiErr(e, '超清任务提交失败'))
  }
}

function startPoll(jobId) {
  stopPoll()
  pollTimer = setInterval(async () => {
    try {
      const { data } = await api.get(`/api/video-upscale/jobs/${jobId}`)
      job.value = data
      if (data.status === 'success') {
        stopPoll(); busy.value = false
        ElMessage.success('超清完成')
        await onDone()
      } else if (data.status === 'failed') {
        stopPoll(); busy.value = false
        ElMessage.error(data.error || '超清失败')
        await onDone()
      }
    } catch (_) {
      // 单次轮询失败忽略，等下一轮
    }
  }, 4000)
}
function stopPoll() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

async function onDone() {
  await Promise.all([loadQuota(), loadHistory()])
}

function download(row) {
  if (row && row.video_url) downloadUrl(row.video_url, (row.filename || '视频超清') + '_1440P.mp4')
}

async function removeJob(row) {
  try {
    await ElMessageBox.confirm(
      `确认删除「${row.filename || '该任务'}」？删除后不可恢复。`,
      '删除任务',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch (_) { return }
  try {
    await api.delete(`/api/video-upscale/jobs/${row.id}`)
    ElMessage.success('已删除')
    if (job.value && job.value.id === row.id) job.value = null
    await loadHistory()
  } catch (e) {
    ElMessage.error(apiErr(e, '删除失败'))
  }
}

const statusTag = (s) => ({ success: 'success', failed: 'danger', running: 'info', pending: 'info' }[s] || 'info')
const statusLabel = (s) => ({ success: '已完成', failed: '失败', running: '处理中', pending: '排队' }[s] || s)
const statusIcon = (s) => ({ success: CheckCircle2, failed: XCircle, running: Loader, pending: Clock }[s] || Clock)

onMounted(() => { loadQuota(); loadHistory() })
onBeforeUnmount(stopPoll)
</script>

<template>
  <div class="vu" style="height:100%">
  <WsLayout canvas-label="超清结果与历史">
    <el-alert v-if="!loadingQuota && !available" type="warning" :closable="false" show-icon
      :title="$t(&quot;视频超清暂不可用&quot;)" :description="$t(&quot;超分服务未开启或代理模式未开放，请稍后再试或联系客服。&quot;)" />

    <!-- 主卡片：模式说明 + 源视频 -->
    <div class="ws-card">
      <div class="ws-mode">
        <span class="vtile vt-amber ws-mode-ic"><MonitorPlay :size="26" weight="fill" /></span>
        <div><h2>{{ $t("视频超清") }}</h2><p>{{ $t("将 720P 视频超分到 1440P，画面更清晰锐利；超清将超分到 1440P，按视频时长计费（约 ¥") }}{{ $t(Number(pricePerSec).toFixed(2)) }}{{ $t("/秒）+ 附件存储费。") }}</p></div>
      </div>

      <button type="button" class="ws-upload" :disabled="!available || busy" @click="pickVideo">
        <span class="ws-upload-ic"><Upload :size="20" /></span>
        <span><b>{{ $t(file ? '重新选择视频' : '选择源视频') }}</b><em>{{ file ? file.name + ' · ' + fmtSize(file.size) : $t("支持常见视频格式，不超过 ") + maxMb + 'MB' }}</em></span>
      </button>

      <div v-if="busy && uploadPct > 0 && uploadPct < 100 && (!job || job.stage === 'uploading_oss')">
        <el-progress :percentage="uploadPct" :stroke-width="10" :aria-label="$t(&quot;上传进度&quot;)" />
      </div>
    </div>

    <!-- 额度卡：一行一项 -->
    <div v-if="available" class="ws-card ws-rows">
      <div class="ws-row">
        <label>{{ $t("每日免费存储") }}</label>
        <div class="ws-ctl"><span class="vu-val">{{ $t("剩 ") }}{{ $t(ossFreeRemaining) }} / {{ $t(ossFreeDaily) }}{{ $t(" 次") }}</span></div>
      </div>
      <div class="ws-row">
        <label>{{ $t("超分算力单价") }}</label>
        <div class="ws-ctl"><span class="vu-val">¥{{ $t(Number(pricePerSec).toFixed(2)) }}{{ $t(" / 秒") }}</span></div>
      </div>
      <div class="ws-row">
        <label>{{ $t("免费超清次数") }}</label>
        <div class="ws-ctl"><span class="vu-val">{{ $t("剩 ") }}{{ $t(freeRemaining) }}{{ $t(" 次") }}</span></div>
      </div>
      <div class="ws-row">
        <label>{{ $t("账户余额") }}</label>
        <div class="ws-ctl"><span class="vu-val">¥{{ $t(Number(balance).toFixed(2)) }}</span></div>
      </div>
    </div>

    <template #action>
      <el-button type="primary" class="ws-run" :loading="busy" :disabled="!canStart" @click="onStart">
        <Sparkles :size="18" style="margin-right:6px" />{{ $t(busy ? (stageText || '处理中…') : '开始超清') }}
      </el-button>
      <div class="ws-run-meta">
        <span>{{ $t("余额 ") }}<b>¥{{ $t(Number(balance).toFixed(2)) }}</b>{{ $t(" · 按视频时长计费，开始前确认") }}</span>
        <a @click="rechargeVisible = true">{{ $t("充值") }}</a>
      </div>
    </template>

    <template #canvas>
      <div class="ws-canvas-in">
        <div class="ws-stage">
          <template v-if="succeeded && job.video_url">
            <div class="ws-result">
              <video :src="job.video_url" controls />
              <div class="ws-result-actions">
                <el-button type="primary" @click="download(job)">
                  <Download :size="16" style="margin-right:6px" />{{ $t("下载 1440P ") }}</el-button>
                <span v-if="job.cost" class="vu-cost">{{ $t("本次算力费 ¥") }}{{ $t(Number(job.cost).toFixed(2)) }}</span>
              </div>
            </div>
          </template>
          <div v-else-if="isRunning" class="ws-working" role="status">
            <div class="ws-breath" aria-hidden="true" />
            <b>{{ $t(stageText || '处理中…') }}</b>
            <span>{{ $t("超清通常需要几分钟，可以先离开本页，任务会继续处理") }}</span>
          </div>
          <div v-else-if="job && job.status === 'failed'" class="ws-working" role="alert">
            <XCircle :size="36" />
            <b>{{ $t(job.error || '超清失败') }}</b>
          </div>
          <HowToDemo v-else :title="$t(&quot;如何使用视频超清&quot;)" input="video" output="video"
            action-label="开始超清" progress-label="超清处理中" result-label="超清视频显示在这里"
            :steps="[
              { title: '选择源视频', desc: '支持常见视频格式，不超过大小上限' },
              { title: '确认计费开始', desc: '超分到 1440P，按视频时长计费' },
              { title: '下载成片', desc: '完成后在右侧预览并下载 1440P' }]" />
        </div>

        <div class="ws-history">
          <h3>{{ $t("历史任务") }}</h3>
          <p v-if="loadingHistory" class="vu-hint">{{ $t("加载中…") }}</p>
          <p v-else-if="!history.length" class="vu-hint">{{ $t("暂无记录") }}</p>
          <div v-else class="ws-history-list">
            <div v-for="r in history" :key="r.id" class="ws-history-item vu-hist-item" :class="{ 'is-on': job && job.id === r.id }">
              <b>{{ $t(r.filename || '视频超清') }}</b>
              <span>
                <el-tag size="small" :type="statusTag(r.status)" effect="light">
                  <component :is="statusIcon(r.status)" :size="12" class="vu-tag-ic" />{{ $t(statusLabel(r.status)) }}
                </el-tag>
                {{ $t(fmtTime(r.created_at)) }}
              </span>
              <span class="vu-hist-ops">
                <el-button v-if="r.status === 'success' && r.video_url" link size="small" :aria-label="$t(&quot;下载&quot;)" @click="download(r)">
                  <Download :size="14" />
                </el-button>
                <el-button link size="small" :aria-label="$t(&quot;删除&quot;)" @click="removeJob(r)">
                  <Trash2 :size="14" />
                </el-button>
              </span>
            </div>
          </div>
        </div>
      </div>
    </template>
  </WsLayout>

  <RechargeDialog v-model="rechargeVisible" @paid="onDone" />
  </div>
</template>


<style scoped>
.vu { height: 100%; }
.vu .vu-val { font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.vu .vu-cost { font-size: var(--font-size-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; align-self: center; }
.vu .vu-hint { margin: 0 0 10px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.vu .vu-hist-item { gap: 8px; }
.vu .vu-tag-ic { vertical-align: -2px; margin-right: 3px; }
.vu .vu-hist-ops { display: flex; align-items: center; justify-content: flex-end; gap: 2px; }
.vu .is-on { border-color: rgba(199, 210, 254, .55) !important; background: rgba(199, 210, 254, .07) !important; }
</style>

