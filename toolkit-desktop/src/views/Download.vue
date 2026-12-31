<template>
  <div class="page" :class="{ embedded }">
    <header v-if="!embedded" class="page-head">
      <h2 class="title">{{ $t("一键下载") }}</h2>
      <p class="subtitle">{{ $t("粘贴分享链接（每行一条），自动识别平台，批量保存视频到本地。") }}</p>
    </header>

    <el-card class="form-card" shadow="never">
      <div class="platform-strip" :aria-label="$t(&quot;支持的平台&quot;)">
        <span v-for="platform in visiblePlatforms" :key="platform.id" :data-download-platform="platform.id" :class="{ detected: detectedIds.has(platform.id) }">
          <img :src="downloadLogos[platform.id]" alt="" aria-hidden="true" />{{ $t(platform.label) }}
        </span>
      </div>
      <el-input v-model="url" :disabled="running" type="textarea" :rows="4" resize="none" class="selectable"
        :placeholder="$t(&quot;粘贴分享链接，每行一条，一次最多 {p0} 条，例如 https://v.douyin.com/xxxx/&quot;, { p0: MAX_BATCH })" />

      <div class="actions">
        <el-button type="primary" size="large" :loading="running" :disabled="running || !url.trim()"
          @click="runBatch()">
          <template #icon><Download :size="20" /></template>
          {{ $t("批量视频下载") }}
        </el-button>
        <span class="hint" role="status">{{ $t(inputHint) }} {{ $t("· 按套餐计费") }}</span>
      </div>
    </el-card>

    <el-card v-if="items.length" class="result-card" shadow="never">
      <div class="res-head">
        <span class="res-title">
          <CircleCheck :size="20" />
          {{ $t("下载结果") }}
          <span class="stat">{{ $t("共") }} {{ items.length }} {{ $t("条 · 成功") }} {{ successCount }}<template v-if="failCount"> {{ $t("· 失败") }} {{ failCount }}</template></span>
        </span>
        <div class="res-actions">
          <el-button v-if="running" size="small" @click="stopBatch">{{ $t("停止") }}</el-button>
        </div>
      </div>

      <div v-for="(item, i) in items" :key="i" class="item">
        <div class="item-head">
          <span class="no">{{ i + 1 }}</span>
          <span v-if="item.platformLabel" class="plat">{{ $t(item.platformLabel) }}</span>
          <span class="link selectable" :title="item.url">{{ item.title || item.url }}</span>
          <el-tag v-if="item.status === 'success'" size="small" type="success" effect="light">{{ $t("已保存") }}</el-tag>
          <el-tag v-else-if="item.status === 'failed'" size="small" type="danger" effect="light">{{ $t("失败") }}</el-tag>
          <el-tag v-else-if="item.status === 'skipped'" size="small" type="info" effect="light">{{ $t("已停止") }}</el-tag>
          <template v-if="item.status === 'success'">
            <el-button size="small" link @click="preview(item)">{{ $t("预览") }}</el-button>
            <el-button size="small" link type="primary" @click="openFolder(item)">{{ $t("打开所在文件夹") }}</el-button>
          </template>
        </div>
        <div v-if="item.status === 'running' || item.status === 'pending'" class="parsing">
          <RefreshCw v-if="item.status === 'running'" :size="20" class="spin" /><span>{{ $t(item.progress) || $t("排队中…") }}</span>
        </div>
        <div v-else-if="item.status === 'failed' || item.status === 'skipped'" class="fail" :class="{ muted: item.status === 'skipped' }">
          <CircleX :size="20" /> {{ $t(item.error) }}
        </div>
        <div v-else class="saved">
          <span v-if="item.result?.nickname">{{ $t("作者：") }}{{ item.result.nickname }}</span>
          <span v-if="item.result?.size">{{ $t("大小：") }}{{ prettySize(item.result.size) }}</span>
          <span class="saved-path selectable">{{ $t("已保存到：") }}{{ item.savedPath }}</span>
        </div>
      </div>
      <video v-if="previewUrl" :src="previewUrl" controls class="preview" />
    </el-card>
    <p v-if="creationEnabled && catalogWarning" role="alert" class="hint">{{ $t(catalogWarning) }}</p>
    <DownloadAssetsPanel v-if="creationEnabled && downloadIdentity && registry" :records="downloadRecords" :identity="downloadIdentity" :registry="registry" :client="creationClient" :inspect="inspectFile" :list-media="listMediaForCreation" @attached="attachedProject=$event.id" />
    <el-button v-if="creationEnabled && attachedProject" class="open-project" @click="router.push(`/projects/${attachedProject}`)">{{ $t("打开已关联作品") }}</el-button>
  </div>
