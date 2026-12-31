<script setup>
/**
 * 聚合页：链接下载与视频转文本（自动识别平台 + 批量），与桌面端「视频下载与转文本」口径一致。
 *   mode=download → 「批量视频下载」：会员下载权益与每日免费额度。
 *   mode=text     → 文本解析页：上传自己的视频或粘贴链接提取文案（会员功能；只出文案、不下载视频）。
 */
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from '../i18n/messages.js'
import {
  Link2, ClipboardCheck, Download, DownloadCloud, FileText, Copy, CircleCheck, CircleX,
  Loader, Clock, Play, Lock, Info, Upload, X, ScanText,
} from '../icons/index.js'
import api, { apiErr } from '../api'
import { useUser } from '../store'
import PlanDialog from '../components/PlanDialog.vue'
import RechargeDialog from '../components/RechargeDialog.vue'
import WsLayout from '../components/workspace/WsLayout.vue'
import HowToDemo from '../components/workspace/HowToDemo.vue'
import { asr as proxyAsr } from '../proxyClient'
import { confirmProxyCost } from '../proxyCost'
import { uploadEphemeral } from '../mediaIo'
import { parseDownloadInputs } from '../shared/download-links.mjs'
import DownloadPlatforms from '../components/DownloadPlatforms.vue'
import { useVerifiedSvip } from '../shared/useVerifiedSvip.mjs'

const route = useRoute()
const store = useUser()
const { allowed: isSvip, refresh: refreshSvip } = useVerifiedSvip(store)

const mode = computed(() => (route.meta && route.meta.mode) || 'download')
const isDownload = computed(() => mode.value === 'download')
const channelsAllowed = computed(() => isDownload.value && isSvip.value)
const inputOptions = computed(() => ({ channels: channelsAllowed.value }))

// 普通平台沿用现有会员下载和文本解析权限。
const allowed = computed(() => (isDownload.value ? store.canDownload : store.canParse))
const planVisible = ref(false)

const MAX_BATCH = 20
const url = ref('')
const inputError = ref('')
const parsedInputs = computed(() => parseDownloadInputs(url.value, inputOptions.value))
const validCount = computed(() => parsedInputs.value.filter(item => item.platform && !item.error).length)
watch(url, () => { inputError.value = '' })

// 下载：当日免费额度
const quota = ref(null)          // { free_daily, used, free_remaining, price_per_use }
async function loadQuota() {
  if (!isDownload.value || !allowed.value) return
  try { quota.value = (await api.get('/api/oss-quota')).data } catch (e) {}
}

const ttlHours = computed(() => (store.config && store.config.result_ttl_hours) || 24)

const pageTitle = computed(() => (isDownload.value ? '链接下载' : '文本解析'))
const pageDesc = computed(() => (isDownload.value
  ? '粘贴分享链接或整段分享文案，自动识别平台，可混合多个平台，一次最多 20 条。'
  : '上传你自己的视频，由大模型提取口播文案（推荐）；或粘贴链接直提。只出文案、可复制使用。'))

const placeholder = computed(() => (isDownload.value
  ? '粘贴上方支持平台的分享链接，也可直接粘贴整段分享文案'
  : '每行一个分享链接，提取其口播文案（可多行批量）'))

onMounted(loadQuota)
onUnmounted(() => stopPoll())

function parseLinks(text) {
  const inputs = parseDownloadInputs(text, inputOptions.value)
  inputError.value = ''
  if (!inputs.length) { inputError.value = '请先粘贴分享链接或分享文案。'; return [] }
  if (inputs.length > MAX_BATCH) { inputError.value = `一次最多处理 ${MAX_BATCH} 条，请分批提交。当前识别到 ${inputs.length} 条。`; return [] }
  return inputs.map(item => ({ ...item, url: item.url || item.source, error: item.platform && !item.error ? '' : '暂不支持这个链接，请使用上方支持平台的分享链接。' }))
}
async function pasteFromClipboard() {
  try {
    const text = await navigator.clipboard.readText()
    if (text) { url.value = url.value.trim() ? url.value.replace(/\s*$/, '') + '\n' + text : text; ElMessage.success('已粘贴剪贴板内容') }
    else ElMessage.info('剪贴板为空')
  } catch (e) { ElMessage.warning('浏览器未授权读取剪贴板，请手动粘贴') }
}
function dl(link) { return link + '?token=' + encodeURIComponent(localStorage.getItem('tk') || '') }

