<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("产品图处理") }}</h2>
        <p class="subtitle">{{ $t("上传产品图，10 种处理方式一键优化（换背景 / 去水印 / 扩图 / 超分 / 风格化…），另可让 AI 看图写产品描述与卖点。官方Key代理按次扣余额（金额见上方提示条），或用自己的 Key 直连（费用自付）。") }}</p>
      </div>
    </header>

    <KeyModeBar ref="modeBar" kind="imgproc" :model="IMAGE_PROCESS_MODEL" />

    <!-- CYOK 模式：把「要开通什么」写清楚，否则用户填了 Key 也会被云侧拒绝，还以为是软件坏了 -->
    <el-alert v-if="isCyok" type="info" :closable="false" show-icon class="cyok-tip">
      <template #title>{{ $t("你正在用自己的 Key（CYOK）——请先确认这两项已开通") }}</template>
      <template #default>
        <ol class="cyok-list">
          <li><b>{{ $t("开通阿里云百炼") }}</b>{{ $t("：到") }} <a href="#" @click.prevent="openUrl('https://bailian.console.aliyun.com/')">{{ $t("百炼控制台") }}</a> {{ $t("开通服务，并在「API-KEY」页创建一个 Key，填到「设置 · 模型设置」。") }}</li>
          <li><b>{{ $t("开通万相图像编辑模型") }}</b>{{ $t("：百炼控制台「模型广场」搜索") }} <code>wanx2.1-imageedit</code> {{ $t("并开通；未开通会报「Model not exist / 无权限」。计费走你自己的阿里云账户。") }}</li>
        </ol>
        <p class="cyok-note">
          <b>{{ $t("不需要你自建 OSS。") }}</b>{{ $t("图片仍上传到平台提供的临时存储换取公网直链（24 小时自动清理），\r\n          再由你本机用自己的 Key 直连百炼——这样 CYOK 也不用你去配存储桶。\r\n          「AI 产品文案」同理，用同一把百炼 Key 调 qwen-vl。") }}
        </p>
      </template>
    </el-alert>

    <el-card class="form-card" shadow="never">
      <div class="picker" :class="{ ready: !!previewUrl }" @click="pick('base')">
        <template v-if="!previewUrl">
          <div class="pk-icon"><ImagePlus :size="24" /></div>
          <div class="pk-title">{{ $t("点击选择产品图") }}</div>
          <div class="pk-desc">{{ $t("JPG / PNG / WEBP，边长 512–4096 像素，不超过 10MB") }}</div>
        </template>
        <template v-else>
          <img :src="previewUrl" class="preview" />
          <div class="pk-name">{{ srcName }}{{ $t("（点击可重选）") }}</div>
        </template>
      </div>

      <div class="lbl mt"><Wand2 :size="20" /><span>{{ $t("处理方式") }}</span></div>
      <el-select v-model="func" class="wide" @change="onFuncChange">
        <el-option v-for="f in IMAGE_PROCESS_FUNCS" :key="f.value" :label="$t(f.label)" :value="f.value" />
      </el-select>
      <div class="func-hint">{{ $t(activeFunc.hint) }}</div>

      <!-- 蒙版（仅局部重绘） -->
      <template v-if="activeFunc.needMask">
        <div class="lbl mt"><Layers :size="20" /><span>{{ $t("蒙版图（白=要改的区域，黑=保持不动）") }}</span></div>
        <div class="picker sm" :class="{ ready: !!maskPreviewUrl }" @click="pick('mask')">
          <template v-if="!maskPreviewUrl">
            <div class="pk-title">{{ $t("点击选择蒙版图") }}</div>
            <div class="pk-desc">{{ $t("尺寸必须与产品图完全一致") }}</div>
          </template>
          <template v-else>
            <img :src="maskPreviewUrl" class="preview" />
            <div class="pk-name">{{ maskName }}{{ $t("（点击可重选）") }}</div>
          </template>
        </div>
      </template>

      <!-- 产品优化预设 -->
      <template v-if="activeFunc.presets.length">
        <div class="lbl mt"><Sparkles :size="20" /><span>{{ $t("产品优化预设") }}</span></div>
        <div class="presets">
          <el-tag v-for="p in activeFunc.presets" :key="p.label" class="preset" effect="plain"
            @click="prompt = $t(p.prompt)">{{ $t(p.label) }}</el-tag>
        </div>
      </template>

      <div class="lbl mt"><PencilLine :size="20" /><span>{{ activeFunc.needPrompt ? $t("处理指令") : $t("处理指令（可选）") }}</span></div>
      <el-input v-model="prompt" type="textarea" :rows="2" resize="none" class="selectable" maxlength="800"
        :placeholder="activeFunc.needPrompt ? $t(&quot;一句话说明想怎么改，例：把背景换成纯白电商主图底&quot;) : $t(&quot;留空即用默认处理，也可写一句补充要求&quot;)" />

      <!-- 该功能生效的参数 -->
      <template v-for="p in activeParams" :key="p.key">
        <div class="lbl mt"><Sliders :size="20" /><span>{{ $t(p.label) }}</span></div>
        <el-slider v-if="p.type === 'slider'" v-model="params[p.key]"
          :min="p.min" :max="p.max" :step="p.step" show-input :show-input-controls="false" />
        <el-select v-else-if="p.type === 'select'" v-model="params[p.key]" class="wide">
          <el-option v-for="o in p.options" :key="o.value" :label="$t(o.label)" :value="o.value" />
        </el-select>
        <el-switch v-else-if="p.type === 'switch'" v-model="params[p.key]" />
        <div v-if="p.hint" class="func-hint">{{ $t(p.hint) }}</div>
      </template>

      <div class="actions">
        <el-button type="primary" size="large" :loading="busy" :disabled="!srcPath" @click="run">
          <template #icon><Sparkles :size="20" /></template>
          {{ busy ? ($t(progress) || $t("处理中…")) : $t("开始处理") }}
        </el-button>
      </div>
      <div v-if="!keyReady" class="warn">
        <AlertCircle :size="20" /> {{ $t("尚未配置阿里百炼 Key，") }}<a @click="openModelSettings">{{ $t("去「设置 · 模型设置」填写") }}</a>
        {{ $t("（或切换为「官方Key · 代理模式」，实时从余额扣费）") }}
      </div>
    </el-card>

    <el-card v-if="busy || images.length || error" class="result-card" shadow="never">
      <div v-if="busy" class="doing">
        <Loader :size="20" class="spin" /><span>{{ $t(progress) || $t("云端处理中…") }}</span>
      </div>
      <template v-else-if="images.length">
        <div class="grid">
          <div v-for="(u, i) in images" :key="i" class="cell">
            <OssImage :src="u" class="img" loading="lazy" />
            <el-button class="save-btn" size="small" type="primary" @click="save(u, i)">
              <template #icon><Download :size="20" /></template>{{ $t("保存") }}
            </el-button>
          </div>
        </div>
        <div class="result-actions">
          <span class="result-meta">{{ $t("图片直链有时效，请及时保存") }}</span>
        </div>
      </template>
      <el-alert v-else-if="error" type="error" :closable="false" show-icon :title="$t(error)" />
    </el-card>

    <!-- AI 产品文案（看图写） -->
    <el-card class="form-card" shadow="never">
      <div class="lbl"><PenLine :size="20" /><span>{{ $t("AI 产品文案") }}</span></div>
      <div class="copy-form">
        <el-select v-model="copyStyle" class="copy-sel">
          <el-option v-for="s in PRODUCT_COPY_STYLES" :key="s.value" :label="$t(s.label)" :value="s.value" />
        </el-select>
        <el-select v-model="copyModel" class="copy-sel">
          <el-option v-for="m in PRODUCT_COPY_MODELS" :key="m.id" :label="$t(m.label)" :value="m.id" />
        </el-select>
        <el-button :loading="copyBusy" :disabled="!srcPath" @click="writeCopy">
          {{ copyBusy ? $t("生成中…") : $t("看图写文案") }}
        </el-button>
      </div>
      <div class="func-hint">{{ $t("读取上方已选的产品图（会先上传取直链）。代理模式按实际用量结算、多退少补。") }}</div>
      <template v-if="copyText">
        <div class="copy-out selectable">{{ copyText }}</div>
        <div class="copy-actions">
          <el-button size="small" @click="copyToClipboard">
            <template #icon><Copy :size="20" /></template>{{ $t("复制") }}
          </el-button>
          <el-button v-for="(t, i) in suggestedPrompts" :key="i" size="small" plain @click="applySuggestion(t)">
            <template #icon><CornerDownLeft :size="20" /></template>{{ $t("用第") }} {{ i + 1 }} {{ $t("条改图") }}
          </el-button>
        </div>
      </template>
      <el-alert v-if="copyErr" type="error" :closable="false" show-icon :title="$t(copyErr)" style="margin-top:12px" />
    </el-card>

    <GenHistory ref="historyEl" :page="PAGE" @reuse="onReuse" />
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