</template>

<script setup>
import { t as uiText } from '../i18n/index.js'

import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { invoke } from '@tauri-apps/api/core'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { Download, CircleCheck, CircleX, RefreshCw } from '../icons/index.js'
import { api, blobUrl, externalBlobUrl, downloadToFile, downloadAbsoluteToFile } from '../api'
import { getToken, getBaseUrl } from '../config'
import { creationClient } from '../creationClient'
import { listForCreation as listMediaForCreation } from '../mediaLibrary'
import DownloadAssetsPanel from '../creation/DownloadAssetsPanel.vue'
import { creationEnabled } from '../../../toolkit-web/web/src/creation/features.mjs'
import { createDownloadCatalog } from '../creation/download-handoff.mjs'
import { createLocalAssetRegistry } from '../creation/local-assets.mjs'
import { useUser } from '../store'
import { downloadPlatforms, parseDownloadInputs } from '../../../toolkit-web/web/src/shared/download-links.mjs'
import { useVerifiedSvip } from '../../../toolkit-web/web/src/shared/useVerifiedSvip.mjs'
import { platformLogos } from '../platformLogos'

defineProps({ embedded: Boolean })
const downloadLogos = { douyin: platformLogos.douyin, kuaishou: platformLogos.kuaishou, xhs: platformLogos.xhs, bilibili: platformLogos.bilibili, 'video-download': platformLogos.wechat_channels }

// 单次批量上限（与网页端 / 开放平台一致）；超出时明确报错，不静默截断
const MAX_BATCH = 20
// 同时进行的条数：解析取视频 + 保存都较重，限并发护住后端
const CONCURRENCY = 2
const CHANNELS = 'video-download'

const user = useUser(), router = useRouter()
const { allowed: channelsAllowed, refresh: refreshSvip } = useVerifiedSvip(user, { token: () => user.token, origin: getBaseUrl })
const inputOptions = computed(() => ({ channels: channelsAllowed.value }))
const visiblePlatforms = computed(() => downloadPlatforms(inputOptions.value))
const platformLabel = id => visiblePlatforms.value.find(p => p.id === id)?.label || ''
const downloadRecords=ref([]),catalogWarning=ref(''),registry=ref(null),attachedProject=ref(0),scopeRevision=ref(0)
let epoch=0,catalog=null,stopRequested=false
const identity=()=>user.me?.id&&getToken()?JSON.stringify([getBaseUrl(),user.me.id,getToken()]):''
const downloadIdentity=computed(()=>{scopeRevision.value;return user.me?.id&&user.token?identity():''})
const inspectFile=path=>invoke('creation_inspect_file',{path})
function current(ticket,owner){return ticket===epoch&&identity()===owner}
function reloadLocalRecords(){
 epoch++;scopeRevision.value++;items.value=[];url.value='';clearPreview();running.value=false;attachedProject.value=0;downloadRecords.value=[];registry.value=null;catalogWarning.value='';catalog=null
 if(!creationEnabled || !identity())return
 try{catalog=createDownloadCatalog(localStorage,{scope:getBaseUrl(),ownerId:user.me.id});downloadRecords.value=catalog.list();registry.value=createLocalAssetRegistry(localStorage,user.me.id,undefined,getBaseUrl())}
 catch(e){catalogWarning.value=uiText("本机下载记录无法读取，请保留原文件：")+(e.message||e)}
}

