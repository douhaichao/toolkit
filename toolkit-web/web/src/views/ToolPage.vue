<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { locale } from '../i18n/index.js'
import { createLocaleRequestGuard } from '../i18n/metadata-request.mjs'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from '../i18n/messages.js'
import {
  Crown, Infinity as InfinityIcon, ClipboardPaste, Link2, Download,
  Copy, CircleCheck, CircleX, Info, ClipboardCheck, Play, Loader, Clock, FileText,
} from '../icons/index.js'
import api, { apiErr } from '../api'
import { useUser } from '../store'
import PlanDialog from '../components/PlanDialog.vue'
import { platformLogoFor } from '../platformLogos'
import MediaHub from './MediaHub.vue'
import { DOWNLOAD_PLATFORMS } from '../shared/download-links.mjs'

const route = useRoute()
const router = useRouter()
const store = useUser()

const toolId = computed(() => route.params.toolId)
const isOrdinaryDownload = computed(() => DOWNLOAD_PLATFORMS.some(item => item.id === toolId.value))
const identityChecked = ref(false)
let loadEpoch = 0
const toolMetadata = createLocaleRequestGuard(() => locale.value)
const tool = ref(null)
const ent = ref(null)          // 订阅型工具的开通状态
const url = ref('')
const loading = ref(false)
const results = ref([])        // 批量下载结果：[{ url, status, data?, error? }]
const planVisible = ref(false)

// 单次批量上限：一次最多处理多少条链接（防滥用 / 超时）
const MAX_BATCH = 20

// 合规：能下载→可导出视频；未开通下载（含游客态）→仅可提取文本
const canDownload = computed(() => store.canDownload)
const canAccessTool = computed(() => toolId.value !== 'video-download' || (identityChecked.value && store.me?.user_level === 'svip'))

// 提取文本（走 video-rewrite 链接直提，只出文案不下载视频）
const extracting = ref(false)
const extractItems = ref([])   // 批量提取结果：[{ url, status, jobId?, transcript, error? }]
const extractTimers = new Map()  // jobId -> setTimeout 句柄

const isSub = computed(() => tool.value && tool.value.billing_mode === 'subscription')
const unlimited = computed(() => ent.value && ent.value.unlimited)
const remainingText = computed(() => {
  if (!ent.value) return ''
  if (ent.value.unlimited) return '不限次数'
  return `剩余 ${ent.value.remaining} 次`
})
// 付费套餐的到期时间（免费/无到期不显示）
const expireText = computed(() => {
  if (!ent.value || ent.value.plan_code === 'free' || !ent.value.expire_at) return ''
  return ent.value.expire_at.slice(0, 16).replace('T', ' ')
})

// 各平台名称与获取链接指引（用于步骤/提示文案）
const META = {
  'video-download': { app: '微信视频号', short: '视频号', copy: '点开视频右下角「···」→「分享」→「复制链接」' },
  xhs: { app: '小红书', short: '小红书', copy: '打开笔记 →「分享」→「复制链接」，整段文案直接粘贴亦可' },
  douyin: { app: '抖音', short: '抖音', copy: '点开作品「分享」→「复制链接」，含 v.douyin.com 短链的文案亦可' },
  bilibili: { app: '哔哩哔哩', short: 'B站', copy: '视频页「分享」→「复制链接」，或 b23.tv 短链 / BV 号' },
  kuaishou: { app: '快手', short: '快手', copy: '作品「分享」→「复制链接」，含 v.kuaishou.com 短链的文案亦可' },
  tiktok: { app: 'TikTok', short: 'TikTok', copy: '作品「Share」→「Copy link」，含 vm/vt.tiktok.com 短链亦可' },
}
const meta = computed(() => META[toolId.value] || { app: '对应平台', short: '平台', copy: '在 App 内「分享」→「复制链接」' })

