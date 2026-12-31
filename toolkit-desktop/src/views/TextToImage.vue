<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("AI 图像生成") }}</h2>
        <p class="subtitle">{{ $t("输入描述，AI 生成配图 / 封面 / 海报。支持官方Key代理（实时扣余额）或自己的 Key 直连（费用自付）。") }}</p>
      </div>
    </header>

    <KeyModeBar ref="modeBar" kind="t2i" :model="resolvedModel()" :params="{ n }" />

    <el-card class="form-card" shadow="never">
      <div class="lbl">
        <Wand2 :size="20" /><span>{{ $t("画面提示词") }}</span>
        <el-checkbox v-model="batchMode" class="lbl-batch" :disabled="busy">{{ $t("批量（每行一条，最多") }} {{ BATCH_MAX }} {{ $t("条）") }}</el-checkbox>
      </div>
      <el-input v-model="prompt" type="textarea" :rows="batchMode ? 6 : 3" resize="none" class="selectable"
        :placeholder="batchMode ? $t(&quot;每行一条提示词，将按顺序逐条生成（费用逐条计入你的阿里云账户）&quot;)
          : $t(&quot;例：极简风格美食海报，一杯冒热气的手冲咖啡，暖色调，柔和光影，居中构图&quot;)"
        :maxlength="batchMode ? 4000 : 800" show-word-limit />

      <div class="lbl mt"><Ban :size="20" /><span>{{ $t("不希望出现的内容（可选）") }}</span></div>
      <el-input v-model="negativePrompt" type="textarea" :rows="2" resize="none" class="selectable"
        :placeholder="$t(&quot;例：低画质、模糊、多余文字、扭曲&quot;)" maxlength="400" />

      <div class="opts">
        <div class="opt">
          <span class="opt-lbl">{{ $t("模型档位") }}</span>
          <el-select v-model="model" class="opt-ctrl">
            <el-option v-for="m in T2I_MODELS" :key="m.id" :label="genModelLabel(m)" :value="m.id" />
            <el-option :label="$t(&quot;自定义…（手填 model id）&quot;)" :value="CUSTOM" />
          </el-select>
        </div>
        <div class="opt" v-if="model === CUSTOM">
          <span class="opt-lbl">{{ $t("自定义 model") }}</span>
          <el-input v-model="customModel" class="opt-ctrl selectable" :placeholder="$t(&quot;如 wanx2.1-t2i-turbo&quot;)" />
        </div>
        <div class="opt">
          <span class="opt-lbl">{{ $t("画面比例") }}</span>
          <el-select v-model="size" class="opt-ctrl">
            <el-option v-for="s in GEN_IMAGE_SIZES" :key="s.value" :label="$t(s.label)" :value="s.value" />
          </el-select>
        </div>
        <div class="opt">
          <span class="opt-lbl">{{ $t("生成张数") }}</span>
          <el-select v-model="n" class="opt-ctrl">
            <el-option v-for="k in [1, 2, 3, 4]" :key="k" :label="$t(&quot;{p0} 张&quot;, { p0: k })" :value="k" />
          </el-select>
        </div>
      </div>

      <div class="actions">
        <el-button type="primary" size="large" :loading="busy" :disabled="!prompt.trim()" @click="run">
          <template #icon><Sparkles :size="20" /></template>
          {{ busy ? ($t(progress) || $t("生成中…")) : $t("生成图片") }}
        </el-button>
      </div>
      <div v-if="!keyReady" class="warn">
        <AlertCircle :size="20" /> {{ $t("尚未配置阿里百炼 Key，") }}<a @click="openModelSettings">{{ $t("去「设置 · 模型设置」填写") }}</a>
        {{ $t("（或切换为「官方Key · 代理模式」，实时从余额扣费）") }}
      </div>
    </el-card>

    <el-card v-if="busy || images.length || error" class="result-card" shadow="never">
      <div v-if="busy" class="doing">
        <Loader :size="20" class="spin" /><span>{{ $t(progress) || $t("云端生成中…") }}</span>
        <el-button v-if="batchRunning" size="small" plain class="doing-stop" @click="batchStop = true">
          {{ batchStop ? $t("本条完成后停止…") : $t("停止队列") }}
        </el-button>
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
          <el-button plain @click="run"><template #icon><RefreshCw :size="20" /></template>{{ $t("再生成") }}</el-button>
          <span class="result-meta">{{ $t("图片直链有时效，请及时保存") }}</span>
        </div>
      </template>
      <el-alert v-else-if="error" type="error" :closable="false" show-icon :title="$t(error)" />
    </el-card>

    <GenHistory ref="historyEl" :page="PAGE" @reuse="onReuse" />
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