const url = ref('')
const rows = computed(() => parseDownloadInputs(url.value, inputOptions.value))
const detectedIds = computed(() => new Set(rows.value.map(r => r.platform).filter(Boolean)))
const inputHint = computed(() => {
  if (!rows.value.length) return uiText("每行一条链接，自动识别平台，无需切换")
  const ok = rows.value.filter(r => r.platform).length, bad = rows.value.length - ok
  const parts = [uiText("已识别 {p0} 条", { p0: ok })]
  if (bad) parts.push(uiText("{p0} 条暂不支持", { p0: bad }))
  if (rows.value.length > MAX_BATCH) parts.push(uiText("超过单次 {p0} 条上限", { p0: MAX_BATCH }))
  return parts.join(' · ')
})

const items = ref([])          // [{ url, platform, platformLabel, status, progress, error, title, result?, savedPath? }]
const running = ref(false)
const previewUrl = ref('')
const successCount = computed(() => items.value.filter(it => it.status === 'success').length)
const failCount = computed(() => items.value.filter(it => it.status === 'failed').length)

function prettySize(n) {
  if (!n) return '—'
  const mb = n / 1024 / 1024
  return mb >= 1 ? mb.toFixed(1) + ' MB' : (n / 1024).toFixed(0) + ' KB'
}

function clearPreview() {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = ''
}

// 桌面端为纯订阅：未开通套餐时不走余额扣费，统一引导到「开通套餐」（跳网页支付）。
async function promptSubscribe(message = uiText("该功能需开通套餐后使用，现在去开通？")) {
  try {
    await ElMessageBox.confirm(message, uiText("未开通套餐"), {
      confirmButtonText: '去开通',
      cancelButtonText: '取消',
      type: 'warning',
    })
    user.openSubscribe('plans')
  } catch (_) { /* 用户取消 */ }
}

async function runBatch() {
  if (running.value) return
  const inputs = rows.value
  if (!inputs.length) { ElMessage.warning(uiText("请粘贴视频分享链接（每行一条）")); return }
  if (inputs.length > MAX_BATCH) { ElMessage.error(uiText("一次最多 {p0} 条，当前 {p1} 条，请分批处理", { p0: MAX_BATCH, p1: inputs.length })); return }
  if (!inputs.some(r => r.platform)) { ElMessage.error(inputs[0].error); return }
  if (!user.canDownload) return promptSubscribe(uiText("批量视频下载需开通 VIP 套餐，现在去开通？"))
  // 视频号只给服务端确认的有效 SVIP，走专用下载接口
  if (inputs.some(r => r.platform === CHANNELS)) await refreshSvip()

  const ticket = ++epoch, owner = identity()
  stopRequested = false
  clearPreview()
  items.value = inputs.map(r => {
    const item = { url: r.url, platform: r.platform, platformLabel: platformLabel(r.platform), status: 'pending', progress: '', error: '', title: '', savedPath: '', result: null }
    if (r.error) Object.assign(item, { status: 'failed', error: r.error })
    return item
  })
  running.value = true
  const usedNames = new Set()
  let needSubscribe = false
  const queue = items.value.filter(it => it.status === 'pending')
  const one = it => downloadOne(it, ticket, owner, usedNames).then(r => { if (r === 'subscribe') needSubscribe = true })
  const worker = async () => { while (queue.length && !stopRequested && current(ticket, owner)) await one(queue.shift()) }
  try {
    await Promise.all(Array.from({ length: Math.min(CONCURRENCY, queue.length) }, worker))
  } finally {
    if (current(ticket, owner)) {
      running.value = false
      for (const it of items.value) if (it.status === 'pending') Object.assign(it, { status: 'skipped', error: '已停止，未处理' })
    }
  }
  if (!current(ticket, owner)) return
  if (successCount.value) ElMessage.success(uiText("下载完成：{p0} 条{p1}", { p0: successCount.value, p1: failCount.value ? `，失败 ${failCount.value} 条` : '' }))
  else ElMessage.error(uiText("全部失败（{p0} 条），请查看每条的原因", { p0: failCount.value }))
  if (needSubscribe) promptSubscribe()
}