// 页面标题/副标题：未开通下载时改为「提取文本」口径
const pageTitle = computed(() => {
  const name = (tool.value && tool.value.name) || ''
  if (canDownload.value) return name
  return `${meta.value.short}提取文本`
})
const pageDesc = computed(() => {
  if (canDownload.value) return (tool.value && tool.value.desc) || ''
  return `粘贴${meta.value.app}分享链接，直接提取视频里的口播文案（无需下载视频）`
})

const TIPS_DL = {
  'video-download': ['导出为标准 mp4，可直接播放 / 二次剪辑', '解析依赖后台维护的登录态，若失败请联系管理员'],
  xhs: ['导出可播放视频', '支持 xhslink.com / xhslink.cn 短链，纯图文笔记暂不支持'],
  douyin: ['导出高清视频', '支持 v.douyin.com 短链，整段分享文案可直接粘贴'],
  bilibili: ['解析为标清（≤720P 单文件，免音视频合并）', '支持 BV 号与 b23.tv 短链'],
  kuaishou: ['导出可播放视频', '支持 v.kuaishou.com 短链'],
  tiktok: ['导出可播放视频', '支持 vm/vt.tiktok.com 短链', 'TikTok 为海外站点，需服务器具备访问 tiktok.com 的网络环境'],
}
const ttlHours = computed(() => (store.config && store.config.result_ttl_hours) || 24)
const tips = computed(() => {
  if (!canDownload.value) {
    // 提取文本模式：合规提示
    return [
      `一次可粘贴多行链接（每行一个，最多 ${MAX_BATCH} 条）批量提取`,
      '仅提取视频里的口播文案，不下载 / 不保存视频文件',
      '提取的文案显示在下方，可逐条或一键复制全部后自行使用',
      '识别在服务器完成，时长较长的视频需要多等一会',
    ]
  }
  const base = TIPS_DL[toolId.value] || ['粘贴分享链接即可导出可播放视频']
  const arr = [`一次可粘贴多行链接（每行一个，最多 ${MAX_BATCH} 条）批量导出`, ...base,
    `视频有效期 ${ttlHours.value} 小时，过期自动删除，请及时下载保存`]
  arr.push('也可点「提取文本」直接把视频里的口播提取成文字')
  if (isSub.value) {
    arr.push('下载为会员权益：开通会员后可不限次导出；会员到期后需续费才能继续下载')
  }
  return arr
})

const steps = computed(() => {
  const s1 = { icon: Link2, title: '复制分享链接', desc: `在 ${meta.value.app} 中${meta.value.copy}` }
  const s2 = { icon: ClipboardPaste, title: '粘贴到输入框', desc: '每行一个链接，可一次粘贴多条批量处理；短链会自动识别真实作品' }
  const s3 = canDownload.value
    ? { icon: Download, title: '导出并下载', desc: '点击「导出」，逐条解析后可分别在线预览并保存 mp4' }
    : { icon: FileText, title: '提取文本', desc: '点击「提取文本」，各条文案会分别显示在下方，可逐条或一键复制' }
  return [s1, s2, s3]
})

const placeholder = computed(() => {
  const map = {
    'video-download': '每行一个视频号分享链接 https://weixin.qq.com/sph/...（可多行批量）',
    xhs: '每行一个小红书笔记分享链接（含 xhslink.com / xhslink.cn 短链的整段文案亦可，可多行批量）',
    douyin: '每行一个抖音分享链接（含 v.douyin.com 短链的整段文案亦可，可多行批量）',
    bilibili: '每行一个哔哩哔哩视频链接（bilibili.com/video/BV… 或 b23.tv 短链，可多行批量）',
    kuaishou: '每行一个快手分享链接（含 v.kuaishou.com 短链的整段文案亦可，可多行批量）',
    tiktok: '每行一个 TikTok 分享链接（tiktok.com/@user/video/… 或 vm/vt.tiktok.com 短链，可多行批量）',
  }
  return map[toolId.value] || '每行一个分享链接（可多行批量）'
})

