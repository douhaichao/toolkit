<template>
  <DlGate>
    <div class="page">
      <header class="page-head">
        <div>
          <h2 class="title">{{ $t("全能下载工作台") }}</h2>
          <p class="subtitle">
            {{ $t(subtitle) }}
          </p>
        </div>
        <el-button type="primary" @click="openFull">
          <template #icon><LayoutGrid :size="20" /></template>{{ $t("打开完整工作台") }}
        </el-button>
      </header>

      <!-- 各平台登录 / Cookie 状态：点击直达对应平台登录页 -->
      <div class="loginbar">
        <span class="lb-label">{{ $t("登录状态") }}</span>
        <template v-if="statusLoading">
          <span class="lb-hint">{{ $t("正在读取本机后端登录状态…") }}</span>
        </template>
        <template v-else-if="loginRows.length">
          <button v-for="r in visibleLoginRows" :key="r.key" type="button"
            class="lb-chip" :class="{ ok: r.ok, unknown: r.unknown }" @click="goLogin(r)"
            :title="r.ok ? $t(&quot;已登录，点击管理&quot;) : $t(&quot;未登录，点击去登录&quot;)">
            <span class="lb-dot" />
            <img v-if="platformLogoForView(r.loginView)" class="lb-platform-logo" :src="platformLogoForView(r.loginView)" alt="" aria-hidden="true" />
            <span class="lb-name">{{ $t(r.name) }}</span>
            <span class="lb-state">{{ r.unknown ? $t("未知") : (r.ok ? $t("已登录") : $t("未登录")) }}</span>
          </button>
          <el-button text size="small" :loading="statusLoading" @click="loadStatus">
            <template #icon><RotateCw :size="20" /></template>{{ $t("刷新") }}
          </el-button>
        </template>
        <template v-else>
          <span class="lb-hint">{{ $t(statusHint) }}</span>
          <el-button text size="small" @click="loadStatus">{{ $t("重试") }}</el-button>
        </template>
      </div>

      <!-- 下载目录设置：以此为准，后端每次启动自动下发，各平台下载都落到这里 -->
      <div class="dl-setting">
        <span class="ds-ic" :class="'vt-green'"><FolderDown :size="20" /></span>
        <div class="ds-body">
          <div class="ds-title">{{ $t("下载目录") }}</div>
          <div class="ds-path" :class="{ empty: !downloadDir }">
            {{ downloadDir || $t("未设置 · 使用后端默认目录（应用数据目录下的 data/…）") }}
          </div>
        </div>
        <div class="ds-actions">
          <el-button size="small" :loading="picking" @click="chooseDir">{{ $t("选择目录") }}</el-button>
          <el-button size="small" :disabled="!downloadDir" @click="clearDir">{{ $t("恢复默认") }}</el-button>
        </div>
      </div>

      <section v-for="g in visibleGroups" :key="g.key" class="grp">
        <div class="grp-head">
          <h3 class="grp-name">{{ $t(g.name) }}</h3>
          <span class="grp-desc">{{ $t(g.desc) }}</span>
        </div>
        <div class="grid">
          <button v-for="t in g.tools" :key="t.view" type="button"
            class="tool" :class="'vc-' + t.color" @click="open(t)">
            <span v-if="platformLogoForView(t.view)" class="platform-logo-tile">
              <img :src="platformLogoForView(t.view)" alt="" aria-hidden="true" />
            </span>
            <span v-else class="vtile tile" :class="'vt-' + t.color">
              <component :is="t.icon" :size="32" weight="fill" />
            </span>
            <span class="t-name">{{ $t(t.name) }}</span>
            <span class="t-desc">{{ $t(t.desc) }}</span>
          </button>
        </div>
      </section>

      <!-- 免责声明：放页尾常驻，不做成可关闭的提示 —— 关掉就等于没声明过 -->
      <footer class="disclaimer">
        <span class="dc-ic"><Info :size="20" /></span>
        <div>
          <div class="dc-title">{{ $t("免责声明") }}</div>
          <p class="dc-body">
            {{ $t("本批量下载功能仅供采集你本人在各平台账号内的数据使用（如你自己发布的内容、你自己账号下的数据）， 不得用于采集他人内容，不得作为商业软件对外提供或用于任何商业用途。 使用者应自行遵守各平台的用户协议及相关法律法规，因违规使用产生的一切后果由使用者自行承担。") }}
          </p>
          <p class="dc-body platform-attribution">{{ $t("平台标志归对应平台所有。快手图片来源：快手网站（kuaishou.com）。") }}</p>
        </div>
      </footer>
    </div>
  </DlGate>
</template>

<script setup>
import { t as uiText } from '../i18n/index.js'