import { ref, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { Wand2, Ban, Sparkles, Download, RefreshCw, Loader, AlertCircle } from '../icons/index.js'
import { T2I_MODELS, GEN_IMAGE_SIZES, VIDEO_MODEL_CUSTOM, genModelLabel } from '../modelCatalog'
import { genTextToImage, genReady, confirmGenCost, saveGenTask, clearGenTask, loadGenTask, resumeGenTask } from '../cloudGen'
import { onKeyModeChanged } from '../keyMode'
import { addHistory } from '../genHistory'
import { downloadAbsoluteToFile } from '../api'
import { openModelSettings, onKeysSaved } from '../uiBus'
import GenHistory from '../components/GenHistory.vue'
import KeyModeBar from '../components/KeyModeBar.vue'
import OssImage from '../../../shared/media/OssImage.vue'

const CUSTOM = VIDEO_MODEL_CUSTOM
const PAGE = 'text-to-image'   // 进行中任务留痕键（重进可续轮询）

const keyReady = ref(false)
const modeBar = ref(null)
const prompt = ref('')
const negativePrompt = ref('')
const model = ref(T2I_MODELS[0]?.id || '')
const customModel = ref('')
const size = ref(GEN_IMAGE_SIZES[0].value)
const n = ref(1)
const busy = ref(false)
const progress = ref('')
const images = ref([])
const error = ref('')
const historyEl = ref(null)
// 批量模式：每行一条提示词、串行逐条生成（并发易触发百炼限流，且费用不可控）
const BATCH_MAX = 20
const batchMode = ref(false)
const batchRunning = ref(false)
const batchStop = ref(false)

function loadKey() { keyReady.value = genReady() }

function recordHistory(urls, p = prompt.value) {
  addHistory({ page: PAGE, kind: 'images', summary: (p || '').trim().slice(0, 60), urls,
    params: { prompt: p, negativePrompt: negativePrompt.value,
      model: model.value, customModel: customModel.value, size: size.value, n: n.value } })
  historyEl.value?.refresh()
}

function onReuse(r) {
  const p = r.params || {}
  if (p.prompt != null) prompt.value = p.prompt
  if (p.negativePrompt != null) negativePrompt.value = p.negativePrompt
  if (p.model) model.value = p.model
  if (p.customModel != null) customModel.value = p.customModel
  if (p.size) size.value = p.size
  if (p.n) n.value = p.n
  ElMessage.success(translate("已回填该次参数，点「生成图片」即可再来一组"))
}
function resolvedModel() { return model.value === CUSTOM ? (customModel.value || '').trim() : model.value }

async function run() {
  if (busy.value) return
  if (!prompt.value.trim()) { ElMessage.warning(translate("请先填写画面提示词")); return }
  const m = resolvedModel()
  if (!m) { ElMessage.warning(translate("请选择或填写图像模型")); return }
  if (!genReady()) { ElMessage.warning(translate("请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为官方Key代理模式")); openModelSettings(); return }
  if (batchMode.value) return runBatch(m)
  // 官方代理模式：扣费前弹确认框明示金额（CYOK 直接放行）
  const c = await confirmGenCost({ kind: 't2i', model: m, parameters: { n: n.value } })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  busy.value = true
  error.value = ''
  images.value = []
  progress.value = translate("提交生成任务…")
  try {
    images.value = await genTextToImage({
      model: m, prompt: prompt.value, negativePrompt: negativePrompt.value,
      size: size.value, n: n.value, onProgress: (t) => { progress.value = t },
      onTask: (id) => saveGenTask(PAGE, id, 'images'),
    })
    recordHistory(images.value)
    ElMessage.success(translate("生成完成，共 {p0} 张", { p0: images.value.length }))
  } catch (e) {
    error.value = e.message || translate("生成失败")
  } finally {
    clearGenTask(PAGE)
    busy.value = false
    progress.value = ''
    modeBar.value?.refresh()   // 代理模式下扣费后刷新提示条余额
  }
}

// 批量队列：每行一条提示词，串行逐条生成；每条成功即入「最近生成」，失败不阻断后续。
async function runBatch(m) {
  const lines = prompt.value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean).slice(0, BATCH_MAX)
  if (!lines.length) { ElMessage.warning(translate("请每行填写一条提示词")); return }
  // 批量扣费确认：一次性明示「条数 × 单价 = 合计」，确认后才开队列
  const c = await confirmGenCost({ kind: 't2i', model: m, parameters: { n: n.value }, count: lines.length })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  busy.value = true
  batchRunning.value = true
  batchStop.value = false
  error.value = ''
  images.value = []
  let ok = 0
  const fails = []
  for (let i = 0; i < lines.length; i++) {
    if (batchStop.value) break
    const p = lines[i]
    const tag = translate("批量 {p0}/{p1}", { p0: i + 1, p1: lines.length })
    progress.value = translate("{p0} · 提交生成任务…", { p0: tag })
    try {
      const urls = await genTextToImage({
        model: m, prompt: p, negativePrompt: negativePrompt.value,
        size: size.value, n: n.value,
        onProgress: (t) => { progress.value = `${tag} · ${t}` },
        onTask: (id) => saveGenTask(PAGE, id, 'images'),
      })
      images.value = urls   // 展示最新一组；全部产出都在下方「最近生成」
      recordHistory(urls, p)
      ok++
    } catch (e) {
      fails.push(translate("第 {p0} 条：{p1}", { p0: i + 1, p1: e.message || translate("生成失败") }))
      if (e && e.status === 402) { batchStop.value = true }   // 余额不足：立刻停队列
    } finally {
      clearGenTask(PAGE)
    }
  }
  modeBar.value?.refresh()
  busy.value = false
  batchRunning.value = false
  progress.value = ''
  const stopped = batchStop.value
  batchStop.value = false
  if (fails.length) error.value = fails.join('；')
  const doneMsg = translate("批量{p0}：成功 {p1} 条{p2}", { p0: stopped ? translate("已停止") : translate("完成"), p1: ok, p2: fails.length ? translate("，失败 {p0} 条", { p0: fails.length }) : '' })
  if (ok) ElMessage.success(doneMsg + translate("，产出见下方「最近生成」，请及时保存"))
  else ElMessage.error(doneMsg)
}