// 把多行输入解析成链接列表：按行拆分、去空、去重、限量。
// 只按换行拆分（不按空格），以兼容抖音等「整段分享文案含空格 + 链接」贴在一行的情况。
function parseLinks(text) {
  const seen = new Set()
  const out = []
  for (const raw of (text || '').split(/\r?\n/)) {
    const line = raw.trim()
    if (!line || seen.has(line)) continue
    seen.add(line)
    out.push(line)
    if (out.length >= MAX_BATCH) break
  }
  return out
}

const dlSuccess = computed(() => results.value.filter((r) => r.status === 'success').length)
const dlFail = computed(() => results.value.filter((r) => r.status === 'failed').length)
const exSuccess = computed(() => extractItems.value.filter((r) => r.status === 'success').length)
const exFail = computed(() => extractItems.value.filter((r) => r.status === 'failed').length)
const hasExtractText = computed(() => extractItems.value.some((r) => r.transcript))

async function loadTool() {
  const ticket = ++loadEpoch
  tool.value = null
  results.value = []; ent.value = null; url.value = ''
  extractItems.value = []; stopExtractPoll()
  identityChecked.value = false
  if (isOrdinaryDownload.value) return
  // 视频号对外仍是下线状态：只有有效 SVIP 能渲染本页，VIP / 游客走旧书签 /
  // 旧外链直达时重定向回工作台首页。后端 /api/export 同口径 404 兜底。
  // 注意先等身份就位：硬刷新时本组件的 onMounted 早于父级 ConsoleLayout 的 await loadMe()，
  // 此刻 store.me 还是 null，不补这一步会把 SVIP 也一起弹走。
  if (toolId.value === 'video-download') {
    try { await store.loadMe(); if (ticket !== loadEpoch) return; identityChecked.value = true }
    catch { if (ticket === loadEpoch) router.replace('/console/account'); return }
    if (!canAccessTool.value) { tool.value = null; router.replace('/console'); return }
  }
  results.value = []; ent.value = null; url.value = ''
  extractItems.value = []; stopExtractPoll()
  let loadedTool = null
  try {
    const request = toolMetadata.begin()
    const tools = (await api.get('/api/tools')).data.tools || []
    if (ticket !== loadEpoch || !canAccessTool.value) return
    loadedTool = tools.find((t) => t.id === toolId.value) || null
    if (request.isCurrent()) tool.value = loadedTool
  } catch (e) {}
  if (loadedTool?.billing_mode === 'subscription') {
    try {
      const rows = (await api.get('/api/entitlements')).data.rows || []
      if (ticket !== loadEpoch || !canAccessTool.value) return
      ent.value = rows.find((r) => r.tool === toolId.value) || null
    } catch (e) {}
  }
}

onMounted(loadTool)
watch(toolId, loadTool)
// Language changes refresh only the catalog; keep links, results and polling intact.
watch(locale, async () => {
  if (isOrdinaryDownload.value || !canAccessTool.value) return
  const request = toolMetadata.begin(), ticket = loadEpoch, id = toolId.value
  try {
    const { data } = await api.get('/api/tools')
    if (!request.isCurrent() || ticket !== loadEpoch || id !== toolId.value || !canAccessTool.value) return
    tool.value = (data.tools || []).find(item => item.id === id) || null
  } catch (_) {}
})
watch(() => store.me?.user_level, (level) => {
  if (toolId.value === 'video-download' && level !== 'svip') {
    tool.value = null; results.value = []; extractItems.value = []; stopExtractPoll()
    router.replace('/console')
  }
})
onUnmounted(() => { loadEpoch++; toolMetadata.dispose(); stopExtractPoll() })

function dl(link) { return link + '?token=' + encodeURIComponent(localStorage.getItem('tk') || '') }