// 产品图处理（kind=imgproc）：万相「通用图像编辑」10 种 function 全支持，面向电商/产品图优化。
// 与「AI 图片编辑」页的区别：功能目录全开 + 按 function 下发生效参数 + 计费按次（代理 0.20 元/次，
// 固定出 1 张）。Key 模式、扣费确认、任务留痕续轮询、历史记录全部沿用现有地基（cloudGen 门面）。
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { open } from '@tauri-apps/plugin-dialog'
import { ElMessage } from '../i18n/messages.js'
import { convertFileSrc } from '@tauri-apps/api/core'
import {
  Wand2, PencilLine, Sparkles, ImagePlus, Download, Loader, AlertCircle,
  Layers, Sliders, PenLine, Copy, CornerDownLeft,
} from '../icons/index.js'
import {
  IMAGE_PROCESS_MODEL, IMAGE_PROCESS_FUNCS, IMAGE_PROCESS_PARAMS, imageProcessFunc,
  buildImageProcessParams, PRODUCT_COPY_MODELS, PRODUCT_COPY_STYLES,
} from '../modelCatalog'
import {
  genImageProcess, genProductCopy, genReady, confirmGenCost,
  saveGenTask, clearGenTask, loadGenTask, resumeGenTask,
} from '../cloudGen'
import { onKeyModeChanged, getKeyMode } from '../keyMode'
import { addHistory } from '../genHistory'
import { uploadLocalFile, downloadAbsoluteToFile, pickerDir, openExternal } from '../api'
import { openModelSettings, onKeysSaved } from '../uiBus'
import GenHistory from '../components/GenHistory.vue'
import KeyModeBar from '../components/KeyModeBar.vue'
import OssImage from '../../../shared/media/OssImage.vue'

