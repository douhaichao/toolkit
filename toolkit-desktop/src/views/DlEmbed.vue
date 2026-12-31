<template>
  <DlGate>
    <div class="dl-embed">
      <!-- 顶部工具条：返回 + 平台名 + 右侧刷新/外部打开 -->
      <div class="bar">
        <el-button text @click="backToHub">
          <template #icon><ChevronLeft :size="20" /></template>{{ t("工作台 ") }}</el-button>
        <div class="bar-title">{{ t(barTitle) }}</div>
        <div class="bar-right">
          <el-button text :disabled="status !== 'ready'" @click="reload">
            <template #icon><RotateCw :size="20" /></template>{{ t("刷新 ") }}</el-button>
          <el-button v-if="!usesChannelsSession" text :disabled="status !== 'ready'" @click="openExternalUrl">
            <template #icon><ExternalLink :size="20" /></template>{{ t("浏览器打开 ") }}</el-button>
        </div>
      </div>

      <div class="body">
        <!-- 原生左侧栏（取代内嵌页自身侧栏）：平台下拉切换 + 图标子功能列表 -->
        <aside class="side">
          <div class="plat" v-click-outside="closeMenu">
            <button type="button" class="plat-switch" @click="menuOpen = !menuOpen">
              <img v-if="platformLogos[navPlatform?.key]" :src="platformLogos[navPlatform.key]" class="plat-brand-logo" alt="" aria-hidden="true" />
              <LayoutGrid v-else :size="20" class="plat-icon" aria-hidden="true" /><span class="plat-name">{{ t(navPlatform?.name || '选择平台') }}</span>
              <ChevronDown :size="20" class="plat-caret" :class="{ open: menuOpen }" />
            </button>
            <div v-if="menuOpen" class="plat-menu">
              <button v-for="p in contentPlatforms" :key="p.key" type="button"
                class="plat-opt" :class="{ on: p.key === navPlatform?.key }" @click="switchPlatform(p)">
                <img v-if="platformLogos[p.key]" :src="platformLogos[p.key]" class="plat-brand-logo" alt="" aria-hidden="true" />
                <LayoutGrid v-else :size="20" aria-hidden="true" />
                <span>{{ t(p.name) }}</span>
              </button>
            </div>
          </div>

          <nav class="side-nav">
            <button v-for="it in (navPlatform?.items || [])" :key="it.view" type="button"
              class="nav-it" :class="{ active: it.view === view, locked: itemLocked(it) }"
              :title="itemLocked(it) ? t('请先在{login}完成登录或绑定', { login: t(navLoginItemName) }) : ''"
              @click="goView(it.view)">
              <span class="ni-ic"><component :is="it.icon" :size="20" :weight="it.view === view ? 'fill' : 'regular'" /></span>
              <span class="ni-label">{{ t(it.name) }}</span>
              <Lock v-if="itemLocked(it)" :size="20" class="ni-lock" />
              <span v-else-if="it.view === view" class="ni-dot" />
            </button>
          </nav>

          <!-- 公共服务：与平台无关，常驻在平台子功能下方 -->
          <template v-if="commonPlatform && !svipBlocked">
            <div class="side-group-title">{{ t(commonPlatform.name) }}</div>
            <nav class="side-nav">
              <button v-for="it in commonPlatform.items" :key="it.view" type="button"
                class="nav-it" :class="{ active: it.view === view }" @click="goView(it.view)">
                <span class="ni-ic"><component :is="it.icon" :size="20" :weight="it.view === view ? 'fill' : 'regular'" /></span>
                <span class="ni-label">{{ t(it.name) }}</span>
                <span v-if="it.view === view" class="ni-dot" />
              </button>
            </nav>
          </template>

          <!-- 各平台登录 / Cookie 状态：点击直达对应登录页 -->
          <section v-if="statusRows.length" class="login-panel" :aria-label="t('登录状态')">
            <div class="lp-head">
              <span class="lp-title">{{ t("登录状态") }}</span>
              <button type="button" class="lp-refresh" :title="t('刷新')" :aria-label="t('刷新')"
                :disabled="status !== 'ready'" @click="refreshLoginStatus">
                <RotateCw :size="16" />
              </button>
            </div>
            <button v-for="row in statusRows" :key="row.loginView" type="button"
              class="lp-row" :class="{ on: row.loginView === view }" @click="openLogin(row)">
              <img v-if="platformLogos[row.platformKey]" :src="platformLogos[row.platformKey]" class="lp-logo" alt="" aria-hidden="true" />
              <span class="lp-name">{{ t(row.name) }}</span>
              <span class="lp-state" :class="row.ok ? 'ok' : (row.unknown ? 'unknown' : 'off')">
                <CheckCircle2 v-if="row.ok" :size="14" aria-hidden="true" />
                <CircleAlert v-else :size="14" aria-hidden="true" />
                {{ row.ok ? t('已登录') : (row.unknown ? t('未知') : t('需登录')) }}
              </span>
            </button>
          </section>
        </aside>

        <!-- 右侧内容区 -->
        <div class="pane">
          <!-- 无权限的平台：卡片与下拉都已隐藏，走到这里只剩旧书签直达。
               给一句中性的「不可用」就够 —— 不提是哪个平台、也不提要什么身份。 -->
          <div v-if="svipBlocked" class="state">
            <div class="err-card">
              <div class="lock-ic"><Lock :size="26" /></div>
              <h3 class="err-title">{{ t("该功能当前不可用") }}</h3>
              <p class="err-msg">{{ t("这个入口在你的账号下未开放，请从工作台选择其他功能。") }}</p>
              <div class="err-actions">
                <el-button type="primary" @click="backToHub">{{ t("返回工作台") }}</el-button>
              </div>
            </div>
          </div>

          <!-- 启动中 -->
          <div v-else-if="status === 'starting'" class="state" v-loading="true"
            :element-loading-text="loadingText" />

          <!-- 首次使用：需下载后端组件包 -->
          <div v-else-if="status === 'need_download'" class="state">
            <div class="err-card">
              <div class="dl-ic"><Download :size="28" /></div>
              <h3 class="err-title">{{ t("首次使用需下载组件") }}</h3>
              <p class="err-msg">{{ t(" 下载工作台的采集/下载引擎（含浏览器自动化与抓包组件）为按需下载， 安装包不再自带。首次使用需下载一次（约 178 MB），之后不再重复下载。 ") }}</p>
              <div class="err-actions">
                <el-button type="primary" @click="startDownload">
                  <template #icon><Download :size="20" /></template>{{ t("下载并安装 ") }}</el-button>
              </div>
              <p class="err-hint">{{ t("组件将安装到本机用户目录，仅在使用下载工作台时用到。") }}</p>
            </div>
          </div>

          <!-- 下载/安装进行中 -->
          <div v-else-if="status === 'downloading'" class="state">
            <div class="err-card">
              <div class="dl-ic"><Download :size="28" /></div>
              <h3 class="err-title">{{ dlPhaseText }}</h3>
              <el-progress :percentage="dlPercent" :stroke-width="12"
                :status="dlPhase === 'done' ? 'success' : ''" style="margin: 14px 0;" />
              <p class="err-msg" v-if="dlPhase === 'download'">
                {{ dlMbDone }} / {{ dlMbTotal }} MB
              </p>
              <p class="err-hint">{{ t("下载中请勿关闭窗口；完成后会自动启动后端。") }}</p>
            </div>
          </div>

          <!-- 启动失败 -->
          <div v-else-if="status === 'error'" class="state">
            <div class="err-card">
              <div class="err-ic"><TriangleAlert :size="28" /></div>
              <h3 class="err-title">{{ t("后端未能启动") }}</h3>
              <p class="err-msg">{{ t(errorMsg) }}</p>
              <div class="err-actions">
                <el-button type="primary" @click="start">{{ t("重试") }}</el-button>
              </div>
              <p class="err-hint">{{ t(" 正式版后端组件为按需下载；若下载失败可点「重试」重新下载。 开发态请确认项目内存在 ") }}<code>toolkit-desktop/sidecar/sidecar.py</code>。
              </p>
            </div>
          </div>

          <!-- 就绪但当前功能被锁：需先完成该平台登录/绑定 -->
          <div v-else-if="status === 'ready' && currentViewLocked" class="state">
            <div class="err-card">
              <div class="lock-ic"><Lock :size="26" /></div>
              <h3 class="err-title">{{ t('请先登录{platform}', { platform: t(platform?.name) }) }}</h3>
              <p class="err-msg">
                {{ t('使用{platform}的其他功能前，请在{login}完成{method}。', { platform: t(platform?.name), login: t(loginItemName), method: t(platform?.key === 'wechat_mp' ? '账号绑定' : '登录 / Cookie 配置') }) }}
              </p>
              <div class="err-actions">
                <el-button type="primary" @click="goView(loginView)">
                  {{ t('前往{login}', { login: t(loginItemName) }) }}
                </el-button>
                <el-button @click="refreshLoginStatus">{{ t("我已完成，刷新") }}</el-button>
              </div>
            </div>
          </div>

          <!-- 就绪：内嵌整套页面（嵌入模式，隐藏其自身侧栏） -->
          <iframe v-else-if="status === 'ready'" ref="frame" class="frame" :src="frameSrc"
            allow="clipboard-read; clipboard-write" @load="authorizeFrame" />
        </div>
      </div>
    </div>
  </DlGate>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ChevronLeft, ChevronDown, RotateCw, ExternalLink, TriangleAlert, Download, Lock, LayoutGrid, CheckCircle2, CircleAlert } from '../icons/index.js'
