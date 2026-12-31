<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("AI 视频延长") }}</h2>
        <p class="subtitle">{{ $t("上传一段短视频，AI 顺势往后续帧、延长时长。支持官方Key代理（实时扣余额）或自己的 Key 直连（费用自付）。") }}</p>
      </div>
    </header>

    <KeyModeBar ref="modeBar" kind="video_extend" :model="resolvedModel()" :params="{}" />

    <el-card class="form-card" shadow="never">
      <div class="picker" :class="{ ready: !!srcName }" @click="pick">
        <template v-if="!srcName">
          <div class="pk-icon"><Upload :size="24" /></div>
          <div class="pk-title">{{ $t("点击选择要延长的视频") }}</div>
          <div class="pk-desc">{{ $t("支持 MP4 / MOV / MKV / AVI 等；建议 ≤ 100MB、时长较短") }}</div>
        </template>
        <template v-else>
          <div class="pk-icon ok"><FileVideo :size="24" /></div>
          <div class="pk-title">{{ srcName }}</div>
          <div class="pk-desc">{{ $t("点击可重新选择") }}</div>
        </template>
      </div>

      <div class="lbl mt"><Wand2 :size="20" /><span>{{ $t("延长画面描述（可选）") }}</span></div>
      <el-input v-model="prompt" type="textarea" :rows="2" resize="none" class="selectable"
        :placeholder="$t(&quot;例：镜头继续向前推进，人物走向远方&quot;)" maxlength="400" />

      <div class="opts">
        <div class="opt">
          <span class="opt-lbl">{{ $t("模型档位") }}</span>
          <el-select v-model="model" class="opt-ctrl">
            <el-option v-for="m in T2V_MODELS" :key="m.id" :label="genModelLabel(m)" :value="m.id" />
            <el-option :label="$t(&quot;自定义…（手填 model id）&quot;)" :value="CUSTOM" />
          </el-select>
        </div>
        <div class="opt" v-if="model === CUSTOM">
          <span class="opt-lbl">{{ $t("自定义 model") }}</span>
          <el-input v-model="customModel" class="opt-ctrl selectable" :placeholder="$t(&quot;如 wanx2.1-t2v-turbo&quot;)" />
        </div>
      </div>

      <div class="actions">
        <el-button type="primary" size="large" :loading="busy" :disabled="!srcPath" @click="run">
          <template #icon><Sparkles :size="20" /></template>
          {{ busy ? ($t(progress) || $t("处理中…")) : $t("延长视频") }}
        </el-button>
      </div>
      <div v-if="!keyReady" class="warn">
        <AlertCircle :size="20" /> {{ $t("尚未配置阿里百炼 Key，") }}<a @click="openModelSettings">{{ $t("去「设置 · 模型设置」填写") }}</a>
        {{ $t("（或切换为「官方Key · 代理模式」，实时从余额扣费）") }}
      </div>
    </el-card>

    <el-card v-if="busy || resultUrl || error" class="result-card" shadow="never">
      <div v-if="busy" class="doing">
        <Loader :size="20" class="spin" /><span>{{ $t(progress) || $t("云端处理中…") }}</span>
      </div>
      <template v-else-if="resultUrl">
        <video class="result-video" :src="resultUrl" controls preload="metadata"></video>
        <div class="result-actions">
          <el-button type="primary" @click="save"><template #icon><Download :size="20" /></template>{{ $t("保存到本地") }}</el-button>
          <span class="result-meta">{{ $t("成片直链有时效，请及时保存") }}</span>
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
import { open } from '@tauri-apps/plugin-dialog'
import { ElMessage } from '../i18n/messages.js'
import { Wand2, Sparkles, Upload, FileVideo, Download, Loader, AlertCircle } from '../icons/index.js'
import { T2V_MODELS, VIDEO_MODEL_CUSTOM, genModelLabel } from '../modelCatalog'
import { genVideoExtend, genReady, confirmGenCost, saveGenTask, clearGenTask, loadGenTask, resumeGenTask } from '../cloudGen'
import { onKeyModeChanged } from '../keyMode'
import { addHistory } from '../genHistory'
import { uploadLocalFile, downloadAbsoluteToFile, pickerDir } from '../api'
import { openModelSettings, onKeysSaved } from '../uiBus'
import GenHistory from '../components/GenHistory.vue'
import KeyModeBar from '../components/KeyModeBar.vue'

const CUSTOM = VIDEO_MODEL_CUSTOM
const VIDEO_EXT = ['mp4', 'mov', 'm4v', 'mkv', 'avi', 'flv', 'webm']
const PAGE = 'video-extend'   // 进行中任务留痕键（重进可续轮询）

const keyReady = ref(false)
const modeBar = ref(null)
const srcPath = ref('')
const srcName = ref('')
const prompt = ref('')
const model = ref(T2V_MODELS[0]?.id || '')
const customModel = ref('')
const busy = ref(false)
const progress = ref('')
const resultUrl = ref('')
const error = ref('')
const historyEl = ref(null)