// 上次生成中途关了页面 → 续轮询取回（云端已计费）
async function tryResume() {
  const t = loadGenTask(PAGE)
  if (!t) return
  busy.value = true
  progress.value = translate("发现上次未完成的生成任务，正在取回…")
  try {
    images.value = await resumeGenTask({ taskId: t.taskId, kind: 'images', mode: t.mode,
      onProgress: (s) => { progress.value = s } })
    recordHistory(images.value)
    ElMessage.success(translate("已取回上次生成的图片！"))
  } catch (e) {
    error.value = translate("上次任务：") + (e.message || translate("未能取回"))
  } finally {
    clearGenTask(PAGE)
    busy.value = false
    progress.value = ''
  }
}

async function save(url, i) {
  const base = prompt.value.trim().slice(0, 12).replace(/[\\/:*?"<>|\s]+/g, '-') || 't2i'
  try {
    const dest = await downloadAbsoluteToFile(url, `${base}-${Date.now()}-${i + 1}.png`, 'output')
    if (dest) ElMessage.success(translate("已保存到：") + dest)
  } catch (e) {
    ElMessage.error(translate("保存失败：") + (e.message || translate("图片链接可能已过期，请重新生成")))
  }
}

let offKeysSaved = null
let offKeyMode = null
onMounted(() => { loadKey(); tryResume(); offKeysSaved = onKeysSaved(loadKey); offKeyMode = onKeyModeChanged(loadKey) })
onBeforeUnmount(() => { offKeysSaved?.(); offKeyMode?.() })
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 920px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 640px; line-height: 1.6; }

.form-card { margin-bottom: var(--space-lg); }
.lbl { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-meta); color: var(--color-text-primary); margin-bottom: 10px; }
.lbl.mt { margin-top: var(--space-lg); }
.lbl :deep(svg) { color: var(--color-text-secondary); }
.opts { display: flex; flex-wrap: wrap; gap: var(--space-lg); margin-top: var(--space-lg); }
.opt { display: flex; flex-direction: column; gap: 6px; min-width: 180px; flex: 1; }
.opt-lbl { font-size: var(--font-label); color: var(--color-text-tertiary); }
.opt-ctrl { width: 100%; }
.actions { display: flex; justify-content: flex-end; margin-top: var(--space-xl); }
.warn { font-size: var(--font-meta); color: var(--color-warning-normal); display: flex; align-items: center; gap: 4px; margin-top: 10px; }
.warn a { color: var(--color-text-brand); cursor: pointer; font-weight: 600; }

.result-card { margin-bottom: var(--space-lg); }
.doing { display: flex; align-items: center; gap: 8px; font-size: var(--font-meta); color: var(--color-text-secondary); padding: var(--space-md); }
.doing :deep(svg) { color: var(--color-text-brand); }
.doing-stop { margin-left: auto; flex-shrink: 0; }
.lbl-batch { margin-left: auto; font-weight: 400; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: var(--space-md); margin-bottom: var(--space-md); }
.cell { position: relative; border-radius: var(--radius-m); overflow: hidden; background: var(--color-fill-primary); }
.img { width: 100%; display: block; aspect-ratio: 1 / 1; object-fit: cover; }
.save-btn { position: absolute; right: 8px; bottom: 8px; }
.result-actions { display: flex; align-items: center; gap: var(--space-md); flex-wrap: wrap; }
.result-meta { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.spin { animation: t2i-spin .9s linear infinite; }
@keyframes t2i-spin { to { transform: rotate(360deg); } }
</style>