const IMG_EXT = ['jpg', 'jpeg', 'png', 'webp', 'bmp', 'tiff']
const PAGE = 'product-image'   // 进行中任务留痕键（重进可续轮询）

const keyReady = ref(false)
const isCyok = ref(getKeyMode() !== 'official')   // CYOK 时才显示权限开通说明
function openUrl(u) { openExternal(u) }
const modeBar = ref(null)
const srcPath = ref('')
const srcName = ref('')
const previewUrl = ref('')
const maskPath = ref('')
const maskName = ref('')
const maskPreviewUrl = ref('')
// 该功能生效参数的默认值（首屏就得有值，否则 slider/select 先渲染成空再被 onMounted 补上）
function defaultParams(value) {
  const f = imageProcessFunc(value)
  const out = {}
  for (const k of f.params) out[k] = IMAGE_PROCESS_PARAMS[k] && IMAGE_PROCESS_PARAMS[k].default
  return out
}

const func = ref(IMAGE_PROCESS_FUNCS[0].value)
const prompt = ref('')
const params = ref(defaultParams(IMAGE_PROCESS_FUNCS[0].value))
const busy = ref(false)
const progress = ref('')
const images = ref([])
const error = ref('')
const historyEl = ref(null)

// 已上传过的直链缓存：改图与写文案共用同一张图，别传两遍
const uploadedUrl = ref('')
const uploadedFor = ref('')