// ============ 下载（批量） ============
const results = ref([])
const loading = ref(false)
let downloadEpoch = 0
const downloadOwner = () => JSON.stringify([store.me?.id, localStorage.getItem('tk'), location.origin])
function clearDownloadContext() { downloadEpoch++; results.value = []; loading.value = false; clearTextContext() }
watch([() => store.me?.id, () => store.meSession?.token], clearDownloadContext, { flush: 'sync' })
watch(channelsAllowed, allowed => { if (!allowed) clearDownloadContext() }, { flush: 'sync' })
onUnmounted(clearDownloadContext)
const dlSuccess = computed(() => results.value.filter((r) => r.status === 'success').length)
const dlFail = computed(() => results.value.filter((r) => r.status === 'failed').length)

async function run() {
  if (loading.value) return
  if (!allowed.value) { planVisible.value = true; return }
  const links = parseLinks(url.value)
  if (!links.length) return
  const ticket = ++downloadEpoch, owner = downloadOwner()
  const current = () => ticket === downloadEpoch && owner === downloadOwner()
  loading.value = true
  results.value = links.map(item => ({ ...item, status: item.error ? 'failed' : 'pending' }))
  for (const item of results.value) {
    if (!current()) return
    if (!allowed.value) { item.status = 'failed'; item.error = '下载权益已变化，请刷新账号后重试。'; continue }
    if (item.error) continue
    item.status = 'running'
    try {
      const isPrivate = item.platform === 'video-download'
      if (isPrivate && !(await refreshSvip())) throw Error('该功能当前不可用，请刷新账号')
      if (!current()) return
      const { data } = await api.post(isPrivate ? '/api/export/video-download' : '/api/export/auto', { url: item.url })
      if (!current()) return
      if (isPrivate && !channelsAllowed.value) continue
      if (!allowed.value) { item.status = 'failed'; item.error = '下载权益已变化，请刷新账号后重试。'; continue }
      item.data = { ...data, dl: isPrivate ? dl(data.download) : (data.archived_url || dl(data.download)) }
      item.status = 'success'
    } catch (e) {
      if (!current()) return
      const st = e.response && e.response.status
      item.error = apiErr(e, st === 402 ? '余额不足（免费额度已用完）' : (st === 403 ? '需开通下载权益' : '导出失败'))
      item.status = 'failed'
      if (st === 403) { planVisible.value = true; break }
    }
  }
  for (const item of results.value) if (item.status === 'pending') { item.status = 'failed'; item.error = '本次未处理，请确认权益后重新提交。' }
  store.loadMe().catch(() => {}); loadQuota()
  loading.value = false
  if (dlSuccess.value) ElMessage.success(`解析完成，可逐条下载：成功 ${dlSuccess.value} 条${dlFail.value ? `，失败 ${dlFail.value} 条` : ''}`)
  else if (dlFail.value) ElMessage.error(`解析失败 ${dlFail.value} 条`)
}
async function copyLink(item) {
  try { await navigator.clipboard.writeText(item.data.dl); ElMessage.success('直链已复制') }
  catch (e) { ElMessage.warning('复制失败，请手动选择链接') }
}

// ============ 视频转文本（批量） ============
// 识别方式：free=服务端 whisper（免费、较慢）；proxy=平台代理 fun-asr（按时长扣费、更快更准）。
const tier = ref('free')
const rechargeVisible = ref(false)
// 输入方式：upload=自己上传视频；link=粘贴链接由服务器解析。两者同属会员(VIP)功能——整页已按 canParse 门禁，无需在此二次强调。
const inputMethod = ref('upload')
const files = ref([])                              // 上传模式选中的视频文件
const extractItems = ref([])
const extracting = ref(false)
const timers = new Map()
const exSuccess = computed(() => extractItems.value.filter((r) => r.status === 'success').length)
const exFail = computed(() => extractItems.value.filter((r) => r.status === 'failed').length)
const hasText = computed(() => extractItems.value.some((r) => r.transcript))