function loadKey() { keyReady.value = genReady() }

function recordHistory(url) {
  addHistory({ page: PAGE, kind: 'video',
    summary: ((srcName.value || translate("视频延长")) + (prompt.value.trim() ? ' · ' + prompt.value.trim() : '')).slice(0, 60), url,
    params: { prompt: prompt.value, model: model.value, customModel: customModel.value } })
  historyEl.value?.refresh()
}

function onReuse(r) {
  const p = r.params || {}
  if (p.prompt != null) prompt.value = p.prompt
  if (p.model) model.value = p.model
  if (p.customModel != null) customModel.value = p.customModel
  ElMessage.success(translate("已回填该次参数；视频请重新选择"))
}
function resolvedModel() { return model.value === CUSTOM ? (customModel.value || '').trim() : model.value }

async function pick() {
  if (busy.value) return
  let picked
  try { picked = await open({ multiple: false, filters: [{ name: translate("视频"), extensions: VIDEO_EXT }], defaultPath: await pickerDir('video') }) } catch (_) { return }
  if (!picked) return
  srcPath.value = picked
  srcName.value = picked.split(/[\\/]/).pop() || 'video.mp4'
  resultUrl.value = ''
  error.value = ''
}

async function run() {
  if (busy.value) return
  if (!srcPath.value) { ElMessage.warning(translate("请先选择要延长的视频")); return }
  const m = resolvedModel()
  if (!m) { ElMessage.warning(translate("请选择或填写视频模型")); return }
  if (!genReady()) { ElMessage.warning(translate("请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为官方Key代理模式")); openModelSettings(); return }
  // 官方代理模式：扣费前弹确认框明示金额（CYOK 直接放行）
  const c = await confirmGenCost({ kind: 'video_extend', model: m, parameters: {} })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  busy.value = true
  error.value = ''
  resultUrl.value = ''
  try {
    progress.value = translate("上传视频…")
    const up = await uploadLocalFile('/api/video-rewrite/ephemeral-upload', srcPath.value)
    if (!up || !up.url) throw new Error(translate("视频上传失败"))
    const url = await genVideoExtend({
      model: m, videoUrl: up.url, prompt: prompt.value,
      onProgress: (t) => { progress.value = t },
      onTask: (id) => saveGenTask(PAGE, id, 'video'),
    })
    resultUrl.value = url
    recordHistory(url)
    ElMessage.success(translate("延长完成！"))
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
  progress.value = translate("发现上次未完成的任务，正在取回…")
  try {
    resultUrl.value = await resumeGenTask({ taskId: t.taskId, kind: 'video', mode: t.mode,
      onProgress: (s) => { progress.value = s } })
    recordHistory(resultUrl.value)
    ElMessage.success(translate("已取回上次的成片！"))
  } catch (e) {
    error.value = translate("上次任务：") + (e.message || translate("未能取回"))
  } finally {
    clearGenTask(PAGE)
    busy.value = false
    progress.value = ''
  }
}

async function save() {
  if (!resultUrl.value) return
  const base = (srcName.value.replace(/\.[^.]+$/, '') || 'extend').slice(0, 12).replace(/[\\/:*?"<>|\s]+/g, '-')
  try {
    const dest = await downloadAbsoluteToFile(resultUrl.value, `${base}-延长-${Date.now()}.mp4`, 'output')
    if (dest) ElMessage.success(translate("已保存到：") + dest)
  } catch (e) {
    ElMessage.error(translate("保存失败：") + (e.message || translate("成片链接可能已过期，请重试")))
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
.picker {
  border: 1px dashed var(--color-border-primary); border-radius: var(--radius-lg);
  padding: var(--space-xl); text-align: center; cursor: pointer; transition: border-color .15s ease, background .15s ease;
  display: flex; flex-direction: column; align-items: center; gap: 6px;
}
.picker:hover { border-color: var(--color-text-brand); background: var(--color-fill-primary); }
.picker.ready { border-style: solid; }
.pk-icon {
  width: 52px; height: 52px; border-radius: var(--radius-lg); display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #a855f7, #7c3aed); color: #fff; box-shadow: var(--grad-shadow); margin-bottom: 2px;
}
.pk-icon.ok { background: linear-gradient(135deg, #22c55e, #16a34a); }
.pk-title { font-size: var(--font-body); font-weight: 600; color: var(--color-text-primary); word-break: break-all; }
.pk-desc { font-size: var(--font-body); color: var(--color-text-tertiary);  font-weight: 400;}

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
.result-video { width: 100%; max-height: 460px; border-radius: var(--radius-m); background: #000; margin-bottom: var(--space-md); }
.result-actions { display: flex; align-items: center; gap: var(--space-md); flex-wrap: wrap; }
.result-meta { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.spin { animation: vex-spin .9s linear infinite; }
@keyframes vex-spin { to { transform: rotate(360deg); } }
</style>