function stopBatch() { stopRequested = true }

// 同一批里重名的文件加序号，避免后一个覆盖前一个
function uniqueName(value, used) {
  const raw = (value.filename || (value.title || 'video') + '.mp4').replace(/[\\/:*?"<>|]/g, '_')
  const dot = raw.lastIndexOf('.'), stem = dot > 0 ? raw.slice(0, dot) : raw, ext = dot > 0 ? raw.slice(dot) : ''
  let name = raw
  for (let n = 2; used.has(name); n++) name = `${stem} (${n})${ext}`
  used.add(name)
  return name
}

// 每条：解析（普通平台走聚合接口；视频号走 SVIP 专用接口）→ 保存到下载目录的 video/ 子目录。
async function downloadOne(item, ticket, owner, usedNames) {
  const isPrivate = item.platform === CHANNELS
  item.status = 'running'
  item.progress = '正在解析链接…'
  try {
    if (isPrivate && !channelsAllowed.value) throw Error(uiText("该功能当前不可用，请刷新账号"))
    const value = await api.post(isPrivate ? '/api/export/video-download' : '/api/export/auto', { url: item.url })
    if (!current(ticket, owner)) return
    if (isPrivate && !channelsAllowed.value) throw Error(uiText("该功能当前不可用，请刷新账号"))
    item.result = value
    item.title = value.title || ''
    item.progress = '正在保存到本地…'
    const name = uniqueName(value, usedNames)
    // 后端 token 直链最可靠：成品刚导出即存在于服务器 storage_dir，任何环境都能下到。
    // 归档公网直链（archived_url，走 CDN/OSS）仅作兜底——部分部署的归档域名并未真正托管该文件，会 404。
    const assertCurrent = () => { if (!current(ticket, owner)) throw Error(uiText("账号或下载上下文已变化，下载已停止")) }
    let dest
    try {
      dest = await downloadToFile(value.download + '?token=' + encodeURIComponent(getToken()), name, 'video', { assertCurrent })
    } catch (e) {
      if (!current(ticket, owner)) return
      if (!isPrivate && value.archived_url) dest = await downloadAbsoluteToFile(value.archived_url, name, 'video', { assertCurrent })
      else throw e
    }
    if (!current(ticket, owner)) return
    if (!dest) throw Error(uiText("未选择保存位置"))
    item.savedPath = dest
    item.status = 'success'
    if (creationEnabled && !isPrivate) try {
      const file = await inspectFile(dest)
      if (!current(ticket, owner)) return
      if (!catalog) throw Error(uiText("本机下载记录不可用"))
      catalog.record({ files: [file], sourceUrl: item.url, result: value }); downloadRecords.value = catalog.list(); catalogWarning.value = ''
    } catch (e) { if (current(ticket, owner)) catalogWarning.value = uiText("文件已保存，但无法登记下载来源：") + (e.message || e) }
  } catch (e) {
    if (!current(ticket, owner)) return
    item.status = 'failed'
    item.error = e.message || uiText("下载失败")
    // 未开通会员(403) / 会员到期 / 额度不足(402)：停掉队列，结束后引导开通，别连环报错
    if (!isPrivate && (e.status === 402 || e.status === 403)) { stopRequested = true; return 'subscribe' }
  } finally {
    item.progress = ''
  }
}

async function preview(item) {
  const value = item.result
  if (!value) return
  const isPrivate = item.platform === CHANNELS
  if (isPrivate && !(await refreshSvip())) return
  const ticket=epoch,owner=identity()
  let next=''
  try {
    clearPreview()
    try { next=await blobUrl(value.download,{token:getToken()}) }
    catch(e){if(!current(ticket,owner))return;if(!isPrivate && value.archived_url)next=await externalBlobUrl(value.archived_url);else throw e}
    if(!current(ticket,owner)){if(next)URL.revokeObjectURL(next);return}
    previewUrl.value=next
  } catch(e){if(current(ticket,owner))ElMessage.error(uiText("预览失败：")+(e.message||e))}
}

async function openFolder(item) {
  if (!item.savedPath) return
  try {
    await invoke('reveal_path', { path: item.savedPath })
  } catch (e) {
    ElMessage.error(uiText("打开文件夹失败：") + (e.message || e))
  }
}

watch([()=>user.me?.id,()=>user.token],reloadLocalRecords,{immediate:true,flush:'sync'})
watch(channelsAllowed, allowed => { if (!allowed && items.value.some(it => it.platform === CHANNELS)) reloadLocalRecords() }, { flush: 'sync' })
window.addEventListener('tk-api-origin-changed',reloadLocalRecords)
onBeforeUnmount(()=>{epoch++;clearPreview();window.removeEventListener('tk-api-origin-changed',reloadLocalRecords)})
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 900px; }
.page.embedded { padding:0; max-width:none; }
.page-head { margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; }

.form-card { margin-bottom: var(--space-lg); }
.platform-strip { display:flex; gap:12px; flex-wrap:wrap; margin-bottom:20px; }
.platform-strip span { display:inline-flex; align-items:center; gap:8px; padding:8px 12px; border:1px solid var(--color-border-secondary); border-radius:12px; color:var(--color-text-secondary); font-size:var(--font-meta); }
.platform-strip span.detected { background:#F0EBFF; border-color:#6941C6; color:#6941C6; }
.platform-strip img { width:24px; height:24px; object-fit:contain; }
.actions { display: flex; align-items: center; gap: var(--space-md); margin-top: var(--space-lg); flex-wrap: wrap; }
.actions .el-button + .el-button { margin-left: 0; }
.hint { font-size: var(--font-meta); color: var(--color-text-tertiary); }

.result-card { margin-bottom: var(--space-lg); }
.res-head { display: flex; align-items: center; justify-content: space-between; gap: var(--space-md); margin-bottom: 8px; flex-wrap: wrap; }
.res-title { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-card-title); color: var(--color-text-primary); }
.res-title :deep(svg) { color: var(--color-success-normal); }
.res-actions { display: flex; gap: var(--space-sm); }
.stat { margin-left: 8px; font-size: var(--font-meta); font-weight: 400; color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }

.item { padding: 12px 0; border-bottom: 1px solid var(--color-border-primary); }
.item:last-child { border-bottom: none; padding-bottom: 0; }
.item-head { display: flex; align-items: center; gap: 8px; font-size: var(--font-meta); color: var(--color-text-tertiary); margin-bottom: 8px; }
.no { flex: none; width: 20px; height: 20px; display: grid; place-items: center; border-radius: 50%;
  background: var(--color-nav-bg); color: var(--color-text-brand); font-weight: 600; font-variant-numeric: tabular-nums; }
.plat { flex: none; color: var(--color-text-secondary); }
.link { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--color-text-primary); }