function stopPoll() { for (const t of timers.values()) clearTimeout(t); timers.clear() }
// 换账号 / 失去权限 / 离开页面：丢弃旧结果并让进行中的转文本循环停手（尤其别再发起代理扣费）
let textEpoch = 0
function clearTextContext() { textEpoch++; stopPoll(); extractItems.value = []; extracting.value = false }
// 中途停下（未开通 / 余额不足）时，把没轮到的条目标成失败，别让转圈一直挂着
function failUnprocessed() {
  for (const it of extractItems.value) {
    if (it.status === 'pending' || (it.status === 'running' && !it.jobId)) { it.status = 'failed'; it.error = '本次未处理，请确认权益或余额后重新提交。' }
  }
}
async function extract() {
  if (!store.canParse || extracting.value) return
  const links = parseLinks(url.value)
  if (!links.length) return
  extracting.value = true; stopPoll()
  extractItems.value = links.map(item => ({ ...item, status: item.error ? 'failed' : 'pending', transcript: '' }))
  const ticket = textEpoch
  let launched = 0
  for (const item of extractItems.value) {
    if (ticket !== textEpoch) return
    if (item.error) continue
    try {
      const { data } = await api.post('/api/video-rewrite/transcribe-link', { url: item.url, platform: item.platform })
      item.jobId = data.job_id; item.status = 'running'; poll(item); launched++
    } catch (e) {
      const st = e.response && e.response.status
      item.error = apiErr(e, st === 503 ? '服务器未启用提取文本'
        : (st === 403 ? '视频转文本为会员功能，请先开通会员' : '提取失败'))
      item.status = 'failed'
      if (st === 403) { planVisible.value = true; break }
    }
  }
  if (ticket !== textEpoch) return
  failUnprocessed()
  if (!launched) { extracting.value = false } else checkDone()
}
function poll(item) {
  const tick = async () => {
    try {
      const { data } = await api.get('/api/video-rewrite/jobs/' + item.jobId)
      if (data.transcript) item.transcript = data.transcript
      if (data.status === 'success' || data.status === 'failed') {
        item.status = data.status
        if (data.status === 'failed') item.error = data.error || '未识别到文本（可能无人声）'
        else if (!data.transcript) { item.status = 'failed'; item.error = '没有识别到文本（可能无人声）' }
        timers.delete(item.jobId); checkDone(); return
      }
    } catch (_) { /* keep polling */ }
    timers.set(item.jobId, setTimeout(tick, 1500))
  }
  timers.set(item.jobId, setTimeout(tick, 1200))
}
function checkDone() {
  if (extractItems.value.every((it) => it.status === 'success' || it.status === 'failed')) {
    extracting.value = false
    if (exSuccess.value) ElMessage.success(`提取完成：${exSuccess.value} 条${exFail.value ? `，失败 ${exFail.value} 条` : ''}`)
    else ElMessage.error(`提取失败 ${exFail.value} 条`)
  }
}

// 高速代理档：每条链接 取公网直链 → 平台 fun-asr 同步识别（按时长实时扣费，无需轮询）。
async function proxyExtract() {
  if (!store.canParse || extracting.value) return
  const links = parseLinks(url.value)
  if (!links.length) return
  const count = links.filter(item => !item.error).length
  if (!count) { extractItems.value = links.map(item => ({ ...item, status: 'failed', transcript: '' })); return }
  try {
    await confirmProxyCost({ kind: 'asr', count }, { onRecharge: () => { rechargeVisible.value = true } })
  } catch (e) {
    if (e === 'cancel' || e === 'recharge') return
    ElMessage.error((e && e.message) || '暂时无法使用'); return
  }
  extracting.value = true; stopPoll()
  extractItems.value = links.map(item => ({ ...item, status: item.error ? 'failed' : 'pending', transcript: '' }))
  const ticket = textEpoch
  for (const item of extractItems.value) {
    if (ticket !== textEpoch) return
    if (item.error) continue
    item.status = 'running'
    try {
      const { data: ep } = await api.post('/api/video-rewrite/transcribe-link/ephemeral-url',
        { url: item.url, platform: item.platform })
      const r = await proxyAsr({ file_url: ep.url, model: 'fun-asr', note: '视频转文案' })
      item.transcript = r.text || ''
      item.status = r.text ? 'success' : 'failed'
      if (!r.text) item.error = '未识别到文本（可能无人声）'
    } catch (e) {
      const st = e.response && e.response.status
      item.status = 'failed'
      item.error = apiErr(e, st === 402 ? '余额不足' : '提取失败')
      if (st === 402) { rechargeVisible.value = true; break }
    }
  }
  if (ticket !== textEpoch) return
  failUnprocessed()
  store.loadMe()
  extracting.value = false
  if (exSuccess.value) ElMessage.success(`提取完成：${exSuccess.value} 条${exFail.value ? `，失败 ${exFail.value} 条` : ''}`)
  else ElMessage.error(`提取失败 ${exFail.value} 条`)
}
// ============ 上传视频提取文案（安全合规，不采集） ============
const MAX_UPLOAD = 10
function pickFiles() {
  const input = document.createElement('input')
  input.type = 'file'; input.accept = 'video/*'; input.multiple = true
  input.onchange = () => { files.value = Array.from(input.files || []).slice(0, MAX_UPLOAD) }
  input.click()
}
function removeFile(i) { files.value.splice(i, 1) }