async function pasteFromClipboard() {
  try {
    const text = await navigator.clipboard.readText()
    if (text) {
      // 追加到已有内容后另起一行，便于逐条累积多个链接
      url.value = url.value.trim() ? url.value.replace(/\s*$/, '') + '\n' + text : text
      ElMessage.success('已粘贴剪贴板内容')
    } else ElMessage.info('剪贴板为空')
  } catch (e) {
    ElMessage.warning('浏览器未授权读取剪贴板，请手动粘贴')
  }
}

async function copyLink(item) {
  try {
    await navigator.clipboard.writeText(item.data.dl)
    ElMessage.success('直链已复制')
  } catch (e) { ElMessage.warning('复制失败，请手动选择链接') }
}

// —— 批量下载：逐条调用单条导出接口，累积每条状态 ——
async function exportOne(link) {
  const { data } = await api.post('/api/export/' + toolId.value, { url: link })
  return data
}

async function run() {
  if (!canAccessTool.value) { router.replace('/console'); return }
  const links = parseLinks(url.value)
  if (!links.length) { ElMessage.warning('请粘贴链接（每行一个，可多行批量）'); return }
  loading.value = true
  results.value = links.map((u) => ({ url: u, status: 'pending' }))
  for (const item of results.value) {
    if (!canAccessTool.value) break
    item.status = 'running'
    try {
      const data = await exportOne(item.url)
      if (!canAccessTool.value) break
      item.data = { ...data, dl: data.archived_url || dl(data.download) }
      item.status = 'success'
      if (isSub.value) ent.value = data.billing_info
    } catch (e) {
      const st = e.response && e.response.status
      item.error = apiErr(e, st === 402 ? '需开通会员' : '导出失败')
      item.status = 'failed'
      if (st === 402 || st === 403) {   // 未开通会员/无下载权限 → 停止后续，弹开通
        if (isSub.value) planVisible.value = true
        break
      }
    }
  }
  store.loadMe()
  loading.value = false
  if (dlSuccess.value) ElMessage.success(`导出完成：成功 ${dlSuccess.value} 条${dlFail.value ? `，失败 ${dlFail.value} 条` : ''}`)
  else if (dlFail.value) ElMessage.error(`导出失败 ${dlFail.value} 条`)
}

// —— 批量提取文本：逐条创建链接直提任务，并各自轮询 ——
function stopExtractPoll() {
  for (const t of extractTimers.values()) clearTimeout(t)
  extractTimers.clear()
}
async function extract() {
  if (!canAccessTool.value) { router.replace('/console'); return }
  const links = parseLinks(url.value)
  if (!links.length) { ElMessage.warning('请粘贴链接（每行一个，可多行批量）'); return }
  extracting.value = true
  stopExtractPoll()
  extractItems.value = links.map((u) => ({ url: u, status: 'pending', transcript: '' }))
  let launched = 0
  for (const item of extractItems.value) {
    if (!canAccessTool.value) break
    try {
      const { data } = await api.post('/api/video-rewrite/transcribe-link',
        { url: item.url, platform: toolId.value })
      item.jobId = data.job_id
      item.status = 'running'
      pollExtract(item)
      launched++
    } catch (e) {
      const st = e.response && e.response.status
      item.error = apiErr(e, st === 503 ? '服务器未启用提取文本'
        : (st === 403 ? '未开通「提取文本」权限，请联系管理员' : '提取失败'))
      item.status = 'failed'
    }
  }
  if (!launched) { extracting.value = false; ElMessage.error(`提取失败 ${exFail.value} 条`) }
}
function pollExtract(item) {
  const tick = async () => {
    try {
      const { data } = await api.get('/api/video-rewrite/jobs/' + item.jobId)
      if (data.transcript) item.transcript = data.transcript
      if (data.status === 'success' || data.status === 'failed') {
        item.status = data.status
        if (data.status === 'failed') item.error = data.error || '未识别到文本（可能无人声）'
        else if (!data.transcript) { item.status = 'failed'; item.error = '没有识别到文本（可能无人声）' }
        extractTimers.delete(item.jobId)
        checkExtractDone()
        return
      }
    } catch (_) { /* keep polling */ }
    extractTimers.set(item.jobId, setTimeout(tick, 1500))
  }
  extractTimers.set(item.jobId, setTimeout(tick, 1200))
}
function checkExtractDone() {
  if (!extractItems.value.length) return
  if (extractItems.value.every((it) => it.status === 'success' || it.status === 'failed')) {
    extracting.value = false
    if (exSuccess.value) ElMessage.success(`提取完成：${exSuccess.value} 条${exFail.value ? `，失败 ${exFail.value} 条` : ''}`)
    else ElMessage.error(`提取失败 ${exFail.value} 条`)
  }
}

