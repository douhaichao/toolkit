<script setup>
import { t as uiText } from '../i18n/index.js'

// 一键发布（桌面·全自动）：本机 Edge 自动化发布到 小红书 / 抖音。
// 登录一次(按平台隔离、存本机 profile) → 选素材（单文件 / 整个文件夹的多图）+ 填标题/正文/话题
// （可让 AI 按你的要点写）→ 本机浏览器自动上传+填写+发布。
// 合规：全程在用户本机、用户自己的登录态与 IP，服务器不参与、不代发、不存平台密码。
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { stageEngagementContext } from '../engagement/context.js'
import { invoke } from '@tauri-apps/api/core'
import { open as openDialog } from '@tauri-apps/plugin-dialog'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { publishCommand, consumePublishDelivery, clearPublishProfileAfterConfirmation } from '../publish/client'
import { platformCapabilities, validateMedia, stateLabels, deliveryRequest } from '../publish/contracts'
import { useUser } from '../store'
import { getBaseUrl, getToken } from '../config'
import { creationEnabled } from '../../../toolkit-web/web/src/creation/features.mjs'
import { Send, LogIn, Film, FolderOpen, FolderTree, CheckCircle2, Loader, Sparkles, X, Bug, ChevronDown, Image as ImageIcon } from '../icons/index.js'
import { list as listMedia } from '../mediaLibrary'
import { COPY_STYLES, COPY_MODEL, generateCopy } from '../publishCopy'
import { isOfficialMode } from '../keyMode'
import { hasSecret } from '../localKeys'
import { confirmGenCost } from '../cloudGen'
import { openModelSettings } from '../uiBus'

const engagementRouter=useRouter()
async function openReceiptEngagement(receipt){
 try{await stageEngagementContext({receiptId:receipt.receiptId,projectId:receipt.projectId});await engagementRouter.push('/engagement/interaction')}
 catch(error){ElMessage.error(error?.message || uiText("无法读取发布记录"))}
}
const IMG_RE = /\.(jpe?g|png|webp|bmp|heic)$/i
const VID_RE = /\.(mp4|mov|m4v|webm|avi|mkv)$/i

const PLATFORMS = Object.entries(platformCapabilities).map(([id, cfg]) => ({ id, ...cfg }))
const platform = ref('xiaohongshu')
const deliveryInput = ref(null)
const activeDelivery = computed(() => creationEnabled ? deliveryInput.value : null)
const curPlatform = computed(() => PLATFORMS.find((p) => p.id === platform.value) || PLATFORMS[0])
const platformName = computed(() => uiText(curPlatform.value.name))
const user = useUser()
const history = ref({ accounts: [], intents: [], attempts: [], receipts: [] })
const currentIntentId = ref('')
const currentAccount = computed(() => history.value.accounts.find(a => a.platform === platform.value))
const loggedIn = computed(() => !!currentAccount.value)
const historyError = ref('')
const manualUrl = ref('')
const accountBusy = ref(false)
const mediaError = computed(() => { try { if (picked.value.length) validateMedia(platform.value, picked.value.map(f => f.path)); return '' } catch(e) { return e.message } })
async function refreshHistory() {
  try { history.value = await publishCommand('publish_history'); historyError.value = '' }
  catch (e) { historyError.value = String(e); history.value = { accounts: [], intents: [], attempts: [], receipts: [] } }
}
function clearOwnerState() {
  history.value = { accounts: [], intents: [], attempts: [], receipts: [] }; currentIntentId.value = ''
  picked.value = []; outputs.value = []; title.value = ''; body.value = ''; tagsText.value = ''; deliveryInput.value = null; logs.value = []; dump.value = ''; manualUrl.value = ''
  refreshHistory()
}
watch(() => user.token, clearOwnerState)
const loginBusy = ref(false)

const outputs = ref([])          // 本地成片（list_media output）
const picked = ref([])           // [{ path, name }]，顺序即多图笔记里的图片顺序
const images = computed(() => picked.value.filter((f) => IMG_RE.test(f.name)))
const videos = computed(() => picked.value.filter((f) => VID_RE.test(f.name)))
// 一篇作品可为单视频或有序图集；不合法组合在前后端均阻止。
const asVideo = computed(() => images.value.length === 0 && videos.value.length > 0)