async function extractUpload() {
  if (!files.value.length) { ElMessage.warning('请先选择要解析的视频文件'); return }
  if (tier.value === 'proxy') {
    try {
      await confirmProxyCost({ kind: 'asr', count: files.value.length }, { onRecharge: () => { rechargeVisible.value = true } })
    } catch (e) {
      if (e === 'cancel' || e === 'recharge') return
      ElMessage.error((e && e.message) || '暂时无法使用'); return
    }
  }
  extracting.value = true; stopPoll()
  extractItems.value = files.value.map((f) => ({ url: f.name, status: 'running', transcript: '' }))
  const ticket = textEpoch
  if (tier.value === 'free') {
    let launched = 0
    for (let i = 0; i < files.value.length; i++) {
      if (ticket !== textEpoch) return
      const item = extractItems.value[i]
      try {
        const form = new FormData(); form.append('file', files.value[i])
        const { data } = await api.post('/api/video-rewrite/transcribe-upload', form,
          { headers: { 'Content-Type': 'multipart/form-data' } })
        item.jobId = data.job_id; item.status = 'running'; poll(item); launched++
      } catch (e) {
        const st = e.response && e.response.status
        item.status = 'failed'
        item.error = apiErr(e, st === 403 ? '文本解析为会员功能，请先开通会员' : '解析失败')
        if (st === 403) { planVisible.value = true; break }
      }
    }
    if (ticket !== textEpoch) return
    failUnprocessed()
    if (!launched) extracting.value = false
  } else {
    for (let i = 0; i < files.value.length; i++) {
      if (ticket !== textEpoch) return
      const item = extractItems.value[i]
      try {
        const up = await uploadEphemeral(files.value[i], { maxMb: 500 })
        const r = await proxyAsr({ file_url: up.url, model: 'fun-asr', note: '文本解析·上传' })
        item.transcript = r.text || ''
        item.status = r.text ? 'success' : 'failed'
        if (!r.text) item.error = '未识别到文本（可能无人声）'
      } catch (e) {
        const st = e.response && e.response.status
        item.status = 'failed'
        item.error = apiErr(e, st === 402 ? '余额不足' : '解析失败')
        if (st === 402) { rechargeVisible.value = true; break }
      }
    }
    if (ticket !== textEpoch) return
    failUnprocessed()
    extracting.value = false
    store.loadMe()
    if (exSuccess.value) ElMessage.success(`解析完成：${exSuccess.value} 条${exFail.value ? `，失败 ${exFail.value} 条` : ''}`)
    else ElMessage.error(`解析失败 ${exFail.value} 条`)
  }
}

// 文本解析页「提取」按钮总调度：上传视频 / 粘贴链接 × 免费（服务端转写）/ 高速代理（按时长计费）。
function doExtract() {
  if (inputMethod.value === 'upload') return extractUpload()
  if (!store.canParse) { planVisible.value = true; return }
  return tier.value === 'proxy' ? proxyExtract() : extract()
}

async function copyOne(item) {
  try { await navigator.clipboard.writeText(item.transcript); ElMessage.success('文案已复制') }
  catch (e) { ElMessage.warning('复制失败，请手动选择文本') }
}
async function copyAll() {
  const txt = extractItems.value.filter((it) => it.transcript)
    .map((it, i) => `【${i + 1}】${it.url}\n${it.transcript}`).join('\n\n')
  if (!txt) { ElMessage.info('还没有可复制的文案'); return }
  try { await navigator.clipboard.writeText(txt); ElMessage.success('已复制全部文案') }
  catch (e) { ElMessage.warning('复制失败，请手动选择文本') }
}