const activeFunc = computed(() => imageProcessFunc(func.value))
const activeParams = computed(() =>
  activeFunc.value.params.map((k) => ({ key: k, ...IMAGE_PROCESS_PARAMS[k] })).filter((p) => p.type))

function onFuncChange() {
  params.value = defaultParams(func.value)
  if (!activeFunc.value.needMask) { maskPath.value = ''; maskName.value = ''; maskPreviewUrl.value = '' }
  images.value = []
  error.value = ''
}

function loadKey() { keyReady.value = genReady(); isCyok.value = getKeyMode() !== 'official' }

function recordHistory(urls) {
  addHistory({ page: PAGE, kind: 'images',
    summary: ((activeFunc.value.label || translate("产品图处理")) + (prompt.value.trim() ? ' · ' + prompt.value.trim() : '')).slice(0, 60),
    urls, params: { func: func.value, prompt: prompt.value, params: params.value } })
  historyEl.value?.refresh()
}

function onReuse(r) {
  const p = r.params || {}
  if (p.func) { func.value = p.func; onFuncChange() }
  if (p.params) params.value = { ...params.value, ...p.params }
  if (p.prompt != null) prompt.value = p.prompt
  ElMessage.success(translate("已回填该次参数；图片请重新选择"))
}

async function pick(which) {
  if (busy.value) return
  let picked
  try {
    picked = await open({ multiple: false, filters: [{ name: translate("图片"), extensions: IMG_EXT }],
      defaultPath: await pickerDir('image') })
  } catch (_) { return }
  if (!picked) return
  const name = picked.split(/[\\/]/).pop() || 'image.png'
  let preview = ''
  try { preview = convertFileSrc(picked) } catch (_) { preview = '' }
  if (which === 'mask') {
    maskPath.value = picked; maskName.value = name; maskPreviewUrl.value = preview
    return
  }
  srcPath.value = picked; srcName.value = name; previewUrl.value = preview
  uploadedUrl.value = ''; uploadedFor.value = ''   // 换图了，直链缓存作废
  images.value = []
  error.value = ''
}

// 产品图上传取公网直链（同一张图只传一次，改图/写文案共用）。
async function ensureUploaded() {
  if (uploadedUrl.value && uploadedFor.value === srcPath.value) return uploadedUrl.value
  const up = await uploadLocalFile('/api/video-rewrite/ephemeral-upload', srcPath.value)
  if (!up || !up.url) throw new Error(translate("图片上传失败"))
  uploadedUrl.value = up.url
  uploadedFor.value = srcPath.value
  return up.url
}

async function run() {
  if (busy.value) return
  if (!srcPath.value) { ElMessage.warning(translate("请先选择产品图")); return }
  if (activeFunc.value.needMask && !maskPath.value) { ElMessage.warning(translate("该功能需要上传蒙版图")); return }
  if (activeFunc.value.needPrompt && !prompt.value.trim()) { ElMessage.warning(translate("请填写处理指令")); return }
  if (!genReady()) { ElMessage.warning(translate("请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为官方Key代理模式")); openModelSettings(); return }
  // 官方代理模式：扣费前弹确认框明示金额（CYOK 直接放行）
  const c = await confirmGenCost({ kind: 'imgproc', model: IMAGE_PROCESS_MODEL })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  busy.value = true
  error.value = ''
  images.value = []
  try {
    progress.value = translate("上传图片…")
    const baseUrl = await ensureUploaded()
    let maskUrl = ''
    if (activeFunc.value.needMask) {
      progress.value = translate("上传蒙版…")
      const um = await uploadLocalFile('/api/video-rewrite/ephemeral-upload', maskPath.value)
      if (!um || !um.url) throw new Error(translate("蒙版上传失败"))
      maskUrl = um.url
    }
    images.value = await genImageProcess({
      func: func.value, baseImageUrl: baseUrl, maskImageUrl: maskUrl,
      prompt: prompt.value, params: buildImageProcessParams(func.value, params.value),
      onProgress: (t) => { progress.value = t },
      onTask: (id) => saveGenTask(PAGE, id, 'images'),
    })
    recordHistory(images.value)
    ElMessage.success(translate("处理完成！"))
  } catch (e) {
    error.value = e.message || translate("处理失败")
  } finally {
    clearGenTask(PAGE)
    busy.value = false
    progress.value = ''
    modeBar.value?.refresh()   // 代理模式下扣费后刷新提示条余额
  }
}