async function copyOne(item) {
  try {
    await navigator.clipboard.writeText(item.transcript)
    ElMessage.success('文案已复制')
  } catch (e) { ElMessage.warning('复制失败，请手动选择文本') }
}
async function copyAllText() {
  const txt = extractItems.value
    .filter((it) => it.transcript)
    .map((it, i) => `【${i + 1}】${it.url}\n${it.transcript}`)
    .join('\n\n')
  if (!txt) { ElMessage.info('还没有可复制的文案'); return }
  try {
    await navigator.clipboard.writeText(txt)
    ElMessage.success('已复制全部文案')
  } catch (e) { ElMessage.warning('复制失败，请手动选择文本') }
}

function onOpened() { loadTool() }
</script>

<template>
  <MediaHub v-if="isOrdinaryDownload" />
  <div v-else-if="tool && canAccessTool" class="tool-page">
    <router-link class="account-back" to="/console/account">{{ $t("返回个人中心") }}</router-link>
    <div class="head">
      <div>
        <h2 class="page-title platform-page-title"><img v-if="platformLogoFor(toolId)" :src="platformLogoFor(toolId)" alt="" />{{ $t(pageTitle) }}</h2>
        <p class="sub">{{ $t(pageDesc) }}</p>
        <small v-if="toolId === 'kuaishou'" class="platform-credit">{{ $t("快手标志图片来源：快手网站（kuaishou.com）") }}</small>
      </div>
      <div v-if="isSub && ent && canDownload" class="ent">
        <el-tag :type="ent.plan_code === 'free' ? 'info' : 'warning'" effect="light" round>
          <Crown :size="12" style="vertical-align:-1px" /> {{ $t(ent.plan_name) }}
        </el-tag>
        <span class="rem">
          <InfinityIcon v-if="unlimited" :size="14" style="vertical-align:-2px" />
          {{ $t(remainingText) }}
        </span>
        <span v-if="expireText" class="exp"><Clock :size="13" style="vertical-align:-2px" /> {{ $t(expireText) }}{{ $t(" 到期") }}</span>
        <el-button size="small" @click="planVisible = true">
          {{ $t(ent.plan_code === 'free' ? '开通套餐' : '升级 / 续费') }}
        </el-button>
      </div>
    </div>

    <!-- 使用步骤 -->
    <ol class="steps">
      <li v-for="(s, i) in steps" :key="i" class="step">
        <span class="step-no">{{ $t(i + 1) }}</span>
        <div class="step-ic"><component :is="s.icon" :size="18" /></div>
        <div class="step-txt">
          <div class="step-title">{{ $t(s.title) }}</div>
          <div class="step-desc">{{ $t(s.desc) }}</div>
        </div>
      </li>
    </ol>

    <div class="grid">
      <!-- 主操作区 -->
      <el-card class="panel" shadow="never">
        <div class="panel-label">
          <Link2 :size="15" /><span>{{ $t("粘贴分享链接（每行一个，可批量）") }}</span>
        </div>
        <el-input v-model="url" type="textarea" :rows="4" :placeholder="$t(placeholder)" resize="none" />
        <div class="actions">
          <el-button :icon="null" plain @click="pasteFromClipboard">
            <ClipboardCheck :size="15" style="margin-right:5px;vertical-align:-3px" />{{ $t("粘贴 ") }}</el-button>
          <el-button plain :loading="extracting" @click="extract()">
            <FileText v-if="!extracting" :size="15" style="margin-right:5px;vertical-align:-3px" />
            {{ $t(extracting ? '提取中…' : '提取文本') }}
          </el-button>
          <el-button v-if="canDownload" type="primary" :loading="loading" @click="run()">
            <Download v-if="!loading" :size="15" style="margin-right:5px;vertical-align:-3px" />
            {{ $t(loading ? '解析中…' : '批量导出') }}
          </el-button>
        </div>

        <!-- 提取文本结果（批量） -->
        <div v-if="extractItems.length" class="text-result">
          <div class="tr-head">
            <span class="tr-label">
              <FileText :size="15" />{{ $t(" 提取的文案 ") }}<span class="batch-stat">{{ $t("共 ") }}{{ $t(extractItems.length) }}{{ $t(" 条 · 成功 ") }}{{ $t(exSuccess) }}<template v-if="exFail">{{ $t(" · 失败 ") }}{{ $t(exFail) }}</template></span>
            </span>
            <el-button v-if="hasExtractText" size="small" plain @click="copyAllText">
              <Copy :size="14" style="margin-right:4px;vertical-align:-2px" />{{ $t("复制全部 ") }}</el-button>
          </div>
          <div v-for="(item, i) in extractItems" :key="i" class="ex-item">
            <div class="ex-url" :title="$t(item.url)">
              <span class="ex-no">{{ $t(i + 1) }}</span>
              <span class="ex-link">{{ $t(item.url) }}</span>
              <el-button v-if="item.transcript" size="small" link @click="copyOne(item)">
                <Copy :size="13" style="vertical-align:-2px" />{{ $t(" 复制 ") }}</el-button>
            </div>
            <div v-if="(item.status === 'running' || item.status === 'pending') && !item.transcript" class="parsing sm">
              <Loader :size="16" class="spin" />
              <span>{{ $t("正在解析并转写…") }}</span>
            </div>
            <div v-else-if="item.status === 'failed' && !item.transcript" class="bi-fail">
              <CircleX :size="15" /> {{ $t(item.error) }}
            </div>
            <el-input v-else v-model="item.transcript" type="textarea" :rows="4" resize="none"
              class="tr-text" :placeholder="$t(&quot;提取到的文案会显示在这里，可编辑后复制&quot;)" />
          </div>
        </div>

        <!-- 下载结果（批量） -->
        <div v-if="results.length" class="dl-result">
          <div class="tr-head">
            <span class="tr-label">
              <Download :size="15" />{{ $t(" 导出结果 ") }}<span class="batch-stat">{{ $t("共 ") }}{{ $t(results.length) }}{{ $t(" 条 · 成功 ") }}{{ $t(dlSuccess) }}<template v-if="dlFail">{{ $t(" · 失败 ") }}{{ $t(dlFail) }}</template></span>
            </span>
          </div>
          <div class="ttl-note" v-if="dlSuccess">
            <Clock :size="15" />
            <span>{{ $t("视频有效期 ") }}<b>{{ $t(ttlHours) }}</b>{{ $t(" 小时，请尽快下载保存；到期后将自动删除。") }}</span>
          </div>
          <div v-for="(item, i) in results" :key="i" class="result batch-item">
            <div class="ex-url" :title="$t(item.url)">
              <span class="ex-no">{{ $t(i + 1) }}</span>
              <span class="ex-link">{{ $t(item.url) }}</span>
            </div>
            <div v-if="item.status === 'running' || item.status === 'pending'" class="parsing sm">
              <Loader :size="16" class="spin" />
              <span>{{ $t("正在打开作品页并解析视频直链…") }}</span>
            </div>
            <div v-else-if="item.status === 'failed'" class="bi-fail">
              <CircleX :size="15" /> {{ $t(item.error) }}
            </div>
            <template v-else>
              <div class="result-meta">
                <img v-if="item.data.cover" :src="item.data.cover" class="cover" :alt="$t(&quot;封面&quot;)" />
                <div class="meta-txt">
                  <div class="r-title">{{ item.data.title || $t('未命名作品') }}</div>
                  <div v-if="item.data.nickname" class="r-author">{{ $t("作者：") }}{{ item.data.nickname }}</div>
                  <el-tag size="small" type="success" effect="light" round>
                    <CircleCheck :size="12" style="vertical-align:-1px" />{{ $t(" 解析成功 ") }}</el-tag>
                </div>
              </div>
              <video :src="item.data.dl" controls />
              <div class="result-actions">
                <el-button type="primary" tag="a" :href="item.data.dl" :download="item.data.filename || true">
                  <Download :size="15" style="margin-right:5px;vertical-align:-3px" />{{ $t("下载 mp4 ") }}</el-button>
                <el-button plain @click="copyLink(item)">
                  <Copy :size="15" style="margin-right:5px;vertical-align:-3px" />{{ $t("复制直链 ") }}</el-button>
              </div>
            </template>
          </div>
        </div>

        <!-- 无结果时的引导态 -->
        <div v-if="!results.length && !loading && !extractItems.length && !extracting" class="empty">
          <Play :size="20" />
          <span v-if="canDownload">{{ $t("粘贴一条或多条链接（每行一个）后点「批量导出」，各视频将在此处分别预览、下载 mp4；或点「提取文本」得到可复制的文案。") }}</span>
          <span v-else>{{ $t("粘贴一条或多条链接（每行一个）后点「提取文本」，各视频里的口播文案将在此处分别显示，可复制使用。") }}</span>
        </div>
      </el-card>

      <!-- 说明 / 提示 -->
      <el-card class="notes" shadow="never">
        <div class="panel-label"><Info :size="15" /><span>{{ $t("使用说明") }}</span></div>
        <ul class="tip-list">
          <li v-for="(t, i) in tips" :key="i"><CircleCheck :size="14" />{{ $t(t) }}</li>
        </ul>
        <el-divider />
        <p class="note-foot">{{ $t("仅供个人学习与自用；请遵守原作者版权与平台规则，勿用于侵权传播。") }}</p>
      </el-card>
    </div>

    <PlanDialog v-model="planVisible" :tool="toolId" :tool-name="tool.name" @opened="onOpened" />
  </div>