</script>

<template>
  <div class="hub" style="height:100%">
  <WsLayout :canvas-label="isDownload ? '下载结果' : '提取的文案'">
    <!-- 未开通：锁定态引导开通 -->
    <el-card v-if="!allowed" class="locked" shadow="never">
      <div class="lk-icon"><Lock :size="22" /></div>
      <div class="lk-body">
        <div class="lk-title">{{ $t(isDownload ? '链接下载需要会员下载权益' : '文本解析为会员功能') }}</div>
        <div class="lk-desc">
          {{ $t(isDownload
            ? '开通会员下载权益后使用；会员到期后权限自动收回。'
            : '开通会员（VIP）后即可上传视频、由大模型提取口播文案。') }}
        </div>
      </div>
      <el-button type="primary" @click="store.openPlan()">{{ $t("立即开通") }}</el-button>
    </el-card>

    <template v-else>
      <!-- 主卡片：模式说明 + 平台标签 + 输入 -->
      <div class="ws-card">
        <div class="ws-mode">
          <span class="vtile ws-mode-ic" :class="isDownload ? 'vt-green' : 'vt-blue'">
            <component :is="isDownload ? DownloadCloud : ScanText" :size="26" weight="fill" />
          </span>
          <div><h2>{{ $t(pageTitle) }}</h2><p>{{ $t(pageDesc) }}</p></div>
        </div>

        <DownloadPlatforms v-if="isDownload || inputMethod === 'link'" :channels="channelsAllowed" />

        <!-- 文本解析 · 上传视频 -->
        <template v-if="!isDownload && inputMethod === 'upload'">
          <div class="upload-box" @click="pickFiles">
            <Upload :size="22" /><span>{{ $t("点击选择视频文件（可多选，最多 ") }}{{ $t(MAX_UPLOAD) }}{{ $t(" 个）") }}</span>
          </div>
          <div v-if="files.length" class="file-list">
            <div v-for="(f, i) in files" :key="i" class="file-row">
              <FileText :size="14" /><span class="fn">{{ $t(f.name) }}</span>
              <X :size="15" class="rm" @click="removeFile(i)" />
            </div>
          </div>
          <div class="soparse">
            <Info :size="14" />
            <span>{{ $t("视频请你自行到小红书 / B站 / 抖音等平台下载后上传（平台不代采集）；也可用第三方工具 ") }}<a href="https://soparse.com/" target="_blank" rel="noopener">soparse.com</a>{{ $t(" 解析。") }}</span>
          </div>
        </template>

        <!-- 链接输入（下载模式 / 文本解析的链接模式） -->
        <template v-else>
          <div class="ws-prompt">
            <el-input v-model="url" type="textarea" :rows="5" :placeholder="$t(placeholder)" resize="none"
              :aria-label="$t(&quot;分享链接&quot;)" />
          </div>
          <p v-if="inputError" role="alert" class="input-error">{{ $t(inputError) }}</p>
          <p v-else-if="url.trim()" class="input-summary" role="status">{{ $t("已识别 ") }}{{ $t(validCount) }}{{ $t(" 条可处理链接") }}<span v-if="parsedInputs.length > validCount">，{{ $t(parsedInputs.length - validCount) }}{{ $t(" 条暂不支持") }}</span>{{ $t("。最多 ") }}{{ $t(MAX_BATCH) }}{{ $t(" 条。") }}</p>
        </template>

        <!-- 下载：当日免费额度提示 -->
        <div v-if="isDownload && quota" class="quota">
          <Info :size="14" />
          <span>{{ $t("今日免费下载剩余 ") }}<b>{{ $t(quota.free_remaining) }}</b> / {{ $t(quota.free_daily) }}{{ $t(" 次") }}<template v-if="quota.price_per_use > 0">{{ $t("，超出后每次 ¥") }}{{ $t(quota.price_per_use) }}{{ $t(" 从余额扣") }}</template>{{ $t("。无需额外设置，解析成功即可直接下载。") }}</span>
        </div>
      </div>

      <!-- 参数卡：文本解析的输入方式 + 识别方式 -->
      <div v-if="!isDownload" class="ws-card ws-rows">
        <div class="ws-row is-stack">
          <label>{{ $t("输入方式") }}</label>
          <div class="ws-ctl">
            <el-radio-group v-model="inputMethod">
              <el-radio-button value="upload">{{ $t("上传视频") }}</el-radio-button>
              <el-radio-button value="link">{{ $t("粘贴链接") }}</el-radio-button>
            </el-radio-group>
          </div>
        </div>
        <div class="ws-row is-stack">
          <label>{{ $t("识别方式") }}</label>
          <div class="ws-ctl">
            <el-radio-group v-model="tier">
              <el-radio-button value="free">{{ $t("免费（较慢）") }}</el-radio-button>
              <el-radio-button value="proxy">{{ $t("高速代理（按时长计费）") }}</el-radio-button>
            </el-radio-group>
          </div>
        </div>
      </div>
    </template>

    <template #action>
      <div class="hub-run">
        <el-button v-if="isDownload || inputMethod === 'link'" plain class="hub-paste" @click="pasteFromClipboard">
          <ClipboardCheck :size="16" style="margin-right:5px" />{{ $t("粘贴 ") }}</el-button>
        <el-button v-if="isDownload" type="primary" class="ws-run" :loading="loading" @click="run()">
          <Download v-if="!loading" :size="18" style="margin-right:6px" />
          {{ $t(loading ? '解析中…' : '批量视频下载') }}
        </el-button>
        <el-button v-else-if="allowed" type="primary" class="ws-run" :loading="extracting" @click="doExtract()">
          <FileText v-if="!extracting" :size="18" style="margin-right:6px" />
          {{ $t(extracting ? '解析中…' : (inputMethod === 'upload' ? '开始解析' : '批量提取文本')) }}
        </el-button>
      </div>
      <div class="ws-run-meta">
        <span>{{ $t(isDownload
          ? `视频有效期 ${ttlHours} 小时，请尽快下载保存`
          : '只出文案、可复制使用，不下载视频') }}</span>
        <a v-if="!isDownload" @click="rechargeVisible = true">{{ $t("充值") }}</a>
      </div>
    </template>

    <template #canvas>
      <div class="ws-canvas-in">
        <div v-if="!isDownload && extractItems.length" class="hub-results">
          <div class="tr-head">
            <span class="tr-label"><FileText :size="15" />{{ $t(" 提取的文案 ") }}<span class="stat">{{ $t("共 ") }}{{ $t(extractItems.length) }}{{ $t(" 条 · 成功 ") }}{{ $t(exSuccess) }}<template v-if="exFail">{{ $t(" · 失败 ") }}{{ $t(exFail) }}</template></span>
            </span>
            <el-button v-if="hasText" size="small" plain @click="copyAll">
              <Copy :size="14" style="margin-right:4px" />{{ $t("复制全部 ") }}</el-button>
          </div>
          <div v-for="(item, i) in extractItems" :key="i" class="ex-item">
            <div class="ex-url" :title="$t(item.url)">
              <span class="ex-no">{{ $t(i + 1) }}</span><span class="ex-link">{{ $t(item.url) }}</span>
              <el-button v-if="item.transcript" size="small" link @click="copyOne(item)">
                <Copy :size="13" />{{ $t(" 复制 ") }}</el-button>
            </div>
            <div v-if="(item.status === 'running' || item.status === 'pending') && !item.transcript" class="parsing">
              <Loader :size="16" class="spin" /><span>{{ $t("正在解析并转写…") }}</span>
            </div>
            <div v-else-if="item.status === 'failed' && !item.transcript" class="fail">
              <CircleX :size="15" /> {{ $t(item.error) }}
            </div>
            <el-input v-else v-model="item.transcript" type="textarea" :rows="4" resize="none"
              class="tr-text" :placeholder="$t(&quot;提取到的文案会显示在这里，可编辑后复制&quot;)" />
          </div>
        </div>

        <div v-else-if="isDownload && results.length" class="hub-results">
          <div class="tr-head">
            <span class="tr-label"><Download :size="15" />{{ $t(" 下载结果 ") }}<span class="stat">{{ $t("共 ") }}{{ $t(results.length) }}{{ $t(" 条 · 成功 ") }}{{ $t(dlSuccess) }}<template v-if="dlFail">{{ $t(" · 失败 ") }}{{ $t(dlFail) }}</template></span>
            </span>
          </div>
          <div v-if="dlSuccess" class="ttl-note"><Clock :size="15" />
            <span>{{ $t("视频有效期 ") }}<b>{{ $t(ttlHours) }}</b>{{ $t(" 小时，请尽快下载保存，到期后自动删除。") }}</span>
          </div>
          <div v-for="(item, i) in results" :key="i" class="dl-item">
            <div class="ex-url" :title="$t(item.url)"><span class="ex-no">{{ $t(i + 1) }}</span><span class="ex-link">{{ $t(item.url) }}</span></div>
            <div v-if="item.status === 'running' || item.status === 'pending'" class="parsing">
              <Loader :size="16" class="spin" /><span>{{ $t("正在打开作品页并解析视频直链…") }}</span>
            </div>
            <div v-else-if="item.status === 'failed'" class="fail"><CircleX :size="15" /> {{ $t(item.error) }}</div>
            <template v-else>
              <div class="r-title">{{ item.data.title || $t('未命名作品') }}
                <span v-if="item.data.nickname" class="r-author">· {{ item.data.nickname }}</span>
              </div>
              <video :src="item.data.dl" controls />
              <div class="r-actions">
                <el-button type="primary" tag="a" :href="item.data.dl" :download="item.data.filename || true">
                  <Download :size="15" style="margin-right:5px" />{{ $t("下载 mp4 ") }}</el-button>
                <el-button plain @click="copyLink(item)">
                  <Copy :size="15" style="margin-right:5px" />{{ $t("复制直链 ") }}</el-button>
              </div>
            </template>
          </div>
        </div>

        <div v-else class="ws-stage">
          <HowToDemo v-if="isDownload" :title="$t(&quot;如何使用链接下载&quot;)" input="prompt" output="video"
            action-label="批量视频下载" progress-label="解析中" result-label="待下载视频显示在这里"
            :example="'【小红书】看看这条 https://xhslink.com/xxxx 复制打开…'"
            :steps="[
              { title: '粘贴分享链接', desc: '自动识别平台，可混合多平台批量' },
              { title: '批量解析', desc: '逐条打开作品页获取视频直链' },
              { title: '预览并下载', desc: '各视频在右侧分别预览、下载 mp4' }]" />
          <HowToDemo v-else :title="$t(&quot;如何使用文本解析&quot;)" :input="inputMethod === 'upload' ? 'video' : 'prompt'" output="text"
            :action-label="inputMethod === 'upload' ? '开始解析' : '批量提取文本'" progress-label="解析中" result-label="提取的文本显示在这里"
            :example="inputMethod === 'upload' ? '' : 'https://v.douyin.com/xxxx 每行一个链接…'"
            :steps="[
              { title: inputMethod === 'upload' ? '上传你的视频' : '粘贴分享链接', desc: inputMethod === 'upload' ? '在左侧选择本地视频，可一次上传多个' : '每行一条链接，支持多平台批量解析' },
              { title: '选择识别方式', desc: '免费较慢，高速代理按时长计费' },
              { title: '提取口播文案', desc: '结果显示在右侧，可编辑后复制' }]" />
        </div>
      </div>
    </template>
  </WsLayout>

  <PlanDialog v-model="planVisible" tool="" @opened="() => { store.loadMe(); loadQuota() }" />
  <RechargeDialog v-model="rechargeVisible" @paid="store.loadMe()" />
  </div>