const title = ref('')
const body = ref('')
const tagsText = ref('')
const aiLabel = ref(true)        // 自动追加「AI 生成」标识（合规默认开）
const autoSubmit = ref(false)    // 默认关：填好停在发布按钮，用户确认更稳

// —— AI 写文案（可选）——
const brief = ref('')            // 用户的要点/卖点，AI 据此写
const copyStyle = ref('zhongcao')
const aiBusy = ref(false)
const aiOpen = ref(false)        // 默认收起：非必填，不该占据主视线

const publishing = ref(false)
const logs = ref([])


function pushLog(msg) { logs.value.push(msg) }

async function loadOutputs() {
  try { outputs.value = await listMedia('output') } catch (_) { outputs.value = [] }
}

onMounted(() => {
  loadOutputs(); refreshHistory()
  window.addEventListener('tk-api-origin-changed', clearOwnerState)
  const pending = creationEnabled ? consumePublishDelivery() : null
  if (pending) {
    try {
      const r = deliveryRequest(pending.bundle, pending.resolvedAssets, '')
      deliveryInput.value = pending
      platform.value = r.platform; title.value = r.title; body.value = r.body; tagsText.value = r.tags.join(','); aiLabel.value = false
      picked.value = r.files.map(path => ({ path, name: baseName(path) }))
    } catch(e) { ElMessage.error(String(e)) }
  }
})
onUnmounted(() => window.removeEventListener('tk-api-origin-changed', clearOwnerState))
async function clearProfile() {
  const label = platformName.value
  try {
    await clearPublishProfileAfterConfirmation(platform.value, () => platform.value, () => ElMessageBox.confirm(uiText("仅清理当前 Toolkit 用户的{p0}发布登录资料，保留账号绑定、历史和回执。请先关闭该发布浏览器窗口。", { p0: label }), uiText("清理发布登录资料"), { confirmButtonText: '清理该发布资料', cancelButtonText: '取消' }))
    ElMessage.info(uiText("已清理该发布 profile，请重新登录并核对原账号"))
  } catch (e) { if(e !== 'cancel' && e !== 'close') ElMessage.error(String(e)) }
}
async function login() {
  loginBusy.value = true
  try {
    await publishCommand('platform_login', { platform: platform.value })
    ElMessage.info(uiText("已打开独立发布登录窗口；扫码后请点击「核对账号」，打开窗口不代表已登录"))
  } catch (e) { ElMessage.error(String(e)) }
  finally { loginBusy.value = false }
}
async function inspectAccount() {
  accountBusy.value = true
  try { await publishCommand('publish_inspect_account', { platform: platform.value }); await refreshHistory(); ElMessage.success(uiText("已从平台本人入口核对稳定 UID")) }
  catch(e) { ElMessage.error(String(e)) }
  finally { accountBusy.value = false }
}
async function registerManual() {
  try { history.value = await publishCommand('publish_register_manual', { platform: platform.value, canonicalUrl: manualUrl.value.trim() }); manualUrl.value = ''; ElMessage.info(uiText("已按人工来源登记；核对状态见回执")) }
  catch(e) { ElMessage.error(String(e)) }
}
async function attemptAction(command, intentId) {
  if (command === 'publish_submit') {
    try { await ElMessageBox.confirm(uiText("将向该意图冻结的账号提交一次。提交前会重新核对账号、文件和页面内容；结果未知时不会自动重发。"), uiText("确认提交"), { confirmButtonText: '核对并提交一次', cancelButtonText: '返回' }) }
    catch { return }
  }
  publishing.value = command !== 'publish_cancel'
  try { history.value = await publishCommand(command, { intentId }) }
  catch(e) { ElMessage.error(String(e)) }
  finally { publishing.value = false; await refreshHistory() }
}
function intentLabel(attempt) { const i = history.value.intents.find(i => i.intentId === attempt.intentId); return i ? `${platformCapabilities[i.platform]?.name} · ${i.snapshot.title} · UID ${i.platformUid}` : attempt.intentId }

function baseName(p) { return String(p).replace(/\\/g, '/').split('/').pop() }