// 上次处理中途关了页面 → 续轮询取回（云端已计费）
async function tryResume() {
  const t = loadGenTask(PAGE)
  if (!t) return
  busy.value = true
  progress.value = translate("发现上次未完成的处理任务，正在取回…")
  try {
    images.value = await resumeGenTask({ taskId: t.taskId, kind: 'images', mode: t.mode,
      onProgress: (s) => { progress.value = s } })
    recordHistory(images.value)
    ElMessage.success(translate("已取回上次处理的图片！"))
  } catch (e) {
    error.value = translate("上次任务：") + (e.message || translate("未能取回"))
  } finally {
    clearGenTask(PAGE)
    busy.value = false
    progress.value = ''
  }
}

async function save(url, i) {
  const base = (srcName.value.replace(/\.[^.]+$/, '') || 'product').slice(0, 12).replace(/[\\/:*?"<>|\s]+/g, '-')
  try {
    const dest = await downloadAbsoluteToFile(url, `${base}-处理-${Date.now()}-${i + 1}.png`, 'output')
    if (dest) ElMessage.success(translate("已保存到：") + dest)
  } catch (e) {
    ElMessage.error(translate("保存失败：") + (e.message || translate("图片链接可能已过期，请重试")))
  }
}

// ---- AI 产品文案 ----
const copyModel = ref(PRODUCT_COPY_MODELS[0].id)
const copyStyle = ref(PRODUCT_COPY_STYLES[0].value)
const copyBusy = ref(false)
const copyText = ref('')
const copyErr = ref('')

async function writeCopy() {
  if (copyBusy.value) return
  if (!srcPath.value) { ElMessage.warning(translate("请先选择产品图")); return }
  if (!genReady()) { ElMessage.warning(translate("请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为官方Key代理模式")); openModelSettings(); return }
  const c = await confirmGenCost({ kind: 'vl-image', model: copyModel.value })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  copyBusy.value = true
  copyErr.value = ''
  copyText.value = ''
  try {
    const url = await ensureUploaded()
    copyText.value = await genProductCopy({ imageUrl: url, model: copyModel.value, style: copyStyle.value })
    ElMessage.success(translate("文案已生成"))
  } catch (e) {
    copyErr.value = e.message || translate("生成失败")
  } finally {
    copyBusy.value = false
    modeBar.value?.refresh()
  }
}

async function copyToClipboard() {
  try {
    await navigator.clipboard.writeText(copyText.value)
    ElMessage.success(translate("已复制"))
  } catch (_) { ElMessage.error(translate("复制失败，请手动选中复制")) }
}

// 「改图指令建议」里以「指令：」开头的行 → 一键填进上方指令框
const suggestedPrompts = computed(() => (copyText.value || '')
  .split('\n').map((l) => l.trim())
  .filter((l) => /^(?:指令|Instruction)[：:]/i.test(l))
  .map((l) => l.replace(/^(?:指令|Instruction)[：:]\s*/i, ''))
  .filter(Boolean))

function applySuggestion(text) {
  func.value = 'description_edit'   // 改图指令只对「指令编辑」有意义，顺手切过去
  onFuncChange()
  prompt.value = text
  ElMessage.success(translate("已填入「指令编辑」的指令框"))
}

let offKeysSaved = null
let offKeyMode = null
onMounted(() => {
  loadKey(); tryResume()
  offKeysSaved = onKeysSaved(loadKey)
  offKeyMode = onKeyModeChanged(loadKey)
})
onBeforeUnmount(() => { offKeysSaved?.(); offKeyMode?.() })
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 920px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 640px; line-height: 1.6; }

.form-card { margin-bottom: var(--space-lg); }
.picker {
  border: 1px dashed var(--color-border-primary); border-radius: var(--radius-lg);
  padding: var(--space-xl); text-align: center; cursor: pointer; transition: border-color .15s ease, background .15s ease;
  display: flex; flex-direction: column; align-items: center; gap: 6px;
}
.picker:hover { border-color: var(--color-text-brand); background: var(--color-fill-primary); }
.picker.ready { border-style: solid; padding: var(--space-md); }
.picker.sm { padding: var(--space-md); }
.pk-icon {
  width: 52px; height: 52px; border-radius: var(--radius-lg); display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #34d399, #059669); color: #fff; box-shadow: var(--grad-shadow); margin-bottom: 2px;
}
.pk-title { font-size: var(--font-body); font-weight: 600; color: var(--color-text-primary); }
.pk-desc { font-size: var(--font-body); color: var(--color-text-tertiary);  font-weight: 400;}
.preview { max-width: 100%; max-height: 240px; border-radius: var(--radius-m); }
.pk-name { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 6px; word-break: break-all; }

.lbl { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-meta); color: var(--color-text-primary); margin-bottom: 10px; }
.lbl.mt { margin-top: var(--space-lg); }
.lbl :deep(svg) { color: var(--color-text-secondary); }
.wide { width: 100%; }
.func-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 8px; line-height: 1.6; }
.presets { display: flex; flex-wrap: wrap; gap: 8px; }
.preset { cursor: pointer; }
.preset:hover { color: var(--color-text-brand); border-color: var(--color-text-brand); }