</template>


<style scoped>
.input-error{color:var(--color-error-normal);font-size:var(--font-size-meta);line-height:1.6;margin:12px 0 0}
.input-summary{color:var(--color-text-tertiary);font-size:var(--font-size-meta);line-height:1.6;margin:12px 0 0}
.hub { height: 100%; }
.hub :deep(.el-radio-group) { gap: 6px; }
.hub :deep(.el-radio-button__inner) { white-space: normal; line-height: 1.5; min-height: 44px; display: flex; align-items: center; }

.locked { display: flex; align-items: center; gap: 16px; }
.locked :deep(.el-card__body) { display: flex; align-items: center; gap: 16px; width: 100%; }
.lk-icon { flex: none; width: 46px; height: 46px; display: grid; place-items: center; border-radius: var(--radius-m);
  background: rgba(199, 210, 254, .1); color: var(--color-text-brand); }
.lk-body { flex: 1; min-width: 0; }
.lk-title { font-weight: 600; font-size: var(--font-size-body); color: var(--color-text-primary); }
.lk-desc { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 4px; line-height: 1.6; }

.upload-box { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px;
  padding: 28px; border: 1px dashed var(--dark-border-strong); border-radius: var(--radius-m);
  color: var(--color-text-tertiary); cursor: pointer; transition: border-color .15s, color .15s; }