// 全能下载工作台 Hub：把内嵌后端的各功能页按平台分组平铺成卡片，点击进入 /dl/embed。
// 目录数据来自 navCatalog.js 的 DL_GROUPS，与侧栏共用一处定义。
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from '../i18n/messages.js'
import { LayoutGrid, FolderDown, RotateCw, Info } from '../icons/index.js'
import { DL_GROUPS as groups, DL_EMBED_PATH, isDlSvipOnlyView } from '../navCatalog'
import { getDlDownloadDir, setDlDownloadDir, getBaseUrl } from '../config'
import { backendStatus, ensureBackend, saveBackendSettings, fetchLoginStatus, revokeChannelsSession } from '../dlSidecar'
import { useVerifiedSvip } from '../../../toolkit-web/web/src/shared/useVerifiedSvip.mjs'
import { useUser } from '../store'
import DlGate from '../components/DlGate.vue'
import { platformLogoForView } from '../platformLogos'

const router = useRouter()
const user = useUser()

// 微信生态只对服务端确认的有效 SVIP 展示。
const { allowed: isSvip, refresh: refreshSvip } = useVerifiedSvip(user, { token: () => user.token, origin: getBaseUrl })
const hidden = (view) => !isSvip.value && isDlSvipOnlyView(view)
const isChannelsView = view => view === 'channels' || view.startsWith('channels_')

const visibleGroups = computed(() => groups
  .map((g) => ({ ...g, tools: g.tools.filter((t) => !hidden(t.view)) }))
  .filter((g) => g.tools.length))          // 整组被滤空（微信生态）就连标题一起不渲染

// 普通工作台说明只包含在这里可见的平台。
const subtitle = computed(() => (isSvip.value
  ? uiText("微信公众号 / 微信视频号 / 抖音 / 快手 / 小红书 / B站 的批量采集与下载，")
  : uiText("抖音 / 快手 / 小红书 / B站 的批量采集与下载，"))
  + uiText("全程在你本机运行，登录 Cookie 也只存在本机。点任意卡片进入对应功能。"))

const downloadDir = ref(getDlDownloadDir())
const picking = ref(false)

// 各平台登录状态（顶部展示）。进入工作台时顺带把本机后端预热，读一次状态。
// 后端返回的是全部平台，微信两项要按身份滤掉再渲染 —— 否则卡片藏了、状态条却把它露出来。
const loginRows = ref([])
const visibleLoginRows = computed(() => loginRows.value.filter((r) => !hidden(r.loginView)))
const statusLoading = ref(false)
const statusHint = ref('本机后端未启动，进入任一功能后会自动启动')
let disposed = false
onBeforeUnmount(() => { disposed = true })

async function loadStatus() {
  statusLoading.value = true
  try {
    const info = await ensureBackend()   // 预热后端（幂等；已在运行则秒回）
    loginRows.value = await fetchLoginStatus(info.url)
    if (await refreshSvip() && !disposed) {
      let channelsInfo
      try {
        channelsInfo = await ensureBackend({ channels: true })
        const rows = await fetchLoginStatus(channelsInfo.url, { channels: true, info: channelsInfo })
        if (isSvip.value && !disposed) loginRows.value.push(...rows)
      } catch (_) {
        if (isSvip.value) loginRows.value.push({ key: 'channels', name: '视频号', loginView: 'channels_login', unknown: true })
      } finally { if (channelsInfo) await revokeChannelsSession(channelsInfo).catch(() => {}) }
    }
  } catch (e) {
    loginRows.value = []
    statusHint.value = uiText("读取登录状态失败：") + (e?.message || e)
  } finally {
    statusLoading.value = false
  }
}

function goLogin(r) {
  open({ view: r.loginView })
}

onMounted(loadStatus)

function inTauri() {
  return typeof window !== 'undefined' && !!window.__TAURI_INTERNALS__
}

// 若后端已在运行，立即把新目录下发过去（否则等下次启动时由 ensureBackend 自动下发）
async function pushToBackendIfRunning() {
  try {
    const st = await backendStatus()
    if (st?.running && st.url) await saveBackendSettings(st.url, { download_dir: downloadDir.value })
  } catch (_) { /* 忽略 */ }
}

async function chooseDir() {
  if (!inTauri()) {
    ElMessage.info(uiText("网页预览模式无法选择目录，请在桌面端使用"))
    return
  }
  picking.value = true
  try {
    const { open } = await import('@tauri-apps/plugin-dialog')
    const picked = await open({ directory: true, multiple: false, title: uiText("选择下载目录") })
    if (typeof picked === 'string' && picked) {
      downloadDir.value = picked
      setDlDownloadDir(picked)
      await pushToBackendIfRunning()
      ElMessage.success(uiText("下载目录已设置"))
    }
  } catch (e) {
    ElMessage.error(uiText("选择目录失败：") + (e?.message || e))
  } finally {
    picking.value = false
  }
}