.parsing { display: flex; align-items: center; gap: 8px; padding: 10px 12px; font-size: var(--font-meta);
  color: var(--color-text-tertiary); border: 1px dashed var(--color-border-primary); border-radius: var(--radius-m); }
.parsing :deep(svg) { color: var(--color-text-brand); }
.fail { display: flex; align-items: center; gap: 6px; padding: 10px 12px; font-size: var(--font-meta);
  color: var(--color-error-normal); background: var(--color-error-bg); border-radius: var(--radius-m); }
.fail.muted { color: var(--color-text-tertiary); background: var(--color-fill-secondary, #f5f5f7); }
.fail :deep(svg) { flex: none; }
.saved { display: flex; flex-wrap: wrap; gap: 4px var(--space-lg); font-size: var(--font-meta); color: var(--color-text-tertiary); }
.saved-path { color: var(--color-text-secondary); overflow-wrap: anywhere; }
.spin { animation: dl-spin .9s linear infinite; }
@keyframes dl-spin { to { transform: rotate(360deg); } }
@media (max-width: 720px) {
  .page { padding: var(--space-lg); }
  .item-head { flex-wrap: wrap; }
}
.preview { width: 100%; margin-top: var(--space-lg); border-radius: var(--radius-m); max-height: 420px; background: #000; }
</style>