.actions { display: flex; justify-content: flex-end; margin-top: var(--space-xl); }
.warn { font-size: var(--font-meta); color: var(--color-warning-normal); display: flex; align-items: center; gap: 4px; margin-top: 10px; }
.warn a { color: var(--color-text-brand); cursor: pointer; font-weight: 600; }

.result-card { margin-bottom: var(--space-lg); }
.doing { display: flex; align-items: center; gap: 8px; font-size: var(--font-meta); color: var(--color-text-secondary); padding: var(--space-md); }
.doing :deep(svg) { color: var(--color-text-brand); }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: var(--space-md); margin-bottom: var(--space-md); }
.cell { position: relative; border-radius: var(--radius-m); overflow: hidden; background: var(--color-fill-primary); }
.img { width: 100%; display: block; }
.save-btn { position: absolute; right: 8px; bottom: 8px; }
.result-actions { display: flex; align-items: center; gap: var(--space-md); }
.result-meta { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.spin { animation: pi-spin .9s linear infinite; }
@keyframes pi-spin { to { transform: rotate(360deg); } }

.copy-form { display: flex; flex-wrap: wrap; gap: 8px; }
.copy-sel { flex: 1 1 180px; min-width: 160px; }
.copy-out { margin-top: 12px; padding: 12px; border-radius: var(--radius-m); background: var(--color-fill-primary);
  font-size: var(--font-label); line-height: 1.8; white-space: pre-wrap; max-height: 360px; overflow: auto; }
.copy-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.cyok-tip { margin-bottom: var(--space-lg); }
.cyok-list { margin: 6px 0 8px; padding-left: 18px; font-size: var(--font-meta); line-height: 1.9; }
.cyok-list code { background: rgba(0,0,0,.06); padding: 1px 5px; border-radius: 4px; }
.cyok-note { margin: 0; font-size: var(--font-meta); line-height: 1.8; color: var(--color-text-secondary); }
.selectable { user-select: text; }
</style>