</template>

<style scoped>
.tool-page { max-width: 1080px; }
.head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 20px; flex-wrap: wrap; }
.page-title { margin: 0 0 4px; }
.platform-page-title { display: flex; align-items: center; gap: 12px; }
.platform-page-title img { width: 40px; height: 40px; object-fit: contain; flex: none; }
.platform-credit { display: block; margin-top: 4px; color: var(--color-text-tertiary); font-size: 12px; }
.sub { margin: 0; color: var(--color-text-tertiary); font-size: var(--font-size-body); }
.ent { display: flex; align-items: center; gap: 12px; }
.ent .rem { color: var(--color-text-secondary); font-size: var(--font-size-body); font-variant-numeric: tabular-nums; }
.ent .exp { color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-variant-numeric: tabular-nums; }

/* 步骤条 */
.steps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; list-style: none; padding: 0; margin: 0 0 16px; }
.step { position: relative; display: flex; align-items: flex-start; gap: 12px; padding: 16px; background: var(--color-fill-white);
  border: 1px solid var(--color-border-secondary); border-radius: var(--radius-lg); }
.step-no { position: absolute; top: 10px; right: 12px; font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-quaternary);
  font-variant-numeric: tabular-nums; }
.step-ic { flex: none; width: 36px; height: 36px; display: grid; place-items: center; border-radius: var(--radius-m);
  background: var(--color-nav-bg); color: var(--color-text-brand); }