import { ClickOutside as vClickOutside } from 'element-plus'
import { ElMessage } from 'element-plus'
import DlGate from '../components/DlGate.vue'
import { platformLogos } from '../platformLogos'
import { ensureBackend, sidecarInstalled, downloadSidecar, fetchLoginStatus, authorizeChannelsFrame, revokeChannelsSession } from '../dlSidecar'
import { openExternal } from '../api'
import {
  DL_HUB_PATH, DL_EMBED_PATH, DL_PLATFORMS, findPlatformByView,
  isDlSvipOnlyView, DL_SVIP_ONLY_PLATFORMS, DL_DEFAULT_VIEW, DL_DEFAULT_VIEW_VIP,
  DL_COMMON_PLATFORM_KEY, DL_OPTIONAL_LOGIN_PLATFORMS,
} from '../navCatalog'
import { useUser } from '../store'
import { getBaseUrl, getAsrModel } from '../config'
import { convertFileSrc } from '@tauri-apps/api/core'
import * as localAsr from '../localAsr'
import { useVerifiedSvip } from '../../../toolkit-web/web/src/shared/useVerifiedSvip.mjs'

import { t, locale } from '../i18n'

const props = defineProps({ channelsOnly: Boolean })
const isChannelsView = value => { const key = String(value).trim().split(/[?#]/, 1)[0]; return key === 'channels' || key.startsWith('channels_') }

// 每个平台的「登录/Cookie」入口 view —— 没配好登录，其余子功能一律锁住。
// 公共服务（transcode/proxy/settings）无登录项、登录可选的平台（快手），都不设门禁。
const LOGIN_VIEWS = new Set(['login', 'channels_login', 'dy_login', 'ks_login', 'xhs_login', 'bili_login'])
function loginItemOf(p) {
  return (p?.items || []).find((x) => LOGIN_VIEWS.has(x.view)) || null
}
function platformLoginView(p) {
  if (!p || DL_OPTIONAL_LOGIN_PLATFORMS.includes(p.key)) return null
  return loginItemOf(p)?.view || null
}

const route = useRoute()
const router = useRouter()

const status = ref('idle')  // idle | starting | need_download | downloading | ready | error
const info = ref({ url: '', mode: '', port: 0 })
const errorMsg = ref('')
const frame = ref(null)
const menuOpen = ref(false)
let disposed = false, connectionRevision = 0

// 组件下载进度
const dlPhase = ref('download')   // download | verify | extract | done
const dlDone = ref(0)
const dlTotal = ref(0)
const dlPercent = computed(() => {
  if (dlPhase.value === 'verify') return 100
  if (dlPhase.value === 'extract' || dlPhase.value === 'done') return 100
  if (!dlTotal.value) return 0
  return Math.min(99, Math.floor(dlDone.value / dlTotal.value * 100))
})
const dlMbDone = computed(() => (dlDone.value / 1024 / 1024).toFixed(1))
const dlMbTotal = computed(() => (dlTotal.value / 1024 / 1024).toFixed(1))
const dlPhaseText = computed(() => ({
  download: t("正在下载组件…"), verify: t("正在校验…"), extract: t("正在解压安装…"), done: t("安装完成，正在启动…"),
}[dlPhase.value] || t("正在准备…")))

// ── 平台登录门禁 ──────────────────────────────────────────────
// loginMap：loginView -> 是否已登录/已绑定。未知或未登录都视为未通过。
const loginMap = ref({})
const loginView = computed(() => platformLoginView(platform.value))
const loginItemName = computed(() => {
  const lv = loginView.value
  const it = (platform.value?.items || []).find((x) => x.view === lv)
  return it ? it.name : t("登录")
})
// 当前平台是否解锁：无登录项（公共服务）恒解锁；否则看该平台登录项是否 ok。
const currentUnlocked = computed(() => {
  const lv = loginView.value
  if (!lv) return true
  return loginMap.value[lv] === true
})
// 某个子功能是否被锁：所属平台有登录项、未解锁、且它本身不是登录项。
// 按子功能自己所属的平台判断 —— 侧栏同时列着平台子功能和公共服务，不能只看当前页。
function itemLocked(it) {
  const lv = platformLoginView(findPlatformByView(it.view))
  return !!lv && loginMap.value[lv] !== true && it.view !== lv
}
const currentViewLocked = computed(() => !currentUnlocked.value && view.value !== loginView.value)

// statusMap：loginView -> { ok, unknown }，供侧栏「登录状态」面板展示（含登录可选的平台）。
const statusMap = ref({})
async function refreshLoginStatus() {
  if (!info.value.url) return
  try {
    const channels = usesChannelsSession.value
    const arr = await fetchLoginStatus(info.value.url, { channels, info: info.value })
    // 视频号专用会话只回视频号一项；其余平台的状态仍从普通后端读，侧栏才能完整展示。
    const others = channels ? await fetchLoginStatus(info.value.url).catch(() => []) : []
    const map = {}, rows = {}
    for (const s of [...others, ...arr]) {
      map[s.loginView] = s.ok === true
      rows[s.loginView] = { ok: s.ok === true, unknown: !!s.unknown }
    }
    loginMap.value = map
    statusMap.value = rows
  } catch (_) { /* 忽略：保持旧状态 */ }
}

// 锁定期间轮询后端登录态，用户在内嵌页登录成功后自动解锁（内嵌页跨源，无法直接监听）。
let pollTimer = null
function stopPoll() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } }
function syncPoll() {
  const needPoll = status.value === 'ready' && !!loginView.value && !currentUnlocked.value
  if (needPoll && !pollTimer) {
    pollTimer = setInterval(refreshLoginStatus, 4000)
  } else if (!needPoll) {
    stopPoll()
  }
}
function onWindowFocus() { if (status.value === 'ready') refreshLoginStatus() }

// ── 微信生态（公众号 / 视频号）的可见性 ──────────────────────────────────
// Hub 的卡片已经隐藏了一道，这里再拦一道：旧书签、平台下拉、「打开完整工作台」
// 都能绕过卡片直达 ?view=，只在 Hub 判等于没判。
// 对无权限的账号一律**隐藏**而非灰显，且任何文案都不提「微信」「SVIP」。
const user = useUser()
const { allowed: isSvip } = useVerifiedSvip(user, { token: () => user.token, origin: getBaseUrl })
const visiblePlatforms = computed(() => DL_PLATFORMS.filter(
  (p) => isSvip.value || !DL_SVIP_ONLY_PLATFORMS.includes(p.key)))

// 无 ?view= 时的落地页：VIP 落在抖音，否则「打开完整工作台」会把他直接送进锁屏。
const view = computed(() => String(
  props.channelsOnly
    ? (isChannelsView(String(route.query.view || '')) && findPlatformByView(String(route.query.view)) ? route.query.view : 'channels_login')
    : route.query.view || (isSvip.value ? DL_DEFAULT_VIEW : DL_DEFAULT_VIEW_VIP),
).trim())
const usesChannelsSession = computed(() => props.channelsOnly || isChannelsView(view.value))
const svipBlocked = computed(() => !isSvip.value && (props.channelsOnly || isDlSvipOnlyView(view.value)))
const platform = computed(() => svipBlocked.value ? null : findPlatformByView(view.value))

// ── 原生侧栏：平台下拉 + 平台子功能 + 常驻公共服务 + 登录状态 ─────────────────
const contentPlatforms = computed(() => visiblePlatforms.value.filter((p) => p.key !== DL_COMMON_PLATFORM_KEY))
const commonPlatform = computed(() => visiblePlatforms.value.find((p) => p.key === DL_COMMON_PLATFORM_KEY) || null)

// 打开公共服务（转码/代理/设置）时，侧栏仍保留上一个内容平台的子功能，切回去不用重新选平台。
const LAST_PLATFORM_STORAGE = 'xiats.dl.lastPlatform'
function readLastPlatform() {
  try { return globalThis.sessionStorage?.getItem(LAST_PLATFORM_STORAGE) || '' } catch (_) { return '' }
}
const lastPlatformKey = ref(readLastPlatform())
watch(platform, (p) => {
  if (!p || p.key === DL_COMMON_PLATFORM_KEY) return
  lastPlatformKey.value = p.key
  try { globalThis.sessionStorage?.setItem(LAST_PLATFORM_STORAGE, p.key) } catch (_) { /* 仅是便利项 */ }
}, { immediate: true })
const navPlatform = computed(() => {
  const p = platform.value
  if (p && p.key !== DL_COMMON_PLATFORM_KEY) return p
  const list = contentPlatforms.value
  return list.find((x) => x.key === lastPlatformKey.value) || list[0] || null
})
const navLoginItemName = computed(() => loginItemOf(navPlatform.value)?.name || t("登录"))
// 顶栏标题：内容平台显示平台名；公共服务显示具体功能（视频转码 / 代理设置 / 系统设置）
const barTitle = computed(() => {
  const p = platform.value
  if (p?.key === DL_COMMON_PLATFORM_KEY) return p.items.find((it) => it.view === view.value)?.name || p.name
  return p?.name || '全能下载工作台'
})

// 只展示已读到状态的平台；非 SVIP 的列表本身不含公众号/视频号。侧栏窄，用平台短名。
const STATUS_NAMES = { wechat_mp: '公众号', wechat_channels: '视频号', douyin: '抖音', kuaishou: '快手', xhs: '小红书', bilibili: 'B站' }
const statusRows = computed(() => {
  if (!info.value.url || svipBlocked.value) return []
  return contentPlatforms.value.flatMap((p) => {
    const it = loginItemOf(p)
    const s = it && statusMap.value[it.view]
    return s ? [{ platformKey: p.key, name: STATUS_NAMES[p.key] || p.name, loginView: it.view, ok: s.ok, unknown: s.unknown }] : []
  })
})
function openLogin(row) {
  if (row.loginView === view.value) return
  // 视频号登录走受保护的专用会话，其余平台回到普通内嵌页
  const path = isChannelsView(row.loginView) ? '/dl/channels' : DL_EMBED_PATH
  router.push({ path, query: { view: row.loginView } })
}

// 内嵌地址：带 ?embed=1 让后端前端进入嵌入模式（隐藏其自身侧栏），hash 定位到具体子功能
let connectionLocale = locale.value
watch(() => info.value.url, () => { connectionLocale = locale.value }, { flush: 'sync' })
const frameSrc = computed(() => {
  if (!info.value.url) return ''
  if (usesChannelsSession.value) return info.value.channelsUrl ? info.value.channelsUrl + '?embed=1&locale=' + connectionLocale + '&parentOrigin=' + encodeURIComponent(location.origin) + '#' + view.value : ''
  const base = info.value.url.endsWith('/') ? info.value.url : info.value.url + '/'
  return base + '?embed=1&locale=' + connectionLocale + '&parentOrigin=' + encodeURIComponent(location.origin) + (view.value ? '#' + view.value : '')
})

const loadingText = computed(() => t("正在启动本机后端…首次需加载采集/代理组件，请稍候"))

async function attachBackend(ticket) {
  const channelsRequest = usesChannelsSession.value
  const res = await ensureBackend(channelsRequest ? { channels: true } : undefined)
  if (disposed || ticket !== connectionRevision || svipBlocked.value) {
    if (channelsRequest) await revokeChannelsSession(res)
    return false
  }
  if (channelsRequest && (!res.channelsUrl || !res.channelsCapability)) throw Error(t("无法核验专用服务权限，请返回工作台重试"))
  info.value = res
  await refreshLoginStatus()
  if (disposed || ticket !== connectionRevision || svipBlocked.value) return false
  status.value = 'ready'
  return true
}

function syncFrameLocale() {
  if (!frame.value?.contentWindow || !frameSrc.value) return
  const target = new URL(frameSrc.value)
  if (target.hostname !== '127.0.0.1' || target.protocol !== 'http:') return
  frame.value.contentWindow.postMessage({ type: 'xiats:locale', locale: locale.value }, target.origin)
}
watch(locale, syncFrameLocale)

async function authorizeFrame() {
  syncFrameLocale()
  if (!usesChannelsSession.value || disposed || svipBlocked.value || !frame.value) return
  try { await authorizeChannelsFrame(frame.value, info.value) }
  catch (e) { if (!disposed) { errorMsg.value = String(e?.message || e); status.value = 'error' } }
}

async function start() {
  // 被 SVIP 门禁挡住时不启动后端：sidecar 首次要下 178MB，为一个打不开的页面下这一趟没道理
  if (svipBlocked.value) { status.value = 'idle'; return }
  const ticket = ++connectionRevision
  status.value = 'starting'
  errorMsg.value = ''
  try {
    // 先看后端组件是否就绪；未安装且无本地源（开发/旧包）时，引导下载
    const inst = await sidecarInstalled()
    if (disposed || ticket !== connectionRevision || svipBlocked.value) return
    if (!inst.installed && !inst.has_local_source) {
      status.value = 'need_download'
      return
    }
    await attachBackend(ticket)
  } catch (e) {
    errorMsg.value = String(e?.message || e || t("未知错误"))
    status.value = 'error'
  }
}

async function startDownload() {
  if (disposed || svipBlocked.value) return
  const ticket = ++connectionRevision
  status.value = 'downloading'
  dlPhase.value = 'download'
  dlDone.value = 0
  dlTotal.value = 0
  try {
    await downloadSidecar((p) => {
      if (!p) return
      dlPhase.value = p.phase || dlPhase.value
      if (typeof p.downloaded === 'number') dlDone.value = p.downloaded
      if (typeof p.total === 'number' && p.total > 0) dlTotal.value = p.total
    })
    // 下载安装成功 → 启动后端
    if (disposed || ticket !== connectionRevision || svipBlocked.value) return
    await attachBackend(ticket)
  } catch (e) {
    errorMsg.value = t("组件下载/安装失败：") + String(e?.message || e || t("未知错误"))
    status.value = 'error'
  }
}

function backToHub() { router.push(DL_HUB_PATH) }
async function goView(v) {
  if (v === view.value) return
  if (itemLocked({ view: v })) {
    await refreshLoginStatus()   // 可能刚在内嵌页登录完，点的瞬间实时复查一次
    if (itemLocked({ view: v })) {
      ElMessage.warning(t('请先在{login}完成登录或绑定', { login: t(loginItemName.value) }))
      return
    }
  }
  // 视频号专用页只承载视频号子功能；从侧栏点公共服务等其它功能时回到普通内嵌页
  const path = props.channelsOnly && isChannelsView(v) ? '/dl/channels' : DL_EMBED_PATH
  router.push({ path, query: { view: v } })
}
function switchPlatform(p) {
  if (DL_SVIP_ONLY_PLATFORMS.includes(p.key) && !isSvip.value) return
  menuOpen.value = false
  const first = p.items[0]
  if (first && first.view !== view.value) {
    router.push({ path: p.key === 'wechat_channels' ? '/dl/channels' : DL_EMBED_PATH, query: { view: first.view } })
  }
}
function closeMenu() { menuOpen.value = false }

function reload() {
  if (frame.value) {
    // eslint-disable-next-line no-self-assign
    frame.value.src = frameSrc.value
  }
}

async function openExternalUrl() {
  if (!frameSrc.value) return
  const target = new URL(frameSrc.value)
  target.searchParams.set('locale', locale.value)
  try { await openExternal(target.href) } catch (_) { /* 忽略 */ }
}

// 后端就绪后，切换子功能只需更新 iframe（跨源无法直接操作 contentWindow，故整体重载到新 hash）。
// 同时刷新登录态：换平台/换功能时重新判断门禁。
watch(view, async (nextView, previousView) => {
  // 普通工作台切入/切出视频号时，在公开 sidecar 与受保护会话之间切换。
  if (!props.channelsOnly && isChannelsView(nextView) !== isChannelsView(previousView)) {
    const previousInfo = info.value
    connectionRevision++
    stopPoll()
    info.value = { url: '', mode: '', port: 0 }
    loginMap.value = {}
    status.value = 'idle'
    if (previousInfo.channelsCapability) await revokeChannelsSession(previousInfo).catch(() => {})
    if (!disposed && !svipBlocked.value) await start()
    return
  }
  // 从 SVIP 锁屏切回可用平台：start() 当时提前返回过（status 停在 idle），这里补启动，
  // 否则右侧会一直空着 —— 用户以为点了没反应。
  if (status.value === 'idle' && !svipBlocked.value) { start(); return }
  if (status.value !== 'ready') return
  refreshLoginStatus()
  if (!currentViewLocked.value) reload()
})

// 门禁状态一变就调整轮询（未解锁时轮询，解锁后停）。
watch([status, loginView, currentUnlocked], syncPoll)
watch(svipBlocked, blocked => {
  if (!blocked) { if (status.value === 'idle') start(); return }
  connectionRevision++
  if (info.value.channelsCapability) revokeChannelsSession(info.value).catch(() => {})
  info.value = { url: '', mode: '', port: 0 }
  status.value = 'idle'
})

// 批量转文本桥：内嵌下载页（本机另一端口，跨源）请求把已下载的视频转成文字，这里用本机 Whisper
// （localAsr，WebView 内运行）逐条转写——不占服务器、不用任何 Key。只认当前 iframe 发来、
// 来源与 iframe 地址一致的消息，只接受视频文件路径；同一文件重复请求合并成一次，整体串行。
const ASR_VIDEO = /\.(mp4|mov|m4v|mkv|flv|webm|ts)$/i
const asrJobs = new Map()
let asrChain = Promise.resolve()
function frameOrigin() { try { return new URL(frameSrc.value).origin } catch (_) { return '' } }
function localAsrModel() { const m = getAsrModel(); return m.startsWith('local:') ? m.slice(6) : 'Xenova/whisper-base' }
function transcribeLocal(path, onProgress) {
  if (!asrJobs.has(path)) {
    const job = asrChain.then(() => localAsr.transcribe(convertFileSrc(path), onProgress, { model: localAsrModel() }))
    asrChain = job.catch(() => {})
    asrJobs.set(path, job)
    job.then(() => asrJobs.delete(path), () => asrJobs.delete(path))
  }
  return asrJobs.get(path)
}
function onFrameMessage(event) {
  const target = frame.value?.contentWindow
  if (!target || event.source !== target || !event.origin || event.origin !== frameOrigin()) return
  const data = event.data || {}
  const reply = message => { try { target.postMessage(message, event.origin) } catch (_) { /* iframe 已换页 */ } }
  if (data.type === 'tk-asr-hello') { reply({ type: 'tk-asr-ready', v: 1 }); return }
  if (data.type !== 'tk-asr-request') return
  const id = String(data.id || ''), path = String(data.path || '')
  if (!id) return
  if (!ASR_VIDEO.test(path)) { reply({ type: 'tk-asr-result', id, error: t("不是可转写的视频文件") }); return }
  transcribeLocal(path, text => reply({ type: 'tk-asr-progress', id, text }))
    .then(text => reply({ type: 'tk-asr-result', id, text: text || '' }),
      e => reply({ type: 'tk-asr-result', id, error: String(e?.message || e || t("本机转写失败")) }))
}

onMounted(() => {
  start()
  window.addEventListener('focus', onWindowFocus)
  window.addEventListener('message', onFrameMessage)
})
onUnmounted(() => {
  disposed = true
  connectionRevision++
  if (info.value.channelsCapability) revokeChannelsSession(info.value).catch(() => {})
  stopPoll()
  window.removeEventListener('focus', onWindowFocus)
  window.removeEventListener('message', onFrameMessage)
})
</script>

<style scoped>
.dl-embed { display: flex; flex-direction: column; height: 100%; min-height: 100vh; }
.bar {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 16px; border-bottom: 1px solid var(--color-border-primary);
  background: var(--color-fill-white, #fff); flex-shrink: 0;
}
.bar-title { font-size:var(--font-card-title); font-weight: 600; color: var(--color-text-primary); }
.bar-right { margin-left: auto; display: flex; align-items: center; gap: 4px; }

.body { flex: 1; display: flex; min-height: 0; }

/* ── 原生左侧栏（复刻内嵌应用的侧栏观感） ───────────────────────────── */
.side {
  width: 216px; flex-shrink: 0;
  border-right: 1px solid var(--color-border-primary);
  background: var(--color-fill-white, #fff);
  display: flex; flex-direction: column;
  padding: 14px 12px; gap: 6px; overflow-y: auto;
}

/* 平台切换下拉 */
.plat { position: relative; }
.plat-switch {
  width: 100%; display: flex; align-items: center; gap: 8px;
  padding: 8px 10px; border-radius: var(--radius-m); cursor: pointer;
  background: transparent; border: 1px solid transparent; font: inherit;
  color: var(--color-text-tertiary);
}
.plat-switch:hover { background: var(--color-list-hover); }
.plat-name { flex: 1; text-align: left; font-size: var(--font-menu); font-weight: 500; letter-spacing: .3px; }
.plat-caret { color: var(--color-text-quaternary); transition: transform .15s; }
.plat-caret.open { transform: rotate(180deg); }
.plat-menu {
  position: absolute; top: calc(100% + 4px); left: 0; right: 0; z-index: 20;
  background: #fff; border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-m); box-shadow: 0 8px 24px rgba(16, 24, 40, .12);
  padding: 4px; display: flex; flex-direction: column; gap: 1px;
}
.plat-opt {
  display: flex; align-items: center; gap: 8px;
  text-align: left; font: inherit; font-size: var(--font-menu); cursor: pointer;
  padding: 8px 10px; border: none; background: transparent; border-radius: 6px;
  color: var(--color-text-secondary);
 font-weight: 500;}
.plat-opt:hover { background: var(--color-list-hover); color: var(--color-text-primary); }
.plat-opt.on { color: #6941c6; font-weight: 600; background: #f0ebff; }

/* 子功能列表 */
.side-nav { display: flex; flex-direction: column; gap: 3px; margin-top: 4px; }
.nav-it {
  display: flex; align-items: center; gap: 11px; width: 100%;
  padding: 10px 12px; border-radius: 10px; cursor: pointer; font: inherit;
  border: none; background: transparent; text-align: left;
  color: var(--color-text-secondary);
  transition: background .15s, color .15s;
}
.nav-it:hover { background: var(--color-list-hover); color: var(--color-text-primary); }
.plat-icon { color:var(--color-nav-icon); flex:none; }
.plat-brand-logo { display: block; width: 24px; height: 24px; object-fit: contain; flex: none; }
.plat-opt > span { flex: 1; }
.ni-ic { display: inline-flex; align-items: center; justify-content: center; color: var(--color-nav-icon); flex: none; }
.ni-label { flex:1; font-size:var(--font-menu); line-height:var(--line-menu); font-weight:inherit; }
.ni-dot { width: 8px; height: 8px; border-radius: 999px; background: #6941c6; flex: none; }
/* 锁定态：灰化、禁点、右侧小锁 */
.nav-it.locked { opacity: .5; cursor: not-allowed; }
.nav-it.locked:hover { background: transparent; color: var(--color-text-secondary); }
.nav-it.locked:hover .ni-ic { color: var(--color-text-tertiary); }
.ni-lock { color: var(--color-text-quaternary); flex: none; }
/* 选中态：浅绿实底胶囊 + 绿字绿图标（对齐截图观感） */
.nav-it.active { background: #f0ebff; color: #6941c6; font-weight: 600; }
.nav-it.active .ni-ic { color: #6941c6; }

/* 公共服务分组：纯分组标题，不加装饰图标 */
.side-group-title {
  margin: 14px 12px 2px; padding-top: 12px;
  border-top: 1px solid var(--color-border-primary);
  font-size: var(--font-meta); line-height: 1.5; font-weight: 500;
  color: var(--color-text-tertiary);
}

/* 登录状态面板：沉到侧栏底部 */
.login-panel {
  margin-top: auto; padding: 12px 4px 0;
  border-top: 1px solid var(--color-border-primary);
  display: flex; flex-direction: column; gap: 2px;
}
.lp-head { display: flex; align-items: center; justify-content: space-between; padding: 0 8px 4px; }
.lp-title { font-size: var(--font-meta); font-weight: 500; color: var(--color-text-tertiary); }
.lp-refresh {
  display: inline-flex; align-items: center; justify-content: center;
  width: 28px; height: 28px; border-radius: 6px; border: none; background: transparent;
  color: var(--color-nav-icon); cursor: pointer;
}
.lp-refresh:hover:not(:disabled) { background: var(--color-list-hover); }
.lp-refresh:disabled { opacity: .4; cursor: default; }
.lp-row {
  display: flex; flex-wrap: wrap; align-items: center; gap: 2px 8px; width: 100%;
  padding: 6px 8px; border: none; border-radius: 8px; background: transparent;
  font: inherit; text-align: left; cursor: pointer; color: var(--color-text-secondary);
}
.lp-row:hover { background: var(--color-list-hover); }
.lp-row.on { background: #f0ebff; }
.lp-logo { width: 18px; height: 18px; object-fit: contain; flex: none; }
.lp-name { flex: 1; min-width: 0; font-size: var(--font-meta); line-height: 1.5; }
.lp-state {
  display: inline-flex; align-items: center; gap: 3px; flex: none; margin-left: auto;
  font-size: var(--font-meta); line-height: 1.5; font-weight: 500;
}
.lp-state.ok { color: #2f7613; }
.lp-state.off { color: #8a6108; }
.lp-state.unknown { color: var(--color-text-tertiary); }

.pane { flex: 1; display: flex; flex-direction: column; min-width: 0; }
.state { flex: 1; min-height: 360px; display: flex; align-items: center; justify-content: center; }
.frame { flex: 1; width: 100%; border: 0; background: #fff; }

.err-card {
  max-width: 520px; text-align: center;
  background: var(--color-fill-white, #fff);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg); padding: 32px 28px;
  box-shadow: 0 8px 28px rgba(31, 45, 80, .08);
}
.err-ic {
  width: 56px; height: 56px; border-radius: var(--radius-lg); margin: 0 auto 16px;
  display: flex; align-items: center; justify-content: center;
  background: var(--color-warning-bg, #f7f2e7); color: var(--color-warning-normal, #af7b0b);
}
.dl-ic {
  width: 56px; height: 56px; border-radius: var(--radius-lg); margin: 0 auto 16px;
  display: flex; align-items: center; justify-content: center;
  background: #eaf1ff; color: #2563eb;
}
.lock-ic {
  width: 56px; height: 56px; border-radius: var(--radius-lg); margin: 0 auto 16px;
  display: flex; align-items: center; justify-content: center;
  background: var(--color-warning-bg, #f7f2e7); color: var(--color-warning-normal, #af7b0b);
}
.err-title { font-size: var(--font-card-title); font-weight: 700; color: var(--color-text-primary); margin: 0 0 8px; }
.err-msg { font-size: var(--font-meta); line-height: 1.7; color: var(--color-text-secondary); margin: 0 0 18px; word-break: break-all; }
.err-actions { margin-bottom: 14px; }
.err-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); line-height: 1.7; margin: 0; }
.err-hint code { background: #f2f3f5; padding: 1px 6px; border-radius: 4px; font-size: var(--font-meta); }
</style>