// 选文件：支持多选，选中的即按顺序作为一篇多图笔记的图片。
async function pickFile() {
  const f = await openDialog({ multiple: true,
    filters: [{ name: uiText("视频/图片"), extensions: ['mp4', 'mov', 'm4v', 'webm', 'avi', 'mkv', 'jpg', 'jpeg', 'png', 'webp', 'bmp', 'heic'] }] })
  if (!f) return
  const list = Array.isArray(f) ? f : [f]
  picked.value = list.map((p) => ({ path: p, name: baseName(p) }))
}

// 选文件夹：读该文件夹第一层的全部图片/视频（不递归），按文件名自然序，整组作为一篇笔记。
async function pickFolder() {
  const dir = await openDialog({ directory: true, multiple: false })
  if (!dir) return
  try {
    const list = await invoke('list_folder_media', { dir })
    if (!list.length) { ElMessage.warning(uiText("该文件夹里没有图片或视频")); return }
    picked.value = list.map((e) => ({ path: e.path, name: e.name }))
    ElMessage.success(uiText("已读取 {p0} 个文件", { p0: list.length }))
  } catch (e) {
    ElMessage.error(String(e || uiText("读取文件夹失败")))
  }
}

function pickOutput(o) { picked.value = [{ path: o.path, name: o.name }] }
function removeAt(i) { picked.value.splice(i, 1) }
function clearPicked() { picked.value = [] }