.upload-box:hover { border-color: rgba(199, 210, 254, .5); color: var(--color-text-brand); }
.file-list { margin-top: 12px; display: flex; flex-direction: column; gap: 6px; }
.file-row { display: flex; align-items: center; gap: 8px; padding: 8px 12px; font-size: var(--font-size-meta);
  border: 1px solid var(--dark-border); border-radius: var(--radius-m); color: var(--color-text-primary); }
.file-row .fn { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.file-row .rm { flex: none; color: var(--color-text-tertiary); cursor: pointer; }
.file-row .rm:hover { color: var(--color-error-normal); }
.soparse { display: flex; align-items: flex-start; gap: 8px; margin-top: 12px; padding: 10px 12px; font-size: var(--font-size-meta);
  line-height: 1.7; border-radius: var(--radius-m); color: var(--color-text-secondary); background: rgba(255, 255, 255, .04); }
.soparse svg { flex: none; margin-top: 2px; color: var(--color-text-brand); }
.soparse a { color: var(--color-text-brand); }
.quota { display: flex; align-items: center; gap: 8px; margin-top: 12px; padding: 9px 12px; font-size: var(--font-size-meta);
  border-radius: var(--radius-m); color: var(--color-text-brand); background: rgba(199, 210, 254, .07); }
.quota svg { flex: none; } .quota b { font-variant-numeric: tabular-nums; }

.hub-run { display: flex; gap: 10px; }
.hub-run .ws-run { flex: 1; }
.hub-paste { flex: none; }

/* 右侧画布：结果列表 */
.hub-results { flex: 1; width: 100%; max-width: 880px; margin: 0 auto; padding: 24px; display: flex; flex-direction: column; }
.tr-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
.tr-label { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-size-label); color: var(--color-text-primary); }
.tr-label svg { color: var(--color-success-normal); }
.stat { margin-left: 8px; font-size: var(--font-size-meta); font-weight: 400; color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }

