<script setup>
// 数字人合成（纯代理）· 一句话就能开始。
//
// 交互口径（2026-08 简化）：**必填只有文案**。声音、形象、画幅都有默认值，收在文案框
// 下面一行可点开的摘要条里，不点就用默认。素材不再有一个统一的「素材台」——
// 每类素材出现在**它被用到的地方**：
//   产品图 → 在「AI 帮我写」里（它就是写文案用的）
//   参考视频 → 在「从视频提取」里
//   人物图 / 出镜视频 → 在「形象」抽屉里二选一
//   现成录音 → 在「声音」抽屉里
// 这样用户不用先理解「素材台」这个概念，也不会对着五条并排的上传区发懵。
//
// 页面仍然**不判断要跑哪几步** —— 那是 /api/dh/plan 的职责。
import { ref, computed, nextTick, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from '../../i18n/messages.js'
import { t } from '../../i18n/index.js'
import {
  UserSound, Wand2, Mic, Film, Video, Sparkles, Download, Send, CircleCheck,
  Trash2, Plus, TriangleAlert, ChevronDown, Ratio, Play, Square, Image, Images,
} from '../../icons/index.js'
import AttachmentTray from '../../digitalHuman/attachments/AttachmentTray.vue'
import ShotTable from '../../digitalHuman/attachments/ShotTable.vue'
import ComposeAdjust from '../../digitalHuman/attachments/ComposeAdjust.vue'
import DhSection from '../../digitalHuman/DhSection.vue'
import { insertMention, remapMentions, invalidMentions } from '../../digitalHuman/attachments/mentions.js'
import WsLayout from '../../components/workspace/WsLayout.vue'
import DigitalHumanShowcase from '../../components/workspace/DigitalHumanShowcase.vue'
import RechargeDialog from '../../components/RechargeDialog.vue'
import PublishDialog from '../../components/PublishDialog.vue'
import { getProxyStatus, getWallet, asr, chat, isInsufficient } from '../../proxyClient'
import { SHOWCASE } from '../../site/siteContent.js'
import { useUser } from '../../store'
import { confirmProxyCost, showInsufficientBalance } from '../../proxyCost'
import { pickFile, downloadUrl } from '../../mediaIo'
import { GEN_VIDEO_SIZES } from '../../aiCatalog'
import {
  listSources, listPresets, shapePlanFields, presetPreviewUrl, canUsePreset,
  uploadAsset, deleteAsset, makePlan, analyzePrompt, productScript, probeMedia, recompose,
  DH_ACCEPT, DH_LABEL,
} from '../../dhClient'
import { runOps, pollCompose } from '../../dhRunner'
import { digitalHumanTasks, safeDigitalHumanResultUrl, canRecoverDigitalHumanHistory } from '../../digitalHuman/taskCoordinator.js'
import { presetPosterUrl } from '../../shared/presets/dh/v1/posters.js'
import OssImage from '../../shared/media/OssImage.vue'
import DigitalHumanTour from '../../shared/digital-human/DigitalHumanTour.vue'
import {
  shouldStartDigitalHumanTour, completeDigitalHumanTour, resetDigitalHumanTour,
} from '../../shared/digital-human/onboarding.mjs'

import { creationClient, outputClient } from '../../creationClient'
import { useGuidedGeneration } from '../../creation/guided-generation-ui'
import GuidedGeneration from '../../creation/GuidedGeneration.vue'
import { guidedWebAdapter } from '../../creation/guided-generation-web'

const digitalHumanSamples = SHOWCASE

const router = useRouter()
const route = useRoute()
const balance = ref(null)
async function loadBalance() { try { balance.value = Number((await getWallet()).total_balance).toFixed(2) } catch (_) {} }
const rechargeVisible = ref(false)
const publishVisible = ref(false)
const status = ref(null)
const available = () => !!(status.value && status.value.enabled && status.value.key_configured)
const openRecharge = () => { rechargeVisible.value = true }
const errText = (e, fb) => (e && e.response && e.response.data && e.response.data.detail) || (e && e.message) || fb
const user = useUser()
const taskOwner = () => {
  const session = user.meSession
  return session?.userId && session.userId === user.me?.id && session.apiOrigin === location.origin
    && session.token === localStorage.getItem('tk') ? `${session.apiOrigin}|${session.userId}` : ''
}
const tourOwner = ref('')
const tourOwnerToken = ref('')
const tourOpen = ref(false)
const tourCurrent = ref(0)
let tourIdentitySequence = 0
function isConfirmedTourSession(owner, confirmedToken, currentToken) {
  return !!owner && !!confirmedToken && confirmedToken === currentToken
}
function invalidateTourIdentity() {
  tourIdentitySequence++
  tourOwner.value = ''
  tourOwnerToken.value = ''
  tourOpen.value = false
  tourCurrent.value = 0
}
function currentConfirmedTourOwner() {
  if (isConfirmedTourSession(tourOwner.value, tourOwnerToken.value, localStorage.getItem('tk'))) return tourOwner.value
  invalidateTourIdentity()
  return ''
}
async function confirmTourIdentity() {
  const sequence = ++tourIdentitySequence
  tourOwner.value = ''
  tourOwnerToken.value = ''
  tourOpen.value = false
  tourCurrent.value = 0
  const token = localStorage.getItem('tk')
  if (!token || typeof user.loadMe !== 'function') return
  try {
    const me = await user.loadMe()
    if (sequence !== tourIdentitySequence || token !== localStorage.getItem('tk') || !me?.id || user.me?.id !== me.id) return
    tourOwnerToken.value = token
    tourOwner.value = `${location.origin}|${me.id}`
  } catch (_) { /* An unconfirmed session must never start or persist onboarding. */ }
}
function onTourStorage(event) {
  if (event.storageArea && event.storageArea !== localStorage) return
  if (event.key !== null && event.key !== 'tk') return
  if (event.newValue === tourOwnerToken.value) return
  invalidateTourIdentity()
  invalidateHistory()
  void connectTaskOwner()
  if (event.newValue) void confirmTourIdentity()
}
const stopTourIdentityWatch = watch(() => user.me?.id, () => { void confirmTourIdentity() }, { immediate: true })
const tourTargets = {
  parse: '[data-tour="parse"]', voice: '[data-tour="voice"]', face: '[data-tour="face"]',
  ratio: '[data-tour="ratio"]', submit: '[data-tour="submit"]',
}
let lastTourOwner = ''
const taskRecord = ref(null)
const taskRecordError = ref('')
const taskPending = computed(() => !!taskRecordError.value || (!!taskRecord.value && !['done', 'failed', 'cancelled'].includes(taskRecord.value.phase)))
let stopTaskSubscription = () => {}
let stopTaskOwnerWatch = () => {}
let taskOwnerSequence = 0
const historyRows = ref([])
const historyLoading = ref(false)
const historyError = ref('')
const historyOffset = ref(0)
const historyTotal = ref(0)
const historyQuerying = ref(0)
let historySequence = 0
let historyScope = null
let pageDisposed = false

// —— 数据 ——
const assets = ref({ portrait: [], product: [], audio: [], actor: [], reference: [] })
const myVoices = ref([])       // 音色库已复刻
const presetVoices = ref([])   // 后台配的系统音色（可能为空）
const uploading = ref('')

const script = ref('')
watch([tourOwner, () => script.value.trim()], ([owner, prompt]) => {
  if (owner !== lastTourOwner) {
    tourOpen.value = false
    tourCurrent.value = 0
    lastTourOwner = owner
  }
  if (!owner || !prompt) { tourOpen.value = false; return }
  if (owner && prompt && shouldStartDigitalHumanTour(localStorage, tourOwner.value)) tourOpen.value = true
}, { immediate: true, flush: 'post' })

async function setTourCurrent(value) {
  const panelForStep = { 1: 'voice', 2: 'face', 3: 'output' }[value]
  if (panelForStep) sections.value[panelForStep] = true
  await nextTick()
  document.querySelector(tourTargets[['parse', 'voice', 'face', 'ratio', 'submit'][value]])
    ?.scrollIntoView({ block: 'center', behavior: 'auto' })
  tourCurrent.value = value
}

function persistTourCompletion() {
  const owner = currentConfirmedTourOwner()
  if (!owner) return
  completeDigitalHumanTour(localStorage, owner)
  tourOpen.value = false
}

function restartTour() {
  const owner = currentConfirmedTourOwner()
  if (!owner) return
  resetDigitalHumanTour(localStorage, owner)
  tourCurrent.value = 0
  tourOpen.value = true
}
const guided = useGuidedGeneration({ route, router, creation: creationClient, outputs: outputClient, adapter: guidedWebAdapter(outputClient), script, tool: 'digital-human' })
const voiceId = ref('')
const audioId = ref(0)         // 选了现成录音就跳过配音
const faceMode = ref('ai')     // ai | portrait | actor | official
const portraitId = ref(0)
const actorId = ref(0)
const presets = ref([])
const presetsLoading = ref(false)
const presetsLoaded = ref(false)
const presetsError = ref('')
const selectedPreset = ref(null)
const officialKind = ref('portrait') // portrait | actor; show official photos first
const previewPreset = ref(null)
const presetPreviewOpen = ref(false)
const previewReady = ref(false)
const presetMediaErrors = ref({})
const presetThumbnailErrors = ref({})
const presetPosterErrors = ref({})
const presetRetryCounts = ref({})
const presetVideoEl = ref(null)
let presetPreviewTrigger = null
const productIds = ref([])
const referenceId = ref(0)
const size = ref('720*1280')
const resolution = ref('720P')
const promptAnalysis = ref(null)
const promptAnalysisBusy = ref(false)
const promptAnalysisConfirmed = ref(false)
// —— 图片附件（add-dh-image-attachments）：顺序即「图N」，提示词用 @图N 引用 ——
const attachments = ref([])          // [{ asset_id, role: insert|reference, note, url, name }]
const attachmentSession = ref(0)
const attachmentRequestGuard = computed(() => {
  const owner = taskOwner(), token = localStorage.getItem('tk')
  return () => {
    if (pageDisposed || !owner || owner !== taskOwner() || token !== localStorage.getItem('tk')) {
      throw new Error('登录账号已变化，请在当前账号重新操作')
    }
  }
})
const insertEnabled = ref(false)     // 服务端开了插图合成，才提供「画面插入」
const attachTray = ref(null)
const scriptInput = ref(null)
const attachmentKey = computed(() => JSON.stringify(attachments.value.map(a => [a.asset_id, a.role, a.note || ''])))
const badMentions = computed(() => invalidMentions(script.value, attachments.value.length))
// 有「画面插入」的图就必须先解析出分镜、核对每镜放哪张图，才能报价
const needsPromptAnalysis = computed(() => attachments.value.some(a => a.role === 'insert')
  || /分镜|口播台词|动作描述|画面描述|画面要求|镜头要求|表演要求|场景描述|人物口型|画面中|镜头|生成一段.*视频|请让.{0,40}(?:挥手|点头|微笑|跑|跳|走|抱|弯腰)|挥手|点头|抱起|跑过来|跑来|跳起来|走向|转身|弯下腰|摇尾巴|定格/.test(script.value))
watch(script, () => { promptAnalysis.value = null; promptAnalysisConfirmed.value = false })
// 附件集合、顺序、用途、备注任一变化，自动分配的结果就不作数了
watch(attachmentKey, () => { promptAnalysis.value = null; promptAnalysisConfirmed.value = false })

async function parsePrompt() {
  const source = script.value.trim()
  if (!source || promptAnalysisBusy.value) return
  if (badMentions.value.length) { ElMessage.warning(`提示词里的 ${badMentions.value.join('、')} 没有对应的附件`); return }
  const key = attachmentKey.value
  promptAnalysisBusy.value = true
  try {
    const result = await analyzePrompt(source, attachments.value)
    if (script.value.trim() !== source || attachmentKey.value !== key) return
    promptAnalysis.value = { ...result, source }
    promptAnalysisConfirmed.value = false
  } catch (e) { ElMessage.error(errText(e, '提示词解析失败')) }
  finally { promptAnalysisBusy.value = false }
}

function updateShots({ shots, unassigned }) {
  if (!promptAnalysis.value) return
  // 手动调过之后，解析时给的提示不一定还成立；确认要重来
  promptAnalysis.value = { ...promptAnalysis.value, shots, unassigned, hints: [] }
  promptAnalysisConfirmed.value = false
}

function insertMentionAt(n) {
  const el = scriptInput.value?.textarea
  const { text, cursor } = insertMention(script.value, el ? el.selectionStart : undefined, n)
  script.value = text
  nextTick(() => { if (el) { el.focus(); el.setSelectionRange(cursor, cursor) } })
}
function remapScript({ before, after }) { script.value = remapMentions(script.value, before, after) }
// 在文案框里直接粘贴截图：打开附件区，进入待上传（单张直接进编辑器打码）
function onScriptPaste(event) {
  const files = [...(event.clipboardData?.files || [])].filter(f => /^image\//.test(f.type))
  if (!files.length || synthRunning.value) return
  event.preventDefault()
  sections.value.attach = true
  nextTick(() => attachTray.value?.addFiles(files, { edit: files.length === 1 }))
}

function confirmPromptAnalysis() {
  if (!promptAnalysis.value || promptAnalysis.value.source !== script.value.trim()) return
  promptAnalysisConfirmed.value = true
  refreshPlan()
}
const sellingPoints = ref('')

// 左栏按「必填在上、可选在下」分组折叠（2026-10-04 用户反馈：一层层的按钮和抽屉看不出该先填什么）。
// 必填组默认展开，可选组默认收起，组头的摘要直接写当前取值，不点开也知道用的是什么。
const sections = ref({ script: true, parse: false, face: false, voice: false, attach: false, output: false })
// 文案组里「AI 帮我写 / 从视频提取」两个辅助抽屉，同时只展开一个
const panel = ref('')
const togglePanel = (p) => { panel.value = panel.value === p ? '' : p }
watch(() => sections.value.voice, open => { if (!open) stopPreview() })   // 收起声音组时停掉试听

async function loadSources() {
  try {
    const d = await listSources()
    assets.value = { portrait: [], product: [], audio: [], actor: [], reference: [], ...(d.assets || {}) }
    myVoices.value = d.voices || []
    presetVoices.value = d.preset_voices || []
    insertEnabled.value = !!d.features?.insert_compose
    // 未选择音色时使用 Wan 3.0 原生声音，不额外调用配音。
  } catch (e) { ElMessage.error(errText(e, '加载失败')) }
}

async function loadPresets(force = false) {
  if (presetsLoading.value || (presetsLoaded.value && !force)) return
  presetsLoading.value = true
  presetsError.value = ''
  try {
    const data = await listPresets()
    if (!Array.isArray(data.rows)) throw new Error('官方素材目录格式有误')
    presets.value = data.rows.filter((row) => row.kind === 'portrait' || row.kind === 'actor')
    if (selectedPreset.value) selectedPreset.value = presets.value.find((row) => row.id === selectedPreset.value.id
      && row.version === selectedPreset.value.version) || null
    presetsLoaded.value = true
  } catch (e) {
    presetsError.value = errText(e, '官方素材暂时无法加载，请稍后重试')
  } finally {
    presetsLoading.value = false
  }
}

const imagePresets = computed(() => presets.value.filter((row) => row.kind === 'portrait'))
const videoPresets = computed(() => presets.value.filter((row) => row.kind === 'actor'))

function chooseOfficialKind(kind) {
  if (officialKind.value === kind) return
  if (selectedPreset.value?.kind !== kind) selectedPreset.value = null
  closePresetPreview()
  officialKind.value = kind
}

function closePresetPreview() {
  if (presetVideoEl.value) presetVideoEl.value.pause()
  presetPreviewOpen.value = false
}

function resetPresetPreview() {
  previewPreset.value = null
  previewReady.value = false
  if (presetPreviewTrigger?.isConnected) presetPreviewTrigger.focus()
  presetPreviewTrigger = null
}

function openPresetPreview(row, event) {
  if (presetMediaErrors.value[row.id] || presetThumbnailErrors.value[row.id]) {
    presetRetryCounts.value = {
      ...presetRetryCounts.value,
      [row.id]: (presetRetryCounts.value[row.id] || 0) + 1,
    }
    const next = { ...presetMediaErrors.value }
    delete next[row.id]
    presetMediaErrors.value = next
    const thumbnails = { ...presetThumbnailErrors.value }
    delete thumbnails[row.id]
    presetThumbnailErrors.value = thumbnails
  }
  if (presetVideoEl.value) presetVideoEl.value.pause()
  presetPreviewTrigger = event?.currentTarget || null
  previewPreset.value = row
  previewReady.value = false
  presetPreviewOpen.value = true
}

function retryPresetPreview() {
  const row = previewPreset.value
  if (!row) return
  presetRetryCounts.value = {
    ...presetRetryCounts.value,
    [row.id]: (presetRetryCounts.value[row.id] || 0) + 1,
  }
  const next = { ...presetMediaErrors.value }
  delete next[row.id]
  presetMediaErrors.value = next
  previewReady.value = false
}

function usePreset(row) {
  if (!canUsePreset(previewPreset.value, row, previewReady.value, presetMediaErrors.value)) return
  selectedPreset.value = row
  portraitId.value = 0
  actorId.value = 0
  closePresetPreview()
}

function presetMediaFailed(row) {
  if (!row || previewPreset.value?.id !== row.id) return
  presetMediaErrors.value = { ...presetMediaErrors.value, [row.id]: true }
  previewReady.value = false
  if (selectedPreset.value?.id === row.id) selectedPreset.value = null
}

watch(presetPreviewOpen, (open) => {
  if (!open && presetVideoEl.value) presetVideoEl.value.pause()
})

watch(faceMode, (mode) => {
  if (mode === 'official') {
    officialKind.value = 'portrait'
    loadPresets()
  }
  else {
    officialKind.value = 'portrait'
    selectedPreset.value = null
    closePresetPreview()
  }
})
watch(() => sections.value.face, open => { if (!open) closePresetPreview() })

// —— 素材上传 / 删除（在各自抽屉里用）——
async function addAsset(kind) {
  const wan3Accept = { audio: '.mp3,.wav', actor: '.mp4,.mov' }
  const file = await pickFile(wan3Accept[kind] || DH_ACCEPT[kind])
  if (!file) return
  uploading.value = kind
  try {
    const meta = await probeMedia(file, kind)
    const row = await uploadAsset(file, kind, { meta })
    assets.value[kind] = [row, ...(assets.value[kind] || [])]
    pickAsset(kind, row.id)     // 刚传完显然是想用它
    ElMessage.success(`${DH_LABEL[kind]}已添加`)
  } catch (e) { ElMessage.error(errText(e, '上传失败')) } finally { uploading.value = '' }
}

async function removeAsset(kind, row) {
  try {
    await ElMessageBox.confirm(`删除「${row.name}」？`, '确认删除',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch (_) { return }
  try {
    await deleteAsset(row.id)
    assets.value[kind] = assets.value[kind].filter((a) => a.id !== row.id)
    if (portraitId.value === row.id) portraitId.value = 0
    if (actorId.value === row.id) actorId.value = 0
    if (audioId.value === row.id) audioId.value = 0
    if (referenceId.value === row.id) referenceId.value = 0
    productIds.value = productIds.value.filter((i) => i !== row.id)
  } catch (e) { ElMessage.error(errText(e, '删除失败')) }
}

function pickAsset(kind, id) {
  if (kind === 'product') {
    productIds.value = productIds.value.includes(id)
      ? productIds.value.filter((i) => i !== id) : [...productIds.value, id]
  } else if (kind === 'portrait') {
    portraitId.value = portraitId.value === id ? 0 : id
    if (portraitId.value) faceMode.value = 'portrait'
  } else if (kind === 'actor') {
    actorId.value = actorId.value === id ? 0 : id
    if (actorId.value) faceMode.value = 'actor'
  } else if (kind === 'audio') {
    audioId.value = audioId.value === id ? 0 : id
    if (audioId.value) voiceId.value = ''    // 用录音就不再配音
  } else if (kind === 'reference') {
    referenceId.value = referenceId.value === id ? 0 : id
  }
}
const isPicked = (kind, id) => ({
  product: productIds.value.includes(id), portrait: portraitId.value === id,
  actor: actorId.value === id, audio: audioId.value === id, reference: referenceId.value === id,
}[kind])

// —— 摘要条上的三个标签 ——
// 两类音色对前端是同一种东西，只是 model 不同（系统音色走 Qwen-TTS，自有音色走 CosyVoice）
const allVoices = computed(() => [...presetVoices.value, ...myVoices.value])
const currentVoice = computed(() => allVoices.value.find((v) => v.voice_id === voiceId.value))
// 传给 /api/dh/plan，让服务端知道这个音色该用哪条云侧链路
const voiceModel = computed(() => (currentVoice.value && currentVoice.value.model) || '')

const voiceLabel = computed(() => {
  if (audioId.value) {
    const a = assets.value.audio.find((x) => x.id === audioId.value)
    return a ? `我的录音 · ${a.name}` : '我的录音'
  }
  return currentVoice.value ? currentVoice.value.name : '模型自动配音'
})

// 试听：系统音色的样本是预生成的（音色固定所以可以预生成），自有音色用复刻样本
const previewing = ref('')
let previewAudio = null

/** 停止试听。组件销毁、收起抽屉时都得调——游离的 Audio 元素不会随组件一起消失。 */
function stopPreview() {
  if (previewAudio) {
    try { previewAudio.pause() } catch (_) { /* 已销毁，忽略 */ }
    previewAudio = null
  }
  previewing.value = ''
}

function playPreview(v) {
  const same = previewing.value === v.voice_id
  stopPreview()
  if (same) return
  if (!v.sample_url) { ElMessage.info('这个音色暂时没有试听样本'); return }
  previewing.value = v.voice_id
  previewAudio = new Audio(v.sample_url)
  previewAudio.onended = () => { previewing.value = '' }
  previewAudio.onerror = () => { previewing.value = ''; ElMessage.error('试听加载失败') }
  previewAudio.play().catch(() => { previewing.value = '' })
}
const faceLabel = computed(() => {
  if (faceMode.value === 'official') return selectedPreset.value
    ? `官方${selectedPreset.value.kind === 'actor' ? '视频' : '照片'} · ${selectedPreset.value.name}`
    : officialKind.value === 'actor' ? '官方视频 · 未选择' : '官方照片 · 未选择'
  if (faceMode.value === 'portrait' && portraitId.value) return '我的照片'
  if (faceMode.value === 'actor' && actorId.value) return '我的出镜视频'
  return 'AI 生成形象'
})
const sizeLabel = computed(() =>
  (GEN_VIDEO_SIZES.find((s) => s.value === size.value) || {}).label || size.value)

// —— 分组组头的摘要（收起时显示）——
// 摘要是拼出来的句子，按片段各自翻译再拼，英文界面才不会漏中文
const scriptSummary = computed(() => script.value.trim() ? t('已写 {n} 字', { n: script.value.trim().length }) : t('未填写'))
// 解析是「按需必填」：写了动作/分镜或有插入图时它排进必填区第 2 步并自动展开；纯口播时退到可选区
watch(needsPromptAnalysis, need => { if (need) sections.value.parse = true }, { immediate: true })
const parseConfirmed = computed(() => promptAnalysisConfirmed.value && promptAnalysis.value?.source === script.value.trim())
const parseSummary = computed(() => {
  if (!needsPromptAnalysis.value) return t('纯口播，无需解析')
  if (parseConfirmed.value) return t('已确认')
  return t(promptAnalysis.value?.source === script.value.trim() ? '已解析，待确认' : '待解析')
})
const faceSummary = computed(() => t(faceLabel.value))
const faceIncomplete = computed(() => faceMode.value === 'official' && !selectedPreset.value)
const attachSummary = computed(() => {
  if (!attachments.value.length) return t('未添加')
  const inserts = attachments.value.filter(a => a.role === 'insert').length
  return t('{n} 张（插入 {a} · 参考 {b}）', { n: attachments.value.length, a: inserts, b: attachments.value.length - inserts })
})
const outputSummary = computed(() => `${t(sizeLabel.value)} · ${resolution.value}`)
const voiceSummary = computed(() => t(voiceLabel.value))

// —— 文案的三个来源 ——
const scriptRunning = ref('')

async function writeFromProducts() {
  if (!productIds.value.length) { ElMessage.warning('先选一张产品图'); return }
  try {
    await confirmProxyCost({ kind: 'vl-image', model: 'qwen-vl-max' }, { onRecharge: openRecharge })
  } catch (e) { if (e === 'cancel' || e === 'recharge') return; ElMessage.error(errText(e, '暂不可用')); return }
  scriptRunning.value = 'product'
  try {
    const r = await productScript({
      product_ids: productIds.value.slice(0, 4),
      portrait_id: portraitId.value || 0,
      selling_points: sellingPoints.value,
      seconds: 0,
    })
    script.value = r.script || ''
    panel.value = ''
    ElMessage.success('文案已生成，可以直接改')
    loadBalance()
  } catch (e) {
    if (isInsufficient(e)) openRecharge(); else ElMessage.error(errText(e, '生成失败'))
  } finally { scriptRunning.value = '' }
}

async function extractFromReference() {
  const r0 = assets.value.reference.find((a) => a.id === referenceId.value)
  if (!r0) { ElMessage.warning('先选一个参考视频'); return }
  try {
    await confirmProxyCost({ kind: 'asr' }, { onRecharge: openRecharge })
  } catch (e) { if (e === 'cancel' || e === 'recharge') return; ElMessage.error(errText(e, '暂不可用')); return }
  scriptRunning.value = 'asr'
  try {
    const r = await asr({ file_url: r0.url, model: 'fun-asr', note: '数字人·参考视频取文案' })
    script.value = r.text || ''
    if (r.text) { panel.value = ''; ElMessage.success('文案已提取') } else ElMessage.warning('未识别到文本')
    loadBalance()
  } catch (e) {
    if (isInsufficient(e)) openRecharge(); else ElMessage.error(errText(e, '提取失败'))
  } finally { scriptRunning.value = '' }
}

async function rewriteScript() {
  if (!script.value.trim()) return
  try {
    await confirmProxyCost({ kind: 'chat', model: 'qwen-plus' }, { onRecharge: openRecharge })
  } catch (e) { if (e === 'cancel' || e === 'recharge') return; ElMessage.error(errText(e, '暂不可用')); return }
  scriptRunning.value = 'rewrite'
  try {
    const r = await chat({
      model: 'qwen-plus',
      system: '你是短视频口播文案二创助手。在保持原意与信息量的前提下，把用户文案改写得更口语、更有节奏、更适合口播，直接输出改写后的文案，不要解释。',
      user: script.value, note: '数字人·文案改写',
    })
    if (r.content) { script.value = r.content; ElMessage.success('已改写') }
    loadBalance()
  } catch (e) {
    if (isInsufficient(e)) openRecharge(); else ElMessage.error(errText(e, '改写失败'))
  } finally { scriptRunning.value = '' }
}


function currentToolInput() {
  const analyzed = promptAnalysisConfirmed.value && promptAnalysis.value?.source === script.value.trim() ? promptAnalysis.value : null
  return {script:analyzed?.script ?? script.value,...shapePlanFields(faceMode.value,portraitId.value,actorId.value,selectedPreset.value),audio_id:audioId.value,product_ids:[...productIds.value],voice_id:voiceId.value,voice_model:voiceModel.value,size:size.value,face_prompt:analyzed?.facePrompt ?? '',generation_mode:'wan3',resolution:resolution.value,duration:-1,
    attachments:attachments.value.map(a=>({asset_id:a.asset_id,role:a.role,note:a.note||''})),
    shots:(analyzed?.shots||[]).map(s=>({index:s.index,start:s.start,end:s.end,action:s.action||'',note:s.note||'',line:s.line||'',images:[...(s.images||[])],layout:s.layout||null}))}
}
function generationAssetRefs(input) {
  const ids=[input.actor_id,input.portrait_id,input.audio_id,...input.product_ids,...(input.attachments||[]).map(a=>a.asset_id)].filter(Boolean)
  const refs=[...new Set(ids)].map(id=>({namespace:'dh_asset',id:String(id),version:'1',storage_scope:'cloud'}))
  const ownVoice=myVoices.value.find(v=>v.voice_id===input.voice_id)
  if(!input.audio_id && ownVoice?.id) refs.push({namespace:'voice_profile',id:String(ownVoice.id),version:'1',storage_scope:'cloud'})
  return refs
}
function useProjectAsset(asset) {
  const ref=asset.reference
  if(ref.namespace!=='dh_asset'){ElMessage.info('此素材需先在数字人素材台导入并关联，当前入口可直接选择已关联的数字人素材');return}
  const entry=Object.entries(assets.value).find(([,rows])=>rows.some(a=>String(a.id)===String(ref.id)))
  if(!entry){ElMessage.error('原素材已不可访问，请回素材台核实');return}
  const [kind]=entry
  if(kind==='portrait'||kind==='actor')faceMode.value=kind
  pickAsset(kind,Number(ref.id))
}
const planToolInput = ref('')

// —— 计划（服务端编排，只读、不扣费）——
const plan = ref(null)
const planError = ref('')
let planSeq = 0

async function refreshPlan() {
  const seq = ++planSeq
  planError.value = ''
  // 参考录音只提供声音风格，台词始终来自文案。
  if (!available() || !script.value.trim() || badMentions.value.length || (needsPromptAnalysis.value && !promptAnalysisConfirmed.value)
    || (faceMode.value === 'official' && !selectedPreset.value)) {
    plan.value = null
    return
  }
  try {
    const planInputs=currentToolInput()
    const p = await makePlan(planInputs)
    if (seq !== planSeq) return
    // 认识的路线：[tts] → wan3 → [compose]（有插入图时在生成后合成插图）
    const kinds = Array.isArray(p.ops) ? p.ops.map(op => op.op) : []
    const wan3At = kinds.indexOf('wan3')
    if (wan3At < 0 || kinds.some(k => !['tts', 'wan3', 'compose'].includes(k))
      || kinds.slice(wan3At + 1).some(k => k !== 'compose') || kinds.filter(k => k === 'compose').length > 1) {
      throw new Error('合成方案已过期，请升级服务后重新报价')
    }
    plan.value = p
    planToolInput.value=JSON.stringify(planInputs)
  } catch (e) {
    if (seq !== planSeq) return
    plan.value = null
    planError.value = errText(e, '暂时算不出合成方案')
  }
}

let planTimer = 0
watch([script, voiceId, audioId, faceMode, portraitId, actorId, selectedPreset, productIds, size, promptAnalysisConfirmed, resolution, attachmentKey],
  () => { clearTimeout(planTimer); planTimer = setTimeout(refreshPlan, 400) })

// —— 合成 ——
const synthRunning = ref(false)
const synthConfirming = ref(false)
const synthStage = ref('')
const result = ref('')
const showSteps = ref(false)
const settledCost = ref(0)
const hasSettledCost = ref(false)
const billingPending = ref(false)
function recordCost(amount) {
  if (amount == null || !Number.isFinite(Number(amount))) { billingPending.value = true; return }
  settledCost.value = Math.round((settledCost.value + Number(amount)) * 100) / 100
  hasSettledCost.value = true
}
function applyTaskSnapshot(row) {
  taskRecord.value = row
  taskRecordError.value = ''
  if (!row) return
  synthStage.value = row.stage || ''
  billingPending.value = !!row.billingPending
  settledCost.value = Number(row.cost) || 0
  hasSettledCost.value = row.phase === 'done' || settledCost.value > 0
  if (row.result) result.value = row.result
  synthRunning.value = digitalHumanTasks.hasActive(taskOwner())
}

function taskStatusLabel(status) {
  switch (status) {
    case 'idle': return '待继续'
    case 'submitting': return '提交中'
    case 'polling':
    case 'running': return '生成中'
    case 'done':
    case 'success': return '已完成'
    case 'failed': return '失败'
    case 'unknown': return '结果待核实'
    case 'cancelled': return '已停止'
    default: return '结果待核实'
  }
}

const canSynth = computed(() => !!taskOwner() && available() && !synthRunning.value && !synthConfirming.value && (guided.active.value || !taskPending.value)
  && !badMentions.value.length
  && (!needsPromptAnalysis.value || (promptAnalysisConfirmed.value && promptAnalysis.value?.source === script.value.trim()))
  && !!plan.value && planToolInput.value === JSON.stringify(currentToolInput())
  && (faceMode.value !== 'official' || (!!selectedPreset.value
    && selectedPreset.value.kind === officialKind.value && !presetsLoading.value && !presetsError.value))
  && !!(plan.value.ops || []).length && (!guided.active.value || !guided.blocked.value))

// 按钮下面那行小字：永远告诉用户「现在为什么不能点 / 点下去要花多少」
const hint = computed(() => {
  if (!guided.active.value && taskPending.value) return taskRecordError.value || '请先核对原任务，避免重复计费'
  if (!script.value.trim()) return '先写一段文案——想让数字人说什么'
  if (badMentions.value.length) return `提示词里的 ${badMentions.value.join('、')} 没有对应的附件`
  if (needsPromptAnalysis.value && !promptAnalysisConfirmed.value) return attachments.value.some(a => a.role === 'insert')
    ? '请先解析提示词，核对每镜放哪几张图' : '请先解析并核对口播与动作描述'
  if (faceMode.value === 'official' && presetsLoading.value) return '正在加载官方素材…'
  if (faceMode.value === 'official' && presetsError.value) return presetsError.value
  if (faceMode.value === 'official' && !selectedPreset.value) return officialKind.value === 'actor'
    ? '先预览并选用一段官方视频' : '先预览并选用一张官方照片'
  if (planError.value) return planError.value
  if (!plan.value) return '正在估算费用…'
  const estimate = plan.value.estimate
  return `${estimate.is_hold ? '预扣上限' : '约'} ¥${estimate.total.toFixed(2)} · 时长由模型自动评估`
})

async function synth() {
  await synthLocked()
}

function sameHistorySession(scope) {
  return !pageDisposed && !!scope?.owner && !!user.me?.id && !!scope.token
    && scope.owner === taskOwner() && scope.token === localStorage.getItem('tk')
}
function invalidateHistory() {
  historySequence++
  historyScope = null
  historyRows.value = []
  historyError.value = ''
  historyLoading.value = false
  historyQuerying.value = 0
  historyTotal.value = 0
}
async function loadHistory(offset = historyOffset.value) {
  const scope = { owner: taskOwner(), token: localStorage.getItem('tk'), sequence: ++historySequence }
  if (!sameHistorySession(scope)) { invalidateHistory(); return }
  if (historyScope && !sameHistorySession(historyScope)) historyRows.value = []
  historyLoading.value = true
  historyError.value = ''
  try {
    const response = await digitalHumanTasks.listHistory({ ...scope, offset, limit: 20 })
    if (scope.sequence !== historySequence) return
    if (!sameHistorySession(scope)) { invalidateHistory(); return }
    historyScope = scope
    historyRows.value = (response.rows || []).filter(row => row.kind === 'synth')
    historyOffset.value = offset
    historyTotal.value = Number(response.total) || 0
  } catch (error) {
    if (scope.sequence !== historySequence) return
    if (!sameHistorySession(scope)) { invalidateHistory(); return }
    historyError.value = error.message || '历史记录加载失败，请重试'
  } finally {
    if (scope.sequence === historySequence) historyLoading.value = false
  }
}
function openHistoryResult(row) {
  if (!sameHistorySession(historyScope) || !historyRows.value.includes(row)) { invalidateHistory(); return }
  const url = safeDigitalHumanResultUrl(row)
  if (url) window.open(url, '_blank', 'noopener,noreferrer')
}
async function recoverHistoryTask(row) {
  if (!sameHistorySession(historyScope) || !historyRows.value.includes(row)) { invalidateHistory(); return }
  if (historyQuerying.value || synthRunning.value || !canRecoverDigitalHumanHistory(row)) return
  const scope = { ...historyScope }
  historyQuerying.value = row.id
  try {
    await digitalHumanTasks.recoverHistory({ owner: scope.owner, token: scope.token, historyId: row.id, offset: historyOffset.value })
    if (sameHistorySession(scope)) await loadHistory()
  } catch (error) {
    if (sameHistorySession(scope)) historyError.value = error.message || '查询失败，原任务已保留'
  } finally {
    if (sameHistorySession(scope)) { historyQuerying.value = 0; loadBalance() }
  }
}

async function synthLocked() {
  if (synthRunning.value || synthConfirming.value || (!guided.active.value && taskPending.value)) return
  if (!taskOwner()) { ElMessage.error('请先确认当前登录账号后再合成'); return }
  if (needsPromptAnalysis.value && !promptAnalysisConfirmed.value) { ElMessage.warning('请先解析并确认提示词'); return }
  synthConfirming.value = true
  try {
  const owner = taskOwner()
  const token = localStorage.getItem('tk')
  const isCurrent = () => owner === taskOwner() && token === localStorage.getItem('tk')
  const assertCurrent = () => { if (!isCurrent()) throw Error('登录状态已变化，已停止后续收费步骤，请回原账号核对任务') }
  try { if(guided.active.value) guided.assertReady(); await refreshPlan() } catch(e) { ElMessage.error(e.message); return }
  if (!isCurrent()) return
  if(!plan.value || planToolInput.value!==JSON.stringify(currentToolInput())) { ElMessage.warning('输入已变化，请等待重新报价'); return }
  const frozenInput=JSON.parse(JSON.stringify(currentToolInput()))
  const frozenPlan=JSON.parse(JSON.stringify(plan.value))
  const est = frozenPlan.estimate
  if (est.enough === false) {
    await showInsufficientBalance({ ...est, title: '数字人合成' }, { onRecharge: openRecharge }).catch(() => {})
    return
  }
  const rows = est.items.map((i) => `<div>${i.label}：<b>¥${i.amount.toFixed(2)}</b>${i.note ? `<br>${i.note}` : ''}</div>`).join('')
  try {
    await ElMessageBox.confirm(
      `<div style="line-height:1.9">${rows}`
      + `<div style="margin-top:4px">${est.is_hold ? '本次预扣上限' : '本次合计'}：<b style="color:var(--color-error-normal)">约 ¥${est.total.toFixed(2)}</b></div>`
      + `<div style="color:var(--color-text-secondary);font-size:var(--font-size-meta);margin-top:4px">`
      + '时长由 Wan 3.0 自动评估，视频按输入与输出合计最多 30 秒预扣，成功后按实际用量结算并退回差额。'
      + '参考音色、台词和口型可能有差异。明确失败退回该步费用；查询不明时费用待核实。</div></div>',
      '确认合成', { confirmButtonText: '确认并开始', cancelButtonText: '取消', dangerouslyUseHTMLString: true, type: 'warning' })
  } catch (_) { return }

  if (!isCurrent()) return
  if(JSON.stringify(frozenInput)!==JSON.stringify(currentToolInput())) { ElMessage.warning('输入已变化，请重新确认报价'); return }
  const ops = frozenPlan.ops
  settledCost.value = 0; hasSettledCost.value = false; billingPending.value = false
  if(guided.active.value) {
    synthRunning.value=true
    try {
      const row=await guided.generate({toolInput:frozenInput,assetRefs:generationAssetRefs(frozenInput),parameters:{mode:'official',provider:'dashscope',model:ops.at(-1)?.model || 'wan3.0-video'},quote:{amount:est.total},execution:{ops}},
        (hooks,execution)=>runOps(execution.ops,{...hooks,assertExecution:()=>{hooks.assertExecution();assertCurrent()},onProgress:t=>{synthStage.value=t},onCost:amount=>{assertCurrent();recordCost(amount)}}))
      assertCurrent()
      result.value=row.result
    } catch(e) { if(e.billing_status === 'pending' || e.task_status === 'UNKNOWN') billingPending.value = true; ElMessage.error(e.message||'生成结果待核实') }
    finally {synthRunning.value=false;synthStage.value=''}
    return
  }
  synthRunning.value = true
  result.value = ''
  taskRecordError.value = ''
  void digitalHumanTasks.start({ owner, token, frozenInput, frozenPlan }).then(row => {
    if (owner !== taskOwner() || token !== localStorage.getItem('tk')) return
    applyTaskSnapshot(row)
    if (row?.phase === 'done') ElMessage.success('合成完成')
    else if (row?.error) ElMessage.error(row.error)
  }).catch(e => {
    if (owner !== taskOwner() || token !== localStorage.getItem('tk')) return
    ElMessage.error(e.message || '无法锁定生成任务，本次尚未提交')
  }).finally(() => {
    if (owner !== taskOwner() || token !== localStorage.getItem('tk')) return
    synthRunning.value = false
    synthStage.value = ''
    loadBalance()
    void loadHistory()
  })
  } finally { synthConfirming.value = false }
}

// —— 插图合成的收尾操作：重试 / 调整后重渲（人物不重新生成）——
const composeBusy = ref(false)
const composeStage = ref('')
const adjustOpen = ref(false)
const composePending = computed(() => taskRecord.value?.phase === 'idle' && !!taskRecord.value?.raw
  && (taskRecord.value?.remainingSteps || []).length > 0)

async function runRecompose(items = null) {
  const id = taskRecord.value?.composeId
  const owner = taskOwner(), token = localStorage.getItem('tk')
  if (!id || !owner || composeBusy.value) return
  const isCurrent = () => !pageDisposed && owner === taskOwner() && token === localStorage.getItem('tk')
  const assertExecution = () => {
    if (!isCurrent()) throw new Error('登录账号已变化，请在当前账号重新操作')
  }
  try {
    await ElMessageBox.confirm(items
      ? '按调整后的时间和版式重新合成插图：只重新渲染，人物不重新生成；按次收云端导出费（1 分钟内 ¥0.60）。'
      : '重新合成插图：人物不重新生成；按次收云端导出费（1 分钟内 ¥0.60），台词对齐若需重做另计。',
    '重新合成插图', { type: 'warning', confirmButtonText: '确认并合成', cancelButtonText: '取消' })
  } catch (_) { return }
  if (!isCurrent()) return
  composeBusy.value = true
  try {
    await recompose(id, items, { assertExecution })
    assertExecution()
    const out = await pollCompose(id, { assertExecution, onTick: st => {
      assertExecution()
      composeStage.value = st.stage_text || ''
    } })
    assertExecution()
    if (out.stage === 'done' && out.final_url) {
      const updated = await digitalHumanTasks.setComposedResult(owner, { composeId: id, finalUrl: out.final_url, cost: out.render_cost })
      if (!isCurrent()) return
      applyTaskSnapshot(updated)
      adjustOpen.value = false
      ElMessage.success('插图已重新合成')
    } else ElMessage.error(out.error || '插图合成失败')
  } catch (e) { if (isCurrent()) ElMessage.error(errText(e, '重新合成失败')) }
  finally {
    if (isCurrent()) { composeBusy.value = false; composeStage.value = ''; loadBalance(); void loadHistory() }
  }
}

async function recoverTask() {
  if (synthRunning.value || !taskPending.value || !taskRecord.value?.taskId) return
  const owner = taskOwner(), token = localStorage.getItem('tk')
  synthRunning.value = true
  try {
    const row = await digitalHumanTasks.recover(owner)
    if (owner !== taskOwner() || token !== localStorage.getItem('tk')) return
    applyTaskSnapshot(row)
    if (row?.phase !== 'done' && row?.error) ElMessage.info(row.error)
  } catch (e) { ElMessage.error(e.message || '查询失败，原任务已保留') }
  finally { if (owner === taskOwner() && token === localStorage.getItem('tk')) { synthRunning.value = false; loadBalance(); void loadHistory() } }
}

async function continueIdleTask() {
  if (synthRunning.value || synthConfirming.value || taskRecord.value?.phase !== 'idle') return
  const owner = taskOwner(), token = localStorage.getItem('tk')
  if (!owner) return
  const { operationId, next, cost, confirmedTotal, remainingSteps } = taskRecord.value
  synthConfirming.value = true
  try {
    await ElMessageBox.confirm(
      `已确认费用 ¥${Number(cost || 0).toFixed(2)}。将复用已完成步骤的产物，继续原方案剩余步骤：${remainingSteps.join('、')}。原方案总预扣上限 ¥${Number(confirmedTotal || 0).toFixed(2)}，剩余步骤仍按实际用量结算。`,
      '确认继续剩余步骤', { type: 'warning', confirmButtonText: '确认并继续', cancelButtonText: '取消' })
    if (owner !== taskOwner() || token !== localStorage.getItem('tk')) return
    synthRunning.value = true
    const row = await digitalHumanTasks.continueIdle({ owner, token, operationId, next })
    if (owner === taskOwner() && token === localStorage.getItem('tk')) applyTaskSnapshot(row)
  } catch (e) { if (e instanceof Error) ElMessage.error(e.message) }
  finally {
    if (owner === taskOwner() && token === localStorage.getItem('tk')) {
      synthRunning.value = false
      loadBalance()
      void loadHistory()
    }
    synthConfirming.value = false
  }
}

async function stopIdleTask() {
  if (synthRunning.value || taskRecord.value?.phase !== 'idle') return
  const owner = taskOwner(), token = localStorage.getItem('tk')
  try {
    await ElMessageBox.confirm('停止尚未提交的步骤，已发生的配音费用不会退回；重新合成需要重新报价。', '停止剩余步骤', { type: 'warning' })
    if (owner !== taskOwner() || token !== localStorage.getItem('tk')) return
    applyTaskSnapshot(await digitalHumanTasks.cancelIdle(owner, taskRecord.value.operationId))
    void loadHistory()
  } catch (e) { if (e instanceof Error) ElMessage.error(e.message) }
}

async function connectTaskOwner() {
  const sequence = ++taskOwnerSequence
  attachmentSession.value++
  attachments.value = []
  promptAnalysis.value = null
  promptAnalysisConfirmed.value = false
  composeBusy.value = false
  composeStage.value = ''
  adjustOpen.value = false
  invalidateHistory()
  historyOffset.value = 0
  stopTaskSubscription()
  stopTaskSubscription = () => {}
  taskRecord.value = null
  taskRecordError.value = ''
  result.value = ''
  settledCost.value = 0
  hasSettledCost.value = false
  billingPending.value = false
  synthStage.value = ''
  synthRunning.value = false
  const owner = taskOwner(), token = localStorage.getItem('tk')
  if (!owner) return
  const current = () => sequence === taskOwnerSequence && owner === taskOwner() && token === localStorage.getItem('tk') && !pageDisposed
  stopTaskSubscription = digitalHumanTasks.subscribe(owner, row => { if (current()) applyTaskSnapshot(row) })
  try {
    const row = await digitalHumanTasks.bootstrap(owner)
    if (current()) applyTaskSnapshot(row)
  }
  catch (e) { if (current()) taskRecordError.value = e.message || '查询原任务失败' }
  if (current()) await loadHistory(0)
}

onMounted(async () => {
  window.addEventListener('storage', onTourStorage)
  stopTaskOwnerWatch = watch(() => user.meSession, () => { void connectTaskOwner() }, { immediate: true })
  const prefill = sessionStorage.getItem('dh_script_prefill')
  if (prefill && !guided.active.value) { sessionStorage.removeItem('dh_script_prefill'); script.value = prefill }
  try { status.value = await getProxyStatus() } catch (_) {}
  await loadSources()
  await guided.initialize()
  refreshPlan()
  loadBalance()
})

onBeforeUnmount(() => { pageDisposed = true; taskOwnerSequence++; invalidateHistory(); window.removeEventListener('storage', onTourStorage); stopTourIdentityWatch(); stopTaskOwnerWatch(); stopTaskSubscription(); clearTimeout(planTimer); planSeq++; stopPreview(); closePresetPreview() })
</script>

<template>
  <div class="dh" style="height:100%">
    <GuidedGeneration :guided="guided" @asset="useProjectAsset" />
    <WsLayout canvas-label="成片与合成历史">

      <el-alert v-if="status && !available()" type="warning" :closable="false" show-icon
        :title="$t(&quot;AI 能力暂不可用&quot;)" :description="$t(&quot;平台代理服务未开启，请稍后再试或联系客服。&quot;)" />

      <!-- 模式卡 -->
      <div class="ws-card">
        <div class="ws-mode">
          <span class="vtile vt-purple ws-mode-ic"><UserSound :size="26" weight="fill" /></span>
          <div>
            <h2>{{ $t("数字人口播合成") }}</h2>
            <p>{{ $t("Wan 3.0 根据口播文案、参考声音与形象生成有声视频，时长由模型自动评估。") }}</p>
            <button v-if="tourOwner" type="button" class="tour-restart" @click="restartTour">{{ $t("重新查看新手引导") }}</button>
          </div>
        </div>
        <p class="dh-tip">{{ $t("时长由模型自动评估，输入与输出视频合计最多 30 秒；参考音频和出镜视频须为 1–15 秒。音频支持 MP3/WAV，视频支持 MP4/MOV。声音仅作参考，音色、台词和口型可能有差异；过长文案请先缩短。") }}</p>
      </div>

      <!-- 必填：按顺序填，填完即可开始合成 -->
      <!-- 分组顺序用 flex 的 order 控制：「解析并核对」随是否需要在必填区与可选区之间移动，不复制两份 -->
      <p class="dh-group" style="order:1">{{ $t("必填") }}</p>
      <DhSection v-model:open="sections.script" name="script" title="口播文案" required :step="1" style="order:2"
        :summary="scriptSummary" :tone="script.trim() ? 'ok' : 'warn'">
        <div class="composer">
          <el-input ref="scriptInput" v-model="script" type="textarea" :rows="7" maxlength="5000" show-word-limit
            :disabled="synthRunning" class="script" @paste="onScriptPaste"
            :placeholder="$t(&quot;写口播台词，也可写动作与画面描述。未明确标注的内容都作为口播。\n例：动作描述：小狗跑来。口播台词：带它回家吧！&quot;)" />
          <p v-if="badMentions.length" class="mention-err" role="alert">
            {{ $t('提示词里的 {items} 没有对应的附件', { items: badMentions.join('、') }) }}
          </p>
          <p class="d-tip">{{ $t("没有现成文案？可以用下面的工具先生成一份，再在上面改。") }}</p>
          <div class="helpers">
            <button class="helper" :class="{ on: panel === 'product' }" @click="togglePanel('product')">
              <Sparkles :size="14" />{{ $t("AI 帮我写 ") }}<span v-if="productIds.length" class="dot">{{ $t(productIds.length) }}</span>
            </button>
            <button class="helper" :class="{ on: panel === 'ref' }" @click="togglePanel('ref')">
              <Film :size="14" />{{ $t("从视频提取 ") }}</button>
            <button class="helper" :disabled="!script.trim() || !!scriptRunning" @click="rewriteScript">
              <Wand2 :size="14" />{{ $t(scriptRunning === 'rewrite' ? '改写中…' : 'AI 改写') }}
            </button>
          </div>

          <!-- 抽屉 · AI 帮我写（产品图放在这里：它就是写文案用的） -->
          <div v-if="panel === 'product'" class="drawer">
            <p class="d-t">{{ $t("选产品图，AI 看图写口播稿") }}</p>
            <div class="tray">
              <button class="tile add" :disabled="uploading === 'product'" @click="addAsset('product')">
                <Plus :size="16" /><span>{{ $t(uploading === 'product' ? '上传中…' : '加产品图') }}</span>
              </button>
              <div v-for="a in assets.product" :key="a.id" class="tile"
                :class="{ on: isPicked('product', a.id) }" @click="pickAsset('product', a.id)">
                <OssImage :src="a.url" alt="" loading="lazy" />
                <CircleCheck v-if="isPicked('product', a.id)" class="tile-ok" :size="15" />
                <button class="tile-del" @click.stop="removeAsset('product', a)"><Trash2 :size="12" /></button>
              </div>
            </div>
            <div class="d-row">
              <el-input v-model="sellingPoints" size="small" :placeholder="$t(&quot;必须讲到的卖点（可空）&quot;)" style="max-width:260px" />
              <el-button size="small" type="primary" :loading="scriptRunning === 'product'"
                :disabled="!productIds.length" @click="writeFromProducts">{{ $t("生成文案") }}</el-button>
            </div>
          </div>


          <!-- 抽屉 · 从视频提取（参考视频放在这里） -->
          <div v-if="panel === 'ref'" class="drawer">
            <p class="d-t">{{ $t("选一个视频，把里面的口播转成文字") }}</p>
            <div class="tray">
              <button class="tile add" :disabled="uploading === 'reference'" @click="addAsset('reference')">
                <Plus :size="16" /><span>{{ $t(uploading === 'reference' ? '上传中…' : '加视频') }}</span>
              </button>
              <div v-for="a in assets.reference" :key="a.id" class="tile"
                :class="{ on: isPicked('reference', a.id) }" @click="pickAsset('reference', a.id)">
                <video :src="a.url" muted preload="metadata" />
                <span class="tile-n">{{ a.name }}</span>
                <CircleCheck v-if="isPicked('reference', a.id)" class="tile-ok" :size="15" />
                <button class="tile-del" @click.stop="removeAsset('reference', a)"><Trash2 :size="12" /></button>
              </div>
            </div>
            <div class="d-row">
              <el-button size="small" type="primary" :loading="scriptRunning === 'asr'"
                :disabled="!referenceId" @click="extractFromReference">{{ $t("提取文案") }}</el-button>
            </div>
          </div>
        </div>
      </DhSection>

      <DhSection v-model:open="sections.parse" name="parse" title="解析并核对" :required="needsPromptAnalysis"
        :step="needsPromptAnalysis ? 2 : 0" :style="{ order: needsPromptAnalysis ? 3 : 9 }"
        :summary="parseSummary" :tone="!needsPromptAnalysis || parseConfirmed ? 'ok' : 'warn'">
        <p class="d-tip">{{ $t(needsPromptAnalysis
          ? '提示词里有动作、分镜或要插入的图片：先解析，核对口播、动作和每镜放哪几张图，确认后才能开始合成。'
          : '只有口播台词时不用解析；写了动作、分镜或加了要插入的图片才需要。') }}</p>
        <div class="helpers">
          <button class="helper" data-tour="parse"
            :aria-describedby="tourOpen && tourCurrent === 0 ? 'dh-tour-step-parse' : undefined"
            :disabled="!script.trim() || promptAnalysisBusy || !!badMentions.length" @click="parsePrompt">{{ $t(promptAnalysisBusy ? '解析中…' : '解析并预览口播／动作') }}</button>
        </div>
        <div v-if="promptAnalysis && promptAnalysis.source === script.trim()" class="drawer" :aria-label="$t(&quot;提示词解析预览&quot;)">
          <p class="d-t">{{ $t("口播原文：") }}{{ promptAnalysis.script }}</p>
          <p>{{ $t("画面与动作：") }}{{ promptAnalysis.facePrompt || $t("未单独指定") }}</p>
          <p v-for="warning in promptAnalysis.warnings" :key="warning">{{ $t("请核对：") }}{{ $t(warning) }}</p>
          <ShotTable v-if="attachments.length || (promptAnalysis.shots || []).length > 1" :shots="promptAnalysis.shots || []"
            :unassigned="promptAnalysis.unassigned || []" :hints="promptAnalysis.hints || []" :attachments="attachments"
            :constraints="plan?.appended_constraints || []" :disabled="synthRunning" @update="updateShots" />
          <el-button v-if="!promptAnalysisConfirmed" type="primary" @click="confirmPromptAnalysis">{{ $t("确认解析结果") }}</el-button>
          <span v-else role="status">{{ $t("已确认解析结果") }}</span>
        </div>
      </DhSection>

      <!-- 可选：不展开就用默认值 -->
      <p class="dh-group" style="order:5">{{ $t("可选 · 不改就用默认值") }}</p>
      <DhSection v-model:open="sections.face" name="face" style="order:6" title="形象" :summary="faceSummary" :tone="faceIncomplete ? 'warn' : ''"
        data-tour="face" :aria-describedby="tourOpen && tourCurrent === 2 ? 'dh-tour-step-face' : undefined">
        <el-radio-group v-model="faceMode" :disabled="synthRunning" class="seg">
          <el-radio-button value="ai">{{ $t("AI 生成形象") }}</el-radio-button>
          <el-radio-button value="portrait">{{ $t("用我的照片") }}</el-radio-button>
          <el-radio-button value="actor">{{ $t("用我的出镜视频") }}</el-radio-button>
          <el-radio-button value="official">{{ $t("官方预设") }}</el-radio-button>
        </el-radio-group>

        <template v-if="faceMode === 'portrait'">
          <p class="d-tip">{{ $t("上传清晰正脸照，作为成片的人物形象参考。") }}</p>
          <div class="tray">
            <button class="tile add" :disabled="uploading === 'portrait'" @click="addAsset('portrait')">
              <Plus :size="16" /><span>{{ $t(uploading === 'portrait' ? '上传中…' : '加照片') }}</span>
            </button>
            <div v-for="a in assets.portrait" :key="a.id" class="tile"
              :class="{ on: isPicked('portrait', a.id) }" @click="pickAsset('portrait', a.id)">
              <OssImage :src="a.url" alt="" loading="lazy" />
              <CircleCheck v-if="isPicked('portrait', a.id)" class="tile-ok" :size="15" />
              <button class="tile-del" @click.stop="removeAsset('portrait', a)"><Trash2 :size="12" /></button>
            </div>
          </div>
        </template>

        <template v-else-if="faceMode === 'actor'">
          <p class="d-tip">{{ $t("上传 1–15 秒的 MP4/MOV 清晰出镜视频，作为人物与动作参考；参考视频也会计入费用。") }}</p>
          <div class="tray">
            <button class="tile add" :disabled="uploading === 'actor'" @click="addAsset('actor')">
              <Plus :size="16" /><span>{{ $t(uploading === 'actor' ? '上传中…' : '加视频') }}</span>
            </button>
            <div v-for="a in assets.actor" :key="a.id" class="tile"
              :class="{ on: isPicked('actor', a.id) }" @click="pickAsset('actor', a.id)">
              <video :src="a.url" muted preload="metadata" />
              <span class="tile-n">{{ a.name }}</span>
              <CircleCheck v-if="isPicked('actor', a.id)" class="tile-ok" :size="15" />
              <button class="tile-del" @click.stop="removeAsset('actor', a)"><Trash2 :size="12" /></button>
            </div>
          </div>
        </template>

        <template v-else-if="faceMode === 'official'">
          <p class="d-tip">{{ $t("官方素材可直接用于合成，无需上传。默认展示图片资源，也可切换到视频资源；点击素材即可预览选用。") }}</p>
          <div class="preset-kind-picker" role="group" :aria-label="$t(&quot;选择官方资源类型&quot;)">
            <button type="button" class="preset-kind-button" :class="{ active: officialKind === 'portrait' }"
              :aria-pressed="officialKind === 'portrait'" :disabled="synthRunning"
              @click="chooseOfficialKind('portrait')">
              <Image :size="22" aria-hidden="true" />
              <span>{{ $t("图片资源") }}</span>
              <small v-if="presetsLoaded">{{ $t(imagePresets.length) }}{{ $t(" 张") }}</small>
            </button>
            <button type="button" class="preset-kind-button" :class="{ active: officialKind === 'actor' }"
              :aria-pressed="officialKind === 'actor'" :disabled="synthRunning"
              @click="chooseOfficialKind('actor')">
              <Film :size="22" aria-hidden="true" />
              <span>{{ $t("视频资源") }}</span>
              <small v-if="presetsLoaded">{{ $t(videoPresets.length) }}{{ $t(" 段") }}</small>
            </button>
          </div>
          <p v-if="presetsLoading" class="preset-state" role="status">{{ $t("正在加载官方素材…") }}</p>
          <div v-else-if="presetsError" class="preset-state preset-error" role="alert">
            <span>{{ $t(presetsError) }}</span>
            <button type="button" class="preset-retry" @click="loadPresets(true)">{{ $t("重试") }}</button>
          </div>
          <div v-else-if="presetsLoaded && !presets.length" class="preset-state">{{ $t(" 暂无可用的官方素材。") }}<button type="button" class="preset-retry" @click="loadPresets(true)">{{ $t("重试") }}</button>
          </div>
          <template v-else>
            <div v-if="selectedPreset" class="preset-selected" role="status">
              <CircleCheck :size="18" />
              <span>{{ $t("当前使用：") }}{{ $t(selectedPreset.name) }}（{{ $t(selectedPreset.kind === 'actor' ? '视频' : '照片') }}）</span>
              <button type="button" :disabled="synthRunning" @click="selectedPreset = null">{{ $t("清除选择") }}</button>
            </div>
            <section v-if="officialKind === 'portrait' && imagePresets.length" class="preset-section" :aria-label="$t(&quot;官方照片&quot;)">
              <h3>{{ $t("官方照片") }}</h3>
              <div class="preset-grid">
                <button v-for="row in imagePresets" :key="row.id" type="button" class="preset-card"
                  :class="{ active: previewPreset?.id === row.id, chosen: selectedPreset?.id === row.id }"
                  :disabled="synthRunning"
                  :aria-pressed="selectedPreset?.id === row.id" @click="openPresetPreview(row, $event)">
                  <span class="preset-thumb">
                    <OssImage v-if="!presetThumbnailErrors[row.id]"
                      :src="presetPreviewUrl(row.poster_url || row.url, presetRetryCounts[row.id])"
                      :alt="$t(row.name)" loading="lazy"
                      @error="presetThumbnailErrors = { ...presetThumbnailErrors, [row.id]: true }" />
                    <Image v-else :size="32" aria-hidden="true" />
                  </span>
                  <span class="preset-name">{{ $t(row.name) }}</span>
                  <span v-if="presetMediaErrors[row.id]" class="preset-card-status">{{ $t("预览失败 · 点击重试") }}</span>
                  <span v-else-if="presetThumbnailErrors[row.id]" class="preset-card-status">{{ $t("缩略图不可用 · 点击预览") }}</span>
                  <span v-else-if="selectedPreset?.id === row.id" class="preset-card-status">{{ $t("使用中") }}</span>
                  <span v-else class="preset-card-status">{{ $t("点击预览") }}</span>
                </button>
                <a class="preset-card preset-more" href="https://www.liblib.art/" target="_blank"
                  rel="noopener noreferrer" :aria-label="$t(&quot;前往 LiblibAI 查找更多图片资源&quot;)">
                  <span class="preset-thumb preset-more-thumb"><Plus :size="32" aria-hidden="true" /></span>
                  <span class="preset-name">{{ $t("更多") }}</span>
                  <span class="preset-card-status">{{ $t("前往 LiblibAI") }}</span>
                </a>
              </div>
            </section>
            <section v-if="officialKind === 'actor' && videoPresets.length" class="preset-section" :aria-label="$t(&quot;官方视频&quot;)">
              <h3>{{ $t("官方视频") }}</h3>
              <div class="preset-grid">
                <button v-for="row in videoPresets" :key="row.id" type="button" class="preset-card"
                  :class="{ active: previewPreset?.id === row.id, chosen: selectedPreset?.id === row.id }"
                  :disabled="synthRunning"
                  :aria-pressed="selectedPreset?.id === row.id" @click="openPresetPreview(row, $event)">
                  <span class="preset-thumb">
                    <img v-if="presetPosterUrl(row) && !presetPosterErrors[row.id]" :src="presetPosterUrl(row)"
                      :alt="$t(row.name)" loading="lazy"
                      @error="presetPosterErrors = { ...presetPosterErrors, [row.id]: true }" />
                    <Film v-else :size="32" aria-hidden="true" />
                  </span>
                  <span class="preset-name">{{ $t(row.name) }}</span>
                  <span v-if="presetMediaErrors[row.id]" class="preset-card-status">{{ $t("预览失败 · 点击重试") }}</span>
                  <span v-else-if="selectedPreset?.id === row.id" class="preset-card-status">{{ $t("使用中") }}</span>
                  <span v-else class="preset-card-status">{{ $t("点击预览") }}</span>
                </button>
              </div>
            </section>
            <p v-if="officialKind === 'portrait' && !imagePresets.length" class="preset-state">{{ $t("暂无可用的官方图片资源。") }}</p>
            <p v-if="officialKind === 'actor' && !videoPresets.length" class="preset-state">{{ $t("暂无可用的官方视频资源。") }}</p>
          </template>
        </template>

        <p v-else class="d-tip">{{ $t("不传任何素材，AI 按下面的描述生成一个出镜形象。") }}</p>

        <p class="d-tip">{{ $t("动作与场景描述请写在上方同一个提示词框中，解析确认后会用于画面生成。") }}</p>
      </DhSection>

      <DhSection v-model:open="sections.voice" name="voice" style="order:7" title="声音" :summary="voiceSummary"
        data-tour="voice" :aria-describedby="tourOpen && tourCurrent === 1 ? 'dh-tour-step-voice' : undefined">
        <p class="d-tip">{{ $t("选定音色将生成一段短音频供 Wan 3.0 参考，不代表最终成片逐字使用这段音频。") }}</p>
        <el-button size="small" :disabled="synthRunning" @click="voiceId = ''; audioId = 0">{{ $t("使用模型自动配音") }}</el-button>
        <p v-if="presetVoices.length" class="d-t">{{ $t("系统音色 · 直接可用") }}</p>
        <div v-if="presetVoices.length" class="voices">
          <div v-for="v in presetVoices" :key="v.voice_id" class="voice"
            :class="{ on: !audioId && voiceId === v.voice_id }"
            @click="voiceId = v.voice_id; audioId = 0">
            <div class="v-main">
              <span class="v-name">{{ v.name }}</span>
              <span v-if="v.dialect" class="badge">{{ $t(v.dialect) }}</span>
            </div>
            <span class="v-tone">{{ $t(v.tone) }}</span>
            <button class="v-play" :title="$t(previewing === v.voice_id ? '停止' : '试听')"
              @click.stop="playPreview(v)">
              <component :is="previewing === v.voice_id ? Square : Play" :size="13" />
            </button>
          </div>
        </div>

        <div class="d-sub">{{ $t("我的音色 · 复刻自己的声音") }}</div>
        <div v-if="myVoices.length" class="voices">
          <div v-for="v in myVoices" :key="v.voice_id" class="voice"
            :class="{ on: !audioId && voiceId === v.voice_id }"
            @click="voiceId = v.voice_id; audioId = 0">
            <div class="v-main"><span class="v-name">{{ v.name }}</span></div>
            <span class="v-tone">{{ $t("我复刻的音色") }}</span>
            <button v-if="v.sample_url" class="v-play" @click.stop="playPreview(v)">
              <component :is="previewing === v.voice_id ? Square : Play" :size="13" />
            </button>
          </div>
        </div>
        <p class="d-tip">{{ $t(" 想让数字人用你自己的声音？") }}<a class="link" @click="router.push({path:'/console/ai/voice-library',query:{...route.query}})">{{ $t(" 录一段去复刻 →") }}</a>{{ $t("只需做一次，之后所有成片都能用。 ") }}</p>

        <div class="d-sub">{{ $t("或者，上传 1–15 秒的 MP3/WAV 参考声音（台词仍以文案为准）") }}</div>
        <div class="tray">
          <button class="tile add" :disabled="uploading === 'audio'" @click="addAsset('audio')">
            <Plus :size="16" /><span>{{ $t(uploading === 'audio' ? '上传中…' : '传录音') }}</span>
          </button>
          <div v-for="a in assets.audio" :key="a.id" class="tile"
            :class="{ on: isPicked('audio', a.id) }" @click="pickAsset('audio', a.id)">
            <div class="tile-audio"><Mic :size="18" /></div>
            <span class="tile-n">{{ a.name }}</span>
            <CircleCheck v-if="isPicked('audio', a.id)" class="tile-ok" :size="15" />
            <button class="tile-del" @click.stop="removeAsset('audio', a)"><Trash2 :size="12" /></button>
          </div>
        </div>
      </DhSection>

      <DhSection v-model:open="sections.attach" name="attach" style="order:8" title="图片附件" :summary="attachSummary">
        <p class="d-tip">{{ $t("截图、Logo、步骤图等。在提示词里用 @图N 指定用在哪一镜；默认原样插进画面，也可改为参考图。") }}</p>
        <AttachmentTray :key="attachmentSession" ref="attachTray" v-model="attachments" :insert-enabled="insertEnabled" :disabled="synthRunning" :assert-execution="attachmentRequestGuard"
          @remap="remapScript" @mention="insertMentionAt" />
      </DhSection>

      <DhSection v-model:open="sections.output" name="output" style="order:10" title="画幅与清晰度" :summary="outputSummary"
        data-tour="ratio" :aria-describedby="tourOpen && tourCurrent === 3 ? 'dh-tour-step-ratio' : undefined">
        <el-radio-group v-model="size" :disabled="synthRunning">
          <el-radio v-for="s in GEN_VIDEO_SIZES" :key="s.value" :value="s.value" border>{{ $t(s.label) }}</el-radio>
        </el-radio-group>
        <div class="d-row">
          <label for="dh-resolution" class="d-label">{{ $t("清晰度") }}</label>
          <el-select id="dh-resolution" v-model="resolution" :disabled="synthRunning" style="max-width:120px">
            <el-option v-for="value in ['480P', '720P', '1080P']" :key="value" :label="$t(value)" :value="value" />
          </el-select>
        </div>
        <p class="d-tip">{{ $t("成片按所选画幅和清晰度生成。") }}</p>
      </DhSection>

      <template #action>
        <div class="dh-submit" data-tour="submit"
          :aria-describedby="tourOpen && tourCurrent === 4 ? 'dh-tour-step-submit' : undefined">
          <el-button type="primary" class="ws-run" size="large" :loading="synthRunning"
            :disabled="!canSynth" @click="synth">
            <UserSound :size="16" style="margin-right:6px" />
            {{ $t(synthRunning ? (synthStage || '合成中…') : '开始合成') }}
          </el-button>
          <div class="go-hint">
            <span :class="{ mute: !plan }">{{ $t(hint) }}</span>
            <a v-if="plan" class="link" @click="showSteps = !showSteps">
              {{ $t(showSteps ? '收起' : `${plan.ops.length} 步 · 明细`) }}
            </a>
          </div>
          <div v-if="plan && showSteps" class="steps">
            <div v-for="it in plan.estimate.items" :key="it.key" class="s-row">
              <span>{{ $t(it.label) }}<small v-if="it.note" class="estimate-note">{{ it.note }}</small></span><b>¥{{ $t(it.amount.toFixed(2)) }}</b>
            </div>
          </div>
          <p v-for="(w, i) in (plan ? plan.warnings : [])" :key="i" class="warn">
            <TriangleAlert :size="13" /><span>{{ $t(w) }}</span>
          </p>
        </div>
        <div class="ws-run-meta">
          <span>{{ $t("余额 ") }}<b>{{ $t(balance == null ? '—' : '¥' + balance) }}</b>{{ $t(" · 开始合成前确认报价，按实际用量结算") }}</span>
          <a @click="rechargeVisible = true">{{ $t("充值") }}</a>
        </div>
        <p v-if="hasSettledCost || billingPending" class="d-tip dh-settled" role="status">
          <template v-if="hasSettledCost">{{ $t("已确认结算 ¥") }}{{ $t(settledCost.toFixed(2)) }}</template><template v-if="billingPending">{{ $t(hasSettledCost ? '；' : '') }}{{ $t("部分费用待核实，最终以账单为准。") }}</template>
        </p>
      </template>

      <template #canvas>
        <div class="ws-canvas-in">
          <div v-if="synthRunning" class="ws-stage">
            <div class="ws-working" role="status">
              <div class="ws-breath" aria-hidden="true" />
              <b>{{ $t(synthStage || '合成中…') }}</b>
              <span>{{ $t("任务在后台处理，可以先离开本页，结果会保留在下方合成历史") }}</span>
            </div>
          </div>
          <div v-else-if="result" class="ws-stage">
            <div class="ws-result">
              <div class="res-head"><CircleCheck :size="15" /> {{ $t(billingPending ? '成片已生成，费用待核实' : '合成完成') }}</div>
              <video :src="result" controls />
              <div class="ws-result-actions">
                <el-button size="small" @click="downloadUrl(result, '数字人成片.mp4')">
                  <Download :size="14" style="margin-right:5px" />{{ $t("下载成片 ") }}</el-button>
                <el-button size="small" type="primary" plain @click="publishVisible = true">
                  <Send :size="14" style="margin-right:5px" />{{ $t("一键发布 ") }}</el-button>
                <el-button v-if="taskRecord?.raw && taskRecord.raw !== result" size="small" text
                  @click="downloadUrl(taskRecord.raw, '数字人原片.mp4')">{{ $t("下载无插图原片") }}</el-button>
              </div>
              <!-- 人物已生成、插图还没合成（中途离开过页面） -->
              <div v-if="composePending" class="dh-compose-note" role="status">
                <p>{{ $t("人物成片已生成，插图还没合成进去。") }}</p>
                <el-button size="small" type="primary" :disabled="synthRunning || synthConfirming" @click="continueIdleTask">{{ $t("继续合成插图") }}</el-button>
                <el-button size="small" :disabled="synthRunning" @click="stopIdleTask">{{ $t("不要插图了") }}</el-button>
              </div>
              <div v-else-if="taskRecord?.composeId" class="dh-compose-note" role="status">
                <p v-if="taskRecord.composeError" class="dh-compose-err">{{ $t("插图没合成进去：") }}{{ $t(taskRecord.composeError) }}{{ $t("（上面是无插图原片）") }}</p>
                <p v-if="composeBusy">{{ $t(composeStage || '插图合成中…') }}</p>
                <el-button v-if="taskRecord.composeError" size="small" type="primary" :loading="composeBusy" @click="runRecompose()">{{ $t("重试合成插图") }}</el-button>
                <el-button size="small" :disabled="composeBusy" @click="adjustOpen = !adjustOpen">{{ $t(adjustOpen ? '收起调整' : '调整插图') }}</el-button>
                <ComposeAdjust v-if="adjustOpen" :compose-id="taskRecord.composeId" :busy="composeBusy" @submit="runRecompose" />
              </div>
            </div>
          </div>
          <div v-else-if="!guided.active.value && taskPending" class="ws-stage">
            <div class="dh-pending">
              <p class="d-tip" role="status">{{ $t(" 任务状态：") }}<b>{{ $t(taskRecord.result && taskRecord.billingPending ? '结果待核实' : taskStatusLabel(taskRecord.phase)) }}</b>
              </p>
              <div class="d-tip" role="status">
                <p>{{ $t(taskRecordError || taskRecord?.error || '原任务已保留，请先核对，避免重复提交。') }}</p>
                <el-button v-if="taskRecord?.taskId" :disabled="synthRunning" @click="recoverTask">{{ $t("查询原任务") }}</el-button>
                <el-button v-if="taskRecord?.phase === 'idle'" :disabled="synthRunning || synthConfirming" @click="continueIdleTask">{{ $t("继续剩余步骤") }}</el-button>
                <el-button v-if="taskRecord?.phase === 'idle'" :disabled="synthRunning" @click="stopIdleTask">{{ $t("停止剩余步骤") }}</el-button>
                <p v-if="taskRecord?.phase === 'submitting' && !taskRecord?.taskId">{{ $t("未收到云端任务编号，请联系客服核对账单；不会自动再次生成。") }}</p>
              </div>
            </div>
          </div>
          <div v-else class="ws-stage">
            <DigitalHumanShowcase v-if="digitalHumanSamples.length" :samples="digitalHumanSamples" />
          </div>

          <section v-if="!guided.active.value && user.me?.id" class="dh-history" aria-labelledby="dh-history-title">
            <div class="history-head">
              <h3 id="dh-history-title">{{ $t("合成历史") }}</h3>
              <el-button :loading="historyLoading" @click="loadHistory()">{{ $t("刷新记录") }}</el-button>
            </div>
            <p v-if="historyError" class="history-error" role="alert">{{ $t(historyError) }}</p>
            <p v-else-if="historyLoading && !historyRows.length" class="d-tip" role="status">{{ $t("正在加载历史记录…") }}</p>
            <p v-else-if="!historyRows.length" class="d-tip">{{ $t("暂无合成记录，完成的作品会保留在这里。") }}</p>
            <article v-for="row in historyRows" :key="row.id" class="history-row">
              <div class="history-description">
                <strong>{{ row.title || $t("数字人合成") }}</strong>
                <span class="d-tip">{{ $t(row.created_at) }} · {{ $t(taskStatusLabel(row.status)) }}</span>
                <p v-if="row.error" class="d-tip">{{ $t(row.error) }}</p>
              </div>
              <div class="history-actions">
                <el-button v-if="safeDigitalHumanResultUrl(row)" @click="openHistoryResult(row)">{{ $t("打开成片") }}</el-button>
                <el-button v-if="canRecoverDigitalHumanHistory(row)" :loading="historyQuerying === row.id"
                  :disabled="synthRunning || !!historyQuerying" @click="recoverHistoryTask(row)">{{ $t("查询原任务") }}</el-button>
              </div>
            </article>
            <div v-if="historyTotal > 20" class="history-pages">
              <el-button :disabled="historyLoading || historyOffset === 0" @click="loadHistory(Math.max(0, historyOffset - 20))">{{ $t("上一页") }}</el-button>
              <el-button :disabled="historyLoading || historyOffset + 20 >= historyTotal" @click="loadHistory(historyOffset + 20)">{{ $t("下一页") }}</el-button>
            </div>
          </section>
        </div>
      </template>
    </WsLayout>

    <RechargeDialog v-model="rechargeVisible" @paid="loadBalance" />
    <PublishDialog v-model="publishVisible" :video="result || ''" />
    <DigitalHumanTour :model-value="tourOpen" :current="tourCurrent" :targets="tourTargets"
      :can-advance-parse="!!script.trim()" @update:model-value="tourOpen = $event"
      @update:current="setTourCurrent" @finish="persistTourCompletion" @skip="persistTourCompletion" />

    <el-dialog v-model="presetPreviewOpen" :title="$t(previewPreset ? `预览 · ${previewPreset.name}` : '预览官方素材')"
      class="preset-preview-dialog" width="min(92vw, 640px)" append-to-body align-center destroy-on-close
      @closed="resetPresetPreview">
      <div v-if="previewPreset" class="preset-preview">
        <div v-if="presetMediaErrors[previewPreset.id]" class="preset-preview-fallback" role="img"
          :aria-label="$t(`${previewPreset.name}预览不可用`)">
          <Image v-if="previewPreset.kind === 'portrait'" :size="36" aria-hidden="true" />
          <Film v-else :size="36" aria-hidden="true" />
        </div>
        <OssImage v-else-if="previewPreset.kind === 'portrait'"
          :key="`${previewPreset.id}-${presetRetryCounts[previewPreset.id] || 0}`"
          :src="presetPreviewUrl(previewPreset.url, presetRetryCounts[previewPreset.id])"
          :alt="$t(`${previewPreset.name}预览`)" @load="previewReady = true"
          @error="presetMediaFailed(previewPreset)" />
        <video v-else ref="presetVideoEl"
          :key="`${previewPreset.id}-${presetRetryCounts[previewPreset.id] || 0}`"
          :src="presetPreviewUrl(previewPreset.url, presetRetryCounts[previewPreset.id])"
          :poster="presetPosterUrl(previewPreset) || undefined"
          controls playsinline preload="metadata" :aria-label="$t(`${previewPreset.name}预览`)"
          @loadedmetadata="previewReady = true" @error="presetMediaFailed(previewPreset)">{{ $t(" 当前浏览器无法播放这个视频。 ") }}</video>
        <p v-if="presetMediaErrors[previewPreset.id]" class="preset-dialog-error" role="alert">{{ $t(" 素材预览失败。") }}<el-button text @click="retryPresetPreview">{{ $t("重试预览") }}</el-button>
        </p>
        <p v-else-if="!previewReady" class="preset-dialog-state" role="status">{{ $t("正在加载预览…") }}</p>
        <p class="d-tip">{{ $t(previewPreset.meta?.width) }} × {{ $t(previewPreset.meta?.height) }}
          <span v-if="previewPreset.kind === 'actor' && previewPreset.meta?.duration"> · {{ $t(Math.round(previewPreset.meta.duration)) }}{{ $t(" 秒") }}</span>
        </p>
      </div>
      <template #footer>
        <el-button @click="closePresetPreview">{{ $t("关闭") }}</el-button>
        <el-button type="primary" :disabled="synthRunning || !previewReady || !!presetMediaErrors[previewPreset?.id]"
          @click="usePreset(previewPreset)">
          {{ $t(!previewReady ? '预览加载中…' : selectedPreset?.id === previewPreset?.id ? '已选用此素材' : '使用此素材') }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.dh { height: 100%; }
.dh .dh-tip { margin: 10px 0 0; font-size: var(--font-size-meta); line-height: 1.7; color: var(--color-text-tertiary); }
.dh .tour-restart { min-height: 44px; margin: 4px 0 0; padding: 0 4px; border: 0; background: transparent;
  color: var(--color-text-brand); font-size: var(--font-size-meta); font-weight: 600; cursor: pointer; }
.dh .tour-restart:focus-visible { outline: 2px solid var(--color-text-brand); outline-offset: 3px; border-radius: 4px; }

.dh .composer :deep(.el-textarea__inner) { font-size: var(--font-size-body); line-height: 1.8; }
.dh .helpers { display: flex; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
.dh .helper { display: inline-flex; align-items: center; gap: 5px; min-height: 36px; padding: 0 12px;
  border-radius: 999px; border: 1px solid var(--dark-border); background: transparent;
  font-size: var(--font-size-meta); color: var(--color-text-secondary); cursor: pointer; }
.dh .helper:hover:not(:disabled) { border-color: rgba(199, 210, 254, .5); color: var(--color-text-brand); }
.dh .helper.on { border-color: rgba(199, 210, 254, .55); color: var(--color-text-brand); background: rgba(199, 210, 254, .08); }
.dh .helper:disabled { opacity: .5; cursor: not-allowed; }
.dh .dot { min-width: 15px; height: 15px; padding: 0 4px; border-radius: 999px; background: var(--color-text-brand);
  color: #111116; font-size: var(--font-size-meta); line-height: 15px; text-align: center; }

.dh .chips { display: flex; gap: 8px; flex-wrap: wrap; }
.dh .chip { display: inline-flex; align-items: center; gap: 6px; min-height: 40px; padding: 0 12px;
  border-radius: 999px; border: 1px solid var(--dark-border); background: var(--dark-surface);
  font-size: var(--font-size-meta); color: var(--color-text-tertiary); cursor: pointer; }
.dh .chip b { font-weight: 600; color: var(--color-text-primary); font-size: var(--font-size-meta); }
.dh .chip span { color: var(--color-text-secondary); }
.dh .chip.on { border-color: rgba(199, 210, 254, .55); }
.dh .chip.warn { border-color: #E9B44C; }
.dh .chip.warn span { color: #E9B44C; }

.dh .dh-drawer { padding-top: 12px; }
.dh .drawer { margin-top: 12px; padding-top: 12px; border-top: 1px dashed var(--dark-border); }
.dh .mention-err { margin: 8px 0 0; font-size: var(--font-size-meta); color: var(--color-error-normal); }
.dh .dh-group { margin: 4px 2px -4px; font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-tertiary); }
.dh .d-label { font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.dh .drawer p { margin: 6px 0; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.dh .drawer .d-t { color: var(--color-text-primary); }
.dh .d-t { margin: 0 0 10px; font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-primary); }
.dh .d-sub { margin: 16px 0 8px; font-size: var(--font-size-label); color: var(--color-text-secondary);
  padding-top: 12px; border-top: 1px dashed var(--dark-border); }
.dh .d-row { display: flex; align-items: center; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
.dh .d-tip { margin: 8px 0 0; font-size: var(--font-size-meta); line-height: 1.7; color: var(--color-text-tertiary); }
.dh .estimate-note { display: block; margin-top: 4px; font-size: 14px; font-weight: 400; color: var(--color-text-tertiary); }

.dh .seg { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.dh .seg :deep(.el-radio-button__inner) { display: inline-flex; align-items: center; min-height: 44px;
  border: 1px solid var(--dark-border); border-radius: 8px; }
.dh .seg :deep(.el-radio-button:first-child .el-radio-button__inner),
.dh .seg :deep(.el-radio-button:last-child .el-radio-button__inner) { border-radius: 8px; }

.dh .preset-kind-picker { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-top: 14px; }
.dh .preset-kind-button { display: flex; align-items: center; gap: 10px; min-width: 0; min-height: 56px;
  padding: 10px 14px; border: 1px solid var(--dark-border); border-radius: 10px;
  background: rgba(255, 255, 255, .03); color: var(--color-text-primary); font: inherit; font-size: var(--font-size-label);
  font-weight: 600; cursor: pointer; text-align: left; }
.dh .preset-kind-button svg { flex: none; color: var(--color-text-tertiary); }
.dh .preset-kind-button span { min-width: 0; }
.dh .preset-kind-button small { margin-left: auto; color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-weight: 400; }
.dh .preset-kind-button.active { border-color: rgba(199, 210, 254, .55); background: rgba(199, 210, 254, .08); color: var(--color-text-brand); }
.dh .preset-kind-button.active svg, .dh .preset-kind-button.active small { color: var(--color-text-brand); }
.dh .preset-kind-button:disabled { opacity: .6; cursor: not-allowed; }
@media (max-width: 520px) { .dh .preset-kind-picker { grid-template-columns: 1fr; } }
.dh .preset-state { margin: 14px 0; color: var(--color-text-secondary); font-size: var(--font-size-meta); }
.dh .preset-error { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; color: var(--color-error-normal); }
.dh .preset-retry, .dh .preset-selected button { min-height: 44px; border: 0;
  background: transparent; color: var(--color-text-brand); font: inherit; font-weight: 600; cursor: pointer; }
.dh .preset-selected { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 12px 0;
  padding: 8px 12px; border-radius: 9px; background: rgba(199, 210, 254, .08); color: var(--color-text-brand); font-size: var(--font-size-meta); }
.dh .preset-selected span { flex: 1; min-width: 160px; }
.dh .preset-selected button:disabled { opacity: .5; cursor: not-allowed; }
.dh .preset-section { margin-top: 16px; }
.dh .preset-section h3 { margin: 0 0 9px; font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-primary); }
.dh .preset-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(122px, 1fr)); gap: 10px; }
.dh .preset-card { min-width: 0; padding: 0 0 8px; border: 1px solid var(--dark-border);
  border-radius: 10px; overflow: hidden; background: rgba(255, 255, 255, .03); color: var(--color-text-primary); text-align: left;
  font: inherit; cursor: pointer; }
.dh .preset-card.active, .dh .preset-card.chosen { border-color: rgba(199, 210, 254, .55); }
.dh .preset-card:disabled { opacity: .62; cursor: not-allowed; }
.dh .preset-more { display: block; border-style: dashed; color: var(--color-text-brand); text-decoration: none; }
.dh .preset-more-thumb { background: rgba(199, 210, 254, .06); color: var(--color-text-brand); }
.dh .preset-more .preset-card-status { color: var(--color-text-brand); }
.dh .preset-thumb { display: flex; align-items: center; justify-content: center; width: 100%; aspect-ratio: 1;
  overflow: hidden; background: #17181d; color: var(--color-text-tertiary); }
.dh .preset-thumb img { display: block; width: 100%; height: 100%; object-fit: cover; }
.dh .preset-name, .dh .preset-card-status { display: block; margin: 7px 8px 0; overflow: hidden;
  white-space: nowrap; text-overflow: ellipsis; }
.dh .preset-name { font-size: var(--font-size-meta); font-weight: 600; }
.dh .preset-card-status { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.preset-preview { display: grid; justify-items: center; gap: 8px; }
.preset-preview > img, .preset-preview > video { display: block; max-width: 100%; max-height: min(60vh, 520px);
  margin: 0 auto; border-radius: 10px; object-fit: contain; background: #17181d; }
.preset-preview > video { width: 100%; background: #0E1318; }
.preset-preview-fallback { display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 8px; width: 100%; min-height: 220px; border-radius: 10px; background: #17181d; color: var(--color-text-tertiary); }
.preset-preview .d-tip { margin: 0; }
.preset-dialog-error, .preset-dialog-state { margin: 4px 0 0; font-size: var(--font-size-meta); }
.preset-dialog-error { color: var(--color-error-normal); }
.preset-dialog-error .el-button { min-height: 44px; }
.preset-dialog-state { color: var(--color-text-secondary); }
:global(.preset-preview-dialog) { display: flex; flex-direction: column; max-height: calc(100vh - 24px); margin: 12px auto !important; }
:global(.preset-preview-dialog .el-dialog__body) { min-height: 0; overflow-y: auto; }
:global(.preset-preview-dialog .el-dialog__footer) { flex: none; }
.dh .preset-kind-button:focus-visible, .dh .preset-card:focus-visible, .dh .preset-retry:focus-visible, .dh .preset-selected button:focus-visible { outline: 2px solid var(--color-text-brand); outline-offset: 2px; }
.dh .badge { margin-left: 5px; padding: 0 5px; border-radius: 4px; font-size: var(--font-size-meta);
  background: rgba(199, 210, 254, .12); color: var(--color-text-brand); }

.dh .voices { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 8px; }
.dh .voice { position: relative; padding: 10px 34px 10px 12px; border-radius: 10px; cursor: pointer;
  border: 1px solid var(--dark-border); background: rgba(255, 255, 255, .03); }
.dh .voice.on { border-color: rgba(199, 210, 254, .55); background: rgba(199, 210, 254, .07); }
.dh .v-main { display: flex; align-items: center; }
.dh .v-name { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-primary); }
.dh .v-tone { display: block; margin-top: 2px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.dh .v-play { position: absolute; top: 50%; right: 8px; transform: translateY(-50%);
  width: 24px; height: 24px; border-radius: 50%; border: 1px solid var(--dark-border);
  background: transparent; color: var(--color-text-secondary); cursor: pointer;
  display: flex; align-items: center; justify-content: center; }
.dh .v-play:hover { border-color: rgba(199, 210, 254, .5); color: var(--color-text-brand); }
.dh .link { color: var(--color-text-brand); cursor: pointer; }

.dh .tray { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 4px; }
.dh .tile { position: relative; flex: 0 0 auto; width: 76px; height: 76px; border-radius: 9px; cursor: pointer;
  border: 2px solid var(--dark-border); background: rgba(255, 255, 255, .03); overflow: hidden; }
.dh .tile.on { border-color: rgba(199, 210, 254, .6); }
.dh .tile img, .dh .tile video { width: 100%; height: 100%; object-fit: cover; display: block; }
.dh .tile-audio { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center;
  color: var(--color-text-tertiary); }
.dh .tile-n { position: absolute; left: 0; right: 0; bottom: 0; padding: 2px 4px; font-size: var(--font-size-meta); color: #fff;
  background: rgba(0, 0, 0, .5); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dh .tile-ok { position: absolute; top: 3px; left: 3px; color: #fff; filter: drop-shadow(0 1px 2px rgba(0,0,0,.5)); }
.dh .tile-del { position: absolute; top: 3px; right: 3px; width: 18px; height: 18px; border: 0; border-radius: 5px;
  background: rgba(0, 0, 0, .45); color: #fff; cursor: pointer; display: flex; align-items: center; justify-content: center; }
.dh .tile.add { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px;
  border-style: dashed; color: var(--color-text-tertiary); font-size: var(--font-size-meta); }

.dh .dh-submit { text-align: center; }
.dh .go-hint { display: flex; align-items: center; justify-content: center; gap: 10px; margin-top: 10px;
  font-size: var(--font-size-meta); color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.dh .go-hint .mute { color: var(--color-text-tertiary); }
.dh .steps { margin-top: 10px; padding-top: 10px; border-top: 1px dashed var(--dark-border); text-align: left; }
.dh .s-row { display: flex; justify-content: space-between; font-size: var(--font-size-meta); padding: 3px 0;
  color: var(--color-text-secondary); font-variant-numeric: tabular-nums; }
.dh .warn { display: flex; gap: 6px; align-items: flex-start; margin: 10px 0 0; font-size: var(--font-size-meta);
  color: #E9B44C; text-align: left; }
.dh .dh-settled { text-align: left; }
.dh .dh-compose-note { margin-top: 10px; padding: 10px 12px; border-radius: 8px; border: 1px dashed var(--dark-border); text-align: left; }
.dh .dh-compose-note p { margin: 0 0 8px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.dh .dh-compose-note .dh-compose-err { color: var(--color-warning-normal); }

.dh .res-head { display: flex; align-items: center; gap: 6px; font-size: var(--font-size-meta); font-weight: 600;
  color: #4ADE80; margin-bottom: 12px; }
.dh .dh-pending { width: 100%; max-width: 560px; padding: 20px; border-radius: var(--radius-lg);
  border: 1px solid var(--dark-border); background: rgba(255, 255, 255, .04); }
.dh .dh-pending .d-tip b { color: var(--color-text-primary); }
.dh .dh-pending .el-button { margin-top: 8px; }

.dh .dh-history { flex: none; padding: 16px 24px 20px; border-top: 1px solid var(--dark-border); }
.dh .history-head, .dh .history-row { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
.dh .history-head h3 { margin: 0; font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-primary); }
.dh .history-row { padding: 14px 0; border-bottom: 1px solid var(--dark-border); }
.dh .history-row:last-of-type { border-bottom: 0; }
.dh .history-description { display: grid; gap: 4px; min-width: 0; flex: 1 1 240px; overflow-wrap: anywhere; }
.dh .history-description strong { font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-primary); }
.dh .history-description .d-tip { margin: 0; }
.dh .history-actions, .dh .history-pages { display: flex; gap: 8px; flex-wrap: wrap; }
.dh .history-pages { justify-content: flex-end; margin-top: 12px; }
.dh .dh-history :deep(.el-button) { min-height: 44px; }
.dh .history-error { color: var(--color-error-normal); font-size: var(--font-size-label); }
</style>