// AI 写文案：把要点 + 已填内容 + 素材文件名交给模型，回填标题/正文/话题。
async function aiWrite() {
  if (aiBusy.value) return
  if (!brief.value.trim() && !title.value.trim() && !body.value.trim()) {
    ElMessage.warning(uiText("先说一句你想发什么（比如：周末去露营，带了这个折叠椅）"))
    return
  }
  if (isOfficialMode()) {
    // 代理模式：扣费前明示预扣上限，与站内其它 AI 功能一致。
    const c = await confirmGenCost({ kind: 'chat', model: COPY_MODEL })
    if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  } else if (!hasSecret('key_qwen')) {
    ElMessage.warning(uiText("请先在「设置 · 模型设置」填写阿里百炼 API Key，或切换为官方Key代理模式"))
    openModelSettings()
    return
  }
  aiBusy.value = true
  try {
    const r = await generateCopy({
      platform: platform.value,
      style: copyStyle.value,
      brief: brief.value,
      title: title.value,
      body: body.value,
      tags: tagsText.value.split(/[,，#\s]+/).map((t) => t.trim()).filter(Boolean),
      fileNames: picked.value.map((f) => f.name),
    })
    if (r.title) title.value = r.title
    if (r.body) body.value = r.body
    if (r.tags.length) tagsText.value = r.tags.join(',')
    ElMessage.success(uiText("已生成，发布前自己再读一遍"))
  } catch (e) {
    ElMessage.error(e.message || uiText("生成失败"))
  } finally {
    aiBusy.value = false
  }
}

// 【诊断】抓当前发布页的结构，用来校准平台选择器。抓完直接复制，发给开发者即可。
const dumpBusy = ref(false)
const dump = ref('')
async function dumpDom() {
  dumpBusy.value = true
  try {
    dump.value = await publishCommand('platform_dump_dom', { platform: platform.value })
    try {
      await navigator.clipboard.writeText(dump.value)
      ElMessage.success(uiText("已抓取并复制到剪贴板，直接粘给开发者即可"))
    } catch (_) {
      ElMessage.success(uiText("已抓取，请手动复制下方内容"))
    }
  } catch (e) {
    ElMessage.error(String(e || uiText("抓取失败")))
  } finally {
    dumpBusy.value = false
  }
}

async function publish() {
  if (!picked.value.length || !title.value.trim()) { ElMessage.warning(uiText("请选择实际产物并填写标题")); return }
  if (mediaError.value) { ElMessage.warning(mediaError.value); return }
  if (!currentAccount.value) { ElMessage.warning(uiText("请先核对平台稳定 UID")); return }
  if (!curPlatform.value.prepare) { ElMessage.warning(curPlatform.value.reason); return }
  const priorUnknown = [...history.value.attempts].reverse().find(a => a.state === 'unknown' && history.value.intents.some(i => i.intentId === a.intentId && i.platformAccountId === currentAccount.value.platformAccountId && i.snapshot.title === title.value.trim() && i.snapshot.body === body.value.trim()))
  try { await ElMessageBox.confirm(uiText("{p0}将冻结 {p1} 个文件与当前文案，账号 UID {p2}。{p3}{p4}", { p0: priorUnknown ? uiText("警告：相同文案的旧尝试结果未知，再次发布可能重复。本次将保留旧记录并关联新意图。") : '', p1: picked.value.length, p2: currentAccount.value.platformUid, p3: autoSubmit.value ? uiText("本次将自动提交一次。") : uiText("本次先准备，完成后回到此页确认提交。"), p4: activeDelivery.value ? uiText("本次引用云交付包，执行前会重新鉴权并逐项核对指纹。") : uiText("本次使用本机文件与填写的文案。") }), uiText("确认本次发布内容"), { confirmButtonText: priorUnknown ? uiText("了解重复风险并新建") : autoSubmit.value ? uiText("冻结并执行一次") : uiText("冻结并准备"), cancelButtonText: '返回检查' }) }
  catch { return }
  publishing.value = true
  logs.value = []
  const tags = tagsText.value.split(/[,，#\s]+/).map(t => t.trim()).filter(Boolean)
  try {
    const frozen = await publishCommand('publish_freeze', { request: {
      platform: platform.value, platformAccountId: currentAccount.value.platformAccountId,
      mode: autoSubmit.value ? 'auto_submit' : 'prepare_then_confirm', files: picked.value.map(f => f.path),
      title: title.value.trim(), body: body.value.trim(), tags, aiLabel: aiLabel.value,
      ...(activeDelivery.value ? deliveryRequest(activeDelivery.value.bundle, activeDelivery.value.resolvedAssets, currentAccount.value.platformAccountId, autoSubmit.value ? 'auto_submit' : 'prepare_then_confirm') : {}),
      duplicateOf: priorUnknown?.intentId || null,
    } })
    currentIntentId.value = frozen.intent.intentId
    await refreshHistory()
    history.value = await publishCommand('publish_prepare', { intentId: currentIntentId.value })
    pushLog(uiText("本次执行状态已保存。请在下方历史继续确认或只读核实。"))
  } catch(e) { ElMessage.error(String(e)); pushLog(String(e)) }
  finally { publishing.value = false; await refreshHistory() }
}
</script>

<template>
  <div class="pub">
    <div class="head">
      <div class="h-icon"><Send :size="32" weight="fill" /></div>
      <div>
        <h2 class="h-title">{{ $t("多平台内容发布") }}</h2>
        <p class="h-sub">{{ $t("抖音、小红书在本机准备与核对后提交。B站、快手视频适配待实页验收，当前可登记已发布作品。") }}</p>
      </div>
    </div>

    <div v-if="activeDelivery" class="card">
      <strong>{{ $t("已载入云交付包") }} {{ activeDelivery.bundle.deliveryPackage.packageRevisionId }}</strong>
      <p class="tip">{{ $t("项目") }} {{ activeDelivery.bundle.deliveryPackage.projectId }} {{ $t("· 产物") }} {{ activeDelivery.bundle.deliveryPackage.outputRevisionId }}{{ $t("。此页不改写已冻结的包；需要改稿请返回交付包创建新版本。") }}</p>
      <el-button @click="deliveryInput = null">{{ $t("解除关联，改为独立本机快照") }}</el-button>
    </div>
    <!-- 平台选择 -->
    <div class="card">
      <div class="step-h"><span class="num">1</span><span>{{ $t("选择平台") }}</span></div>
      <el-radio-group v-model="platform" :disabled="!!activeDelivery">
        <el-radio-button v-for="p in PLATFORMS" :key="p.id" :value="p.id">{{ $t(p.name) }}</el-radio-button>
      </el-radio-group>
    </div>

    <!-- 登录 -->
    <div class="card">
      <div class="step-h"><span class="num">2</span><span>{{ $t("登录") }}{{ $t(platformName) }}</span>
        <el-tag v-if="loggedIn" type="success" size="small" effect="light">
          <CheckCircle2 :size="12" style="vertical-align:-2px" /> {{ $t("已绑定账号，提交前复核") }}
        </el-tag>
      </div>
      <p class="tip">{{ $t("登录窗口按 Toolkit 用户与平台隔离，登录态仅存本机。扫码后保持创作者页打开，再核对本人稳定 UID；旧版“登录过”标记不再作为依据。") }}</p>
      <el-button :loading="loginBusy" @click="login">
        <LogIn :size="20" style="margin-right:6px" />{{ loggedIn ? $t("打开原账号登录页") : $t("登录") + platformName }}
      </el-button>
    </div>

    <div class="card">
      <div class="row"><el-button :loading="accountBusy" @click="inspectAccount">{{ $t("核对账号") }}</el-button><el-button :disabled="publishing" @click="clearProfile">{{ $t("清理发布登录资料") }}</el-button><span v-if="currentAccount" class="tip">UID {{ currentAccount.platformUid }} {{ $t("· 核对时间") }} {{ new Date(currentAccount.verifiedAt).toLocaleString() }}</span></div>
      <el-alert v-if="!curPlatform.prepare" :title="curPlatform.reason + $t(&quot;；可打开登录、只读诊断、登记人工作品。暂不宣称自动发布完成。&quot;)" type="warning" :closable="false" />
    </div>
    <!-- 内容 -->
    <div class="card">
      <div class="step-h"><span class="num">3</span><span>{{ $t("选择内容") }}</span>
        <el-tag v-if="picked.length" size="small" effect="plain">
          {{ asVideo ? $t("视频") : $t("图文 · {p0} 张", { p0: images.length }) }}
        </el-tag>
      </div>
      <div class="row">
        <el-button :disabled="!!activeDelivery" @click="pickFile"><FolderOpen :size="20" style="margin-right:6px" />{{ $t("选本地文件") }}</el-button>
        <el-button :disabled="!!activeDelivery" @click="pickFolder"><FolderTree :size="20" style="margin-right:6px" />{{ $t("选文件夹（整组多图）") }}</el-button>
        <el-button v-if="picked.length" text size="small" :disabled="!!activeDelivery" @click="clearPicked">{{ $t("清空") }}</el-button>
      </div>
      <p class="tip">{{ $t("选文件夹会读取该文件夹里的全部图片/视频（不含子文件夹），按文件名顺序作为同一篇笔记的多张图。") }}</p>

      <!-- 已选素材列表：顺序即笔记里的图片顺序 -->
      <div v-if="picked.length" class="files">
        <div v-for="(f, i) in picked" :key="f.path" class="file" >
          <span class="fi">{{ i + 1 }}</span>
          <component :is="VID_RE.test(f.name) ? Film : ImageIcon" :size="13" class="fic" />
          <span class="fn" :title="f.path">{{ f.name }}</span>
          <button class="fx" :title="$t(&quot;移除&quot;)" :aria-label="$t(&quot;移除素材&quot;)" :disabled="!!activeDelivery" @click="removeAt(i)"><X :size="13" /></button>
        </div>
      </div>
      <el-alert v-if="mediaError" type="error" :closable="false" show-icon class="note" :title="$t(mediaError)" />

      <div v-if="outputs.length" class="outputs">
        <div class="ot-label">{{ $t("或从合成成片选：") }}</div>
        <div class="ot-list">
          <button v-for="o in outputs" :key="o.path" class="ot"
            :class="{ on: picked.length === 1 && picked[0].path === o.path }"
            :disabled="!!activeDelivery" @click="pickOutput(o)">{{ o.name }}</button>
        </div>
      </div>

      <!-- AI 写文案：可选功能，默认收起成一行，不跟必填的标题/正文抢视觉 -->
      <div v-if="!activeDelivery" class="ai" :class="{ open: aiOpen }">
        <button class="ai-entry" @click="aiOpen = !aiOpen">
          <Sparkles :size="20" class="ai-ico" />
          <span class="ai-label">{{ $t("懒得自己写？一句话生成标题、正文和话题") }}</span>
          <span class="ai-opt">{{ $t("可选") }}</span>
          <ChevronDown :size="20" class="ai-chev" :class="{ up: aiOpen }" />
        </button>

        <div v-if="aiOpen" class="ai-panel">
          <el-input v-model="brief" type="textarea" :rows="2" @keydown.ctrl.enter="aiWrite"
            :placeholder="$t(&quot;说清你想发什么，越具体越好。例：周末去露营带了个折叠椅，3 秒能收，装进后备箱不占地&quot;)" />
          <div class="ai-row">
            <el-select v-model="copyStyle" size="small" style="width: 118px">
              <el-option v-for="s in COPY_STYLES" :key="s.id" :label="$t(s.label)" :value="s.id" />
            </el-select>
            <el-button size="small" type="primary" plain :loading="aiBusy" @click="aiWrite">
              <Sparkles v-if="!aiBusy" :size="20" style="margin-right:5px" />{{ aiBusy ? $t("生成中…") : $t("生成") }}
            </el-button>
            <span class="ai-tip">{{ $t("写成人话、不是 AI 腔；会覆盖下面三栏，生成后自己再改一遍更自然") }}</span>
          </div>
        </div>
      </div>

      <div class="fld-h">{{ $t("标题") }} <span class="req">{{ $t("必填") }}</span></div>
      <el-input v-model="title" :disabled="!!activeDelivery" :placeholder="$t(&quot;标题&quot;)" maxlength="30" show-word-limit />
      <div class="fld-h">{{ $t("正文") }}</div>
      <el-input v-model="body" :disabled="!!activeDelivery" type="textarea" :rows="6" :placeholder="$t(&quot;正文&quot;)" maxlength="1000" show-word-limit />
      <div class="fld-h">{{ $t("话题标签") }}</div>
      <el-input v-model="tagsText" :disabled="!!activeDelivery" :placeholder="$t(&quot;逗号或空格分隔，例：变美,好物分享&quot;)" />
    </div>

    <!-- 发布 -->
    <div class="card">
      <div class="step-h"><span class="num">4</span><span>{{ $t("发布") }}</span></div>
      <div class="opts">
        <el-checkbox v-model="aiLabel" :disabled="!!activeDelivery">{{ $t("自动追加「AI 生成」标识（合规，建议开）") }}</el-checkbox>
        <el-checkbox v-model="autoSubmit">{{ $t("本次自动提交一次（默认关闭；填好后回到此页核对并确认）") }}</el-checkbox>
      </div>
      <el-alert type="info" :closable="false" show-icon class="note"
        :title="$t(&quot;内容由你在本机浏览器、用你自己的账号发布，请自行核实内容；平台反自动化时如出现验证码，在打开的窗口里手动通过即可。&quot;)" />
      <el-button type="primary" class="run" :loading="publishing" :disabled="!!mediaError || !loggedIn || !curPlatform.prepare" @click="publish">
        <Send :size="20" style="margin-right:6px" />{{ publishing ? $t("发布中…") : $t("冻结内容并准备") + platformName }}
      </el-button>

      <div v-if="logs.length" class="logs">
        <div v-for="(l, i) in logs" :key="i" class="log-line">
          <Loader v-if="publishing && i === logs.length - 1" :size="13" class="spin" />
          <span v-else class="dot">·</span>{{ $t(l) }}
        </div>
      </div>

      <!-- 诊断：标题/正文没自动填上时，用它抓页面结构去校准选择器 -->
      <div class="diag">
        <div class="diag-h">
          <span>{{ $t("没自动填上？各平台页面结构会变，抓一份发给开发者即可校准") }}</span>
          <el-button size="small" plain :loading="dumpBusy" @click="dumpDom">
            <Bug v-if="!dumpBusy" :size="20" style="margin-right:5px" />{{ $t("抓取页面结构") }}
          </el-button>
        </div>
        <p class="tip">{{ $t("用法：保持刚才那个发布页的 Edge 窗口开着（停在填内容那一步），点上面的按钮，结果会自动复制到剪贴板。") }}</p>
        <el-input v-if="dump" v-model="dump" type="textarea" :rows="8" readonly class="selectable" />
      </div>
    </div>
    <div class="card">
      <div class="step-h">{{ $t("发布历史与恢复") }}</div>
      <p class="tip">{{ $t("平台已接收不等于公开可见。结果未知只能只读检查；取消只停止尚未发生的动作，不会撤回平台作品。") }}</p>
      <el-button @click="refreshHistory">{{ $t("刷新本机记录") }}</el-button>
      <el-alert v-if="historyError" :title="$t(historyError)" type="warning" :closable="false" />
      <p v-if="!history.attempts.length && !historyError" class="tip">{{ $t("还没有该 Toolkit 用户的发布尝试。") }}</p>
      <article v-for="attempt in [...history.attempts].reverse()" :key="attempt.attemptId" class="attempt">
        <strong>{{ intentLabel(attempt) }}</strong><p>{{ stateLabels[attempt.state] || attempt.state }}</p>
        <p class="tip">{{ attempt.attemptId }} · {{ new Date(attempt.updatedAt).toLocaleString() }}</p>
        <p v-if="attempt.error" class="tip">{{ $t(attempt.error) }}</p>
        <div class="row">
          <el-button v-if="attempt.state === 'failed'" :disabled="publishing" @click="attemptAction('publish_retry', attempt.intentId)">{{ $t("新建未提交重试") }}</el-button>
          <el-button v-if="attempt.state === 'prepared'" :disabled="publishing" @click="attemptAction('publish_prepare', attempt.intentId)">{{ $t("重新核对并准备") }}</el-button>
          <el-button v-if="attempt.state === 'awaiting_confirmation'" :disabled="publishing" @click="attemptAction('publish_submit', attempt.intentId)">{{ $t("核对并确认提交") }}</el-button>
          <el-button v-if="['unknown','accepted','awaiting_confirmation'].includes(attempt.state)" :disabled="publishing" @click="attemptAction('publish_verify', attempt.intentId)">{{ $t("只读检查结果") }}</el-button>
          <el-button v-if="['prepared','awaiting_confirmation','submitting'].includes(attempt.state)" @click="attemptAction('publish_cancel', attempt.intentId)">{{ $t("停止后续动作") }}</el-button>
        </div>
      </article>
    </div>
    <div class="card">
      <div class="step-h">{{ $t("登记已发布作品") }}</div>
      <p class="tip">{{ $t("使用") }} {{ $t(platformName) }} {{ $t("完整作品链接，保留人工来源。作者未核对的回执不会用于直接执行互动；未核对媒体版本时不关联精确交付版本。") }}</p>
      <div class="row"><el-input v-model="manualUrl" :aria-label="$t(&quot;已发布作品完整链接&quot;)" placeholder="https://…" /><el-button :disabled="!manualUrl.trim()" @click="registerManual">{{ $t("人工登记") }}</el-button></div>
      <article v-for="receipt in [...history.receipts].reverse()" :key="receipt.receiptId" class="attempt">
        <p>{{ $t(platformCapabilities[receipt.platform]?.name) }} · {{ receipt.source === 'manual' ? $t("人工登记") : $t("适配器只读核对") }} · {{ receipt.visibility === 'visible' ? $t("已核对公开可见") : $t("尚未核实") }}</p>
        <p class="tip">{{ $t("作品") }} {{ receipt.platformContentId }} {{ $t("· 作者") }} {{ receipt.ownerPlatformUid || $t("未核对") }}</p>
        <p class="tip">{{ receipt.canonicalUrl }}</p>
        <el-button @click="openReceiptEngagement(receipt)">{{ $t("核对作品并进入互动") }}</el-button>
      </article>
    </div>
  </div>
</template>

<style scoped>
.pub { max-width: 1120px; width:100%; padding:32px; }
.head { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; flex:none; display: flex; align-items: center; justify-content: center;
  color: #fff; background: var(--category-video); }
.h-title { font-size: 32px; font-weight: 700; margin: 0; }
.h-sub { color: var(--color-text-tertiary); font-size: var(--font-body); margin: 2px 0 0; line-height: 1.5;  font-weight: 400;}
.card { border: 1px solid var(--color-border, #E5E7EB); border-radius: 16px; padding: 24px; background: #fff; margin-bottom: 24px; }
.step-h { display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: var(--font-card-title); line-height:26px; margin-bottom: 16px; }
.num { width: 28px; height: 28px; border-radius: 50%; flex:none; display: inline-flex; align-items: center; justify-content: center;
  background: #f0ebff; color: #6941c6; font-size: var(--font-meta); }
.tip { color: var(--color-text-tertiary); font-size: var(--font-meta); margin: 0 0 10px; line-height: 1.6; }
.row { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; flex-wrap: wrap; }
.picked { display: flex; align-items: center; gap: 5px; font-size: var(--font-meta); color: var(--color-text-secondary); }
.files { display: flex; flex-direction: column; gap: 4px; max-height: 220px; overflow-y: auto;
  border: 1px solid var(--color-border, #E5E7EB); border-radius: 8px; padding: 8px; margin-bottom: 10px; }
.file { display: flex; align-items: center; gap: 7px; font-size: var(--font-meta); color: var(--color-text-secondary); }
.file.off { opacity: .45; text-decoration: line-through; }
.fi { min-width: 18px; height: 18px; border-radius: 4px; background: #F3F4F6; color: var(--color-text-tertiary);
  font-size: var(--font-meta); display: inline-flex; align-items: center; justify-content: center; font-variant-numeric: tabular-nums; }
.fic { color: var(--color-text-tertiary); flex: none; }
.fn { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fx { border: none; background: none; cursor: pointer; color: var(--color-text-tertiary); display: flex; padding: 2px; }
.fx:hover { color: #B53333; }
/* AI 写文案：收起态是一条克制的入口行；展开后才给渐变底，避免抢主视线 */
.ai { border: 1px solid var(--color-border, #E5E7EB); border-radius: 10px; margin: 14px 0 4px; overflow: hidden; }
.ai.open { background: linear-gradient(135deg, rgba(37,99,235,.04), rgba(147,51,234,.05)); }
.ai-entry { width: 100%; display: flex; align-items: center; gap: 8px; padding: 10px 12px; cursor: pointer;
  background: none; border: none; text-align: left; font: inherit; color: var(--color-text-secondary); }
.ai-entry:hover { background: rgba(37,99,235,.04); }
.ai-ico { color: #9333EA; flex: none; }
.ai-label { font-size: var(--font-label); }
.ai-opt { font-size: var(--font-meta); color: var(--color-text-tertiary); border: 1px solid var(--color-border, #E5E7EB);
  border-radius: 4px; padding: 0 5px; line-height: 16px; }
.ai-chev { margin-left: auto; color: var(--color-text-tertiary); transition: transform .15s; flex: none; }
.ai-chev.up { transform: rotate(180deg); }
.ai-panel { padding: 0 12px 12px; }
.ai-row { display: flex; align-items: center; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
.ai-tip { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.fld-h { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-secondary); margin: 12px 0 5px;
  display: flex; align-items: center; gap: 6px; }
.req { font-weight: 400; font-size: var(--font-meta); color: #B53333; }
.outputs { margin-bottom: 12px; }
.ot-label { font-size: var(--font-label); color: var(--color-text-tertiary); margin-bottom: 6px; }
.ot-list { display: flex; flex-wrap: wrap; gap: 6px; }
.ot { font-size: var(--font-label); padding: 5px 10px; border-radius: 8px; border: 1px solid var(--color-border, #E5E7EB);
  background: #fff; cursor: pointer; }
.ot.on { border-color: #2563EB; color: #2563EB; font-weight: 600; }
.fld { margin-top: 10px; }
.opts { display: flex; flex-direction: column; gap: 6px; margin-bottom: 6px; }
.note { margin: 12px 0; }
.run { width: 100%; margin-top: 4px; }
.diag { margin-top: 14px; border-top: 1px dashed var(--color-border, #E5E7EB); padding-top: 12px; }
.diag-h { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: var(--font-meta);
  color: var(--color-text-secondary); }
.selectable { margin-top: 8px; user-select: text; }
.selectable :deep(textarea) { font-family: ui-monospace, Consolas, monospace; font-size: var(--font-label); }
.logs { margin-top: 14px; border-top: 1px solid var(--color-border, #E5E7EB); padding-top: 10px; }
.log-line { display: flex; align-items: center; gap: 6px; font-size: var(--font-meta); color: var(--color-text-secondary); padding: 2px 0; }
.dot { color: var(--color-text-tertiary); }
.spin { animation: sp 1s linear infinite; color: #2563EB; }
@keyframes sp { to { transform: rotate(360deg); } }
.attempt { border-top:1px solid var(--color-border); margin-top:16px; padding-top:16px; overflow-wrap:anywhere; }
.fx { min-width:44px; min-height:44px; align-items:center; justify-content:center; }
@media(max-width:768px) { .pub { padding:16px; } .card { padding:16px; } .h-title { font-size:28px; } }
</style>