.step-title { font-weight: 600; font-size: var(--font-size-body); color: var(--color-text-primary); margin-bottom: 3px; }
.step-desc { font-size: var(--font-size-meta); line-height: 1.5; color: var(--color-text-tertiary); }

/* 主体两栏 */
.grid { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 16px; align-items: start; }
.panel-label { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-size-label); color: var(--color-text-primary); margin-bottom: 12px; }
.panel-label svg { color: var(--color-text-secondary); }
.actions { display: flex; justify-content: flex-end; gap: 10px; margin-top: 12px; flex-wrap: wrap; }

.empty, .parsing { display: flex; align-items: center; gap: 10px; margin-top: 16px; padding: 18px;
  border: 1px dashed var(--color-border-secondary); border-radius: var(--radius-m);
  color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.parsing.sm { margin-top: 8px; padding: 12px; }
.parsing svg { color: var(--color-text-brand); }
.spin { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

/* 批量结果统计 */
.batch-stat { margin-left: 10px; font-size: var(--font-size-meta); font-weight: 400; color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }

/* 单条链接行头 */
.ex-url { display: flex; align-items: center; gap: 8px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin: 14px 0 6px; }
.ex-no { flex: none; width: 20px; height: 20px; display: grid; place-items: center; border-radius: 50%;
  background: var(--color-nav-bg); color: var(--color-text-brand); font-weight: 600; font-variant-numeric: tabular-nums; }
.ex-link { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.bi-fail { display: flex; align-items: center; gap: 6px; margin-top: 6px; padding: 10px 12px; font-size: var(--font-size-meta);
  color: var(--color-error-normal); background: var(--color-error-bg); border-radius: var(--radius-m); }
.bi-fail svg { flex: none; }

/* 提取文本结果 */
.text-result, .dl-result { margin-top: 16px; }
.tr-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px; }
.tr-label { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-size-label); color: var(--color-text-primary); }
.tr-label svg { color: var(--color-success-normal); }
.tr-text :deep(textarea) { font-size: var(--font-size-body); line-height: 1.7; }
.ex-item { padding-bottom: 4px; }

/* 下载结果 */
.batch-item { margin-top: 4px; padding-bottom: 12px; border-bottom: 1px solid var(--color-border-secondary); }
.batch-item:last-child { border-bottom: none; }
.result-meta { display: flex; gap: 12px; margin-bottom: 12px; }
.cover { width: 72px; height: 96px; object-fit: cover; border-radius: var(--radius-m); flex: none; background: var(--color-fill-primary); }
.meta-txt { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.r-title { font-weight: 600; font-size: var(--font-size-body); color: var(--color-text-primary); line-height: 1.5; word-break: break-word; }
.r-author { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.result video { width: 100%; max-width: 460px; border-radius: var(--radius-m); background: #000; }
.ttl-note { display: flex; align-items: center; gap: 8px; margin: 8px 0 4px; padding: 10px 12px;
  max-width: 460px; border-radius: var(--radius-m); font-size: var(--font-size-meta); line-height: 1.5;
  color: var(--color-warning-normal); background: var(--color-warning-bg);
  border: 1px solid var(--color-warning-normal); }
.ttl-note svg { flex: none; }
.ttl-note b { font-variant-numeric: tabular-nums; }
.result-actions { display: flex; gap: 10px; margin-top: 12px; }

/* 说明卡 */
.notes { align-self: start; }
.tip-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 10px; }
.tip-list li { display: flex; align-items: flex-start; gap: 8px; font-size: var(--font-size-meta); line-height: 1.5; color: var(--color-text-secondary); }
.tip-list li svg { flex: none; margin-top: 2px; color: var(--color-success-normal); }
.note-foot { margin: 0; font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); }
.notes :deep(.el-divider--horizontal) { margin: 14px 0; }

@media (max-width: 860px) {
  .steps { grid-template-columns: 1fr; }
  .grid { grid-template-columns: 1fr; }
}
</style>