async function clearDir() {
  downloadDir.value = ''
  setDlDownloadDir('')
  await pushToBackendIfRunning()
  ElMessage.success(uiText("已恢复为后端默认目录"))
}

function open(t) {
  if (hidden(t.view)) return
  router.push({ path: isChannelsView(t.view) ? '/dl/channels' : DL_EMBED_PATH, query: { view: t.view } })
}
function openFull() {
  router.push({ path: DL_EMBED_PATH })
}
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 1440px; }
.page-head { margin-bottom: var(--space-xl); display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 680px; line-height: 1.6; }

/* 各平台登录状态条 */
.loginbar {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  padding: 10px 14px; margin-bottom: 16px;
  background: var(--color-fill-white, #fff);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg);
  box-shadow: none;
}
.lb-label { font-size: var(--font-label); font-weight: 600; color: var(--color-text-secondary); margin-right: 4px; }
.lb-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.lb-chip {
  display: inline-flex; align-items: center; gap: 6px; cursor: pointer; font: inherit;
  padding: 4px 10px; border-radius: var(--radius-pill);
  border: 1px solid var(--color-border-secondary); background: var(--color-fill-white, #fff);
  transition: border-color .15s, background .15s;
}
.lb-chip:hover { border-color: #c7d2fe; background: #f7f9ff; }
.lb-dot { width: 7px; height: 7px; border-radius: 999px; background: var(--color-text-quaternary); flex: none; }
.lb-chip.ok .lb-dot { background: var(--color-success-normal, #2f7613); }
.lb-chip:not(.ok):not(.unknown) .lb-dot { background: var(--color-warning-normal, #af7b0b); }
.lb-name { font-size: var(--font-meta); color: var(--color-text-primary); }
.lb-platform-logo { width: 20px; height: 20px; object-fit: contain; flex: none; }
.lb-state { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.lb-chip.ok .lb-state { color: var(--color-success-normal, #2f7613); }

/* 下载目录设置卡 */
.dl-setting {
  display: flex; align-items: center; gap: 12px;
  padding: 14px 16px; margin-bottom: 24px;
  background: var(--color-fill-white, #fff);
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg);
  box-shadow: none;
}
.ds-ic {
  width: 56px; height: 56px; border-radius: 50%; flex-shrink: 0; color: #fff;
  display: inline-flex; align-items: center; justify-content: center;
}
.ds-body { flex: 1; min-width: 0; }
.ds-title { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); }
.ds-path {
  font-size: var(--font-meta); color: var(--color-text-secondary); margin-top: 2px;
  word-break: break-all; line-height: 1.5;
}
.ds-path.empty { color: var(--color-text-tertiary); }
.ds-actions { flex-shrink: 0; display: flex; gap: 8px; }

.grp { margin-bottom: 26px; }
.grp-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
.grp-name { font-size: var(--font-section-title); font-weight: 700; margin: 0; line-height: 1.2; padding-left: 10px; border-left: 3px solid #2563eb; }
.grp-desc { font-size: var(--font-meta); color: var(--color-text-tertiary); }

.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(212px, 1fr)); gap: 20px; }
.tool {
  display: flex; flex-direction: column; align-items: flex-start; gap: 0;
  padding: 24px; text-align: left; font: inherit; cursor: pointer;
  border: 1px solid #1018280f; border-radius: 16px;
  box-shadow: none;
  transition: transform .16s, box-shadow .16s;
}
.tool:hover { border-color: #d6c8f2; box-shadow: 0 4px 16px rgba(31, 45, 80, .05); }
.tile { width: 56px; height: 56px; border-radius: 50%; color: #fff; margin-bottom: 12px; }
.platform-logo-tile { display: flex; align-items: center; justify-content: center; width: 56px; height: 56px; margin-bottom: 12px; flex: none; }
.platform-logo-tile img { display: block; width: 100%; height: 100%; object-fit: contain; }
.t-name { font-size: var(--font-card-title); font-weight: 600; color: var(--color-text-primary); }
.t-desc { font-size: var(--font-body); line-height: var(--line-body); color: var(--color-text-secondary); margin-top: 8px;  font-weight: 400;}

/* 免责声明 */
.disclaimer {
  display: flex; gap: 10px; margin-top: 8px; padding: 14px 16px;
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-lg);
  background: var(--color-fill-primary, #f7f8fa);
}
.dc-ic { color: var(--color-text-tertiary); flex: none; margin-top: 1px; }
.dc-title { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 4px; }
.dc-body { font-size: var(--font-meta); line-height: 1.75; color: var(--color-text-tertiary); margin: 0; }
.platform-attribution { margin-top: 8px; }
</style>