.ex-url { display: flex; align-items: center; gap: 8px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin: 14px 0 6px; }
.ex-no { flex: none; width: 20px; height: 20px; display: grid; place-items: center; border-radius: 50%;
  background: rgba(199, 210, 254, .1); color: var(--color-text-brand); font-weight: 600; font-variant-numeric: tabular-nums; }
.ex-link { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tr-text :deep(textarea) { font-size: var(--font-size-body); line-height: 1.7; }

.parsing { display: flex; align-items: center; gap: 10px; margin-top: 6px; padding: 12px;
  border: 1px dashed var(--dark-border); border-radius: var(--radius-m); color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.parsing svg { color: var(--color-text-brand); }
.spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.fail { display: flex; align-items: center; gap: 6px; margin-top: 6px; padding: 10px 12px; font-size: var(--font-size-meta);
  color: var(--color-error-normal); background: rgba(181, 51, 51, .12); border-radius: var(--radius-m); }
.fail svg { flex: none; }

.ttl-note { display: flex; align-items: center; gap: 8px; margin: 8px 0; padding: 10px 12px; max-width: 460px;
  border-radius: var(--radius-m); font-size: var(--font-size-meta); color: var(--color-warning-normal);
  background: rgba(217, 155, 38, .1); border: 1px solid var(--color-warning-normal); }
.ttl-note svg { flex: none; } .ttl-note b { font-variant-numeric: tabular-nums; }
.dl-item { padding-bottom: 12px; border-bottom: 1px solid var(--dark-border); }
.dl-item:last-child { border-bottom: none; }
.r-title { font-weight: 600; font-size: var(--font-size-body); color: var(--color-text-primary); margin: 4px 0 8px; }
.r-author { font-weight: 400; color: var(--color-text-tertiary); }
.dl-item video { width: 100%; max-width: 460px; border-radius: var(--radius-m); background: #000; }
.r-actions { display: flex; gap: 10px; margin-top: 12px; }
</style>

