<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("视频反推提示词") }}</h2>
        <p class="subtitle">{{ $t("上传一段视频，AI 反推出可直接用于「文生视频 / 图生视频」的提示词，帮你复刻同款画面与运镜。CYOK 用你自己的 Key 免费，代理模式按用量实时扣费。") }}</p>
      </div>
    </header>

    <KeyModeBar ref="modeBar" kind="vl-prompt" :model="resolvedModel()" />

    <el-card class="form-card" shadow="never">
      <div class="picker" :class="{ ready: !!srcName }" @click="pick">
        <template v-if="!srcName">
          <div class="pk-icon"><Upload :size="24" /></div>
          <div class="pk-title">{{ $t("点击选择要反推的视频") }}</div>
          <div class="pk-desc">{{ $t("支持 MP4 / MOV / MKV / AVI 等；建议 ≤ 100MB、时长较短（画面越聚焦反推越准）") }}</div>
        </template>
        <template v-else>
          <div class="pk-icon ok"><FileVideo :size="24" /></div>
          <div class="pk-title">{{ srcName }}</div>
          <div class="pk-desc">{{ $t("点击可重新选择") }}</div>
        </template>
      </div>

      <div class="lbl mt"><Wand2 :size="20" /><span>{{ $t("补充要求（可选）") }}</span></div>
      <el-input v-model="instruction" type="textarea" :rows="2" resize="none" class="selectable"
        :placeholder="$t(&quot;例：更强调运镜与光影；或指定风格：赛博朋克 / 治愈系 / 纪录片感&quot;)" maxlength="300" />

      <div class="opts">
        <div class="opt">
          <span class="opt-lbl">{{ $t("视觉模型") }}</span>
          <el-select v-model="model" class="opt-ctrl">
            <el-option v-for="m in VIDEO_TO_PROMPT_MODELS" :key="m.id" :label="vlModelLabel(m)" :value="m.id" />
            <el-option :label="$t(&quot;自定义…（手填 model id）&quot;)" :value="CUSTOM" />
          </el-select>
        </div>
        <div class="opt" v-if="model === CUSTOM">
          <span class="opt-lbl">{{ $t("自定义 model") }}</span>
          <el-input v-model="customModel" class="opt-ctrl selectable" :placeholder="$t(&quot;如 qwen-vl-max-latest&quot;)" />
        </div>
        <div class="opt">
          <span class="opt-lbl">{{ $t("输出语言") }}</span>
          <el-select v-model="lang" class="opt-ctrl">
            <el-option v-for="l in PROMPT_LANGS" :key="l.value" :label="$t(l.label)" :value="l.value" />
          </el-select>
        </div>
      </div>

      <div class="actions">
        <el-button type="primary" size="large" :loading="busy" :disabled="!srcPath" @click="run">
          <template #icon><ScanText :size="20" /></template>
          {{ busy ? ($t(progress) || $t("反推中…")) : $t("反推提示词") }}
        </el-button>
      </div>
      <div v-if="!keyReady" class="warn">
        <AlertCircle :size="20" /> {{ $t("尚未配置阿里百炼 Key，") }}<a @click="openModelSettings">{{ $t("去「设置 · 模型设置」填写") }}</a>
        {{ $t("（或切换为「官方Key · 代理模式」，实时从余额扣费）") }}
      </div>
    </el-card>

    <el-card v-if="busy || result || error" class="result-card" shadow="never">
      <div v-if="busy" class="doing">
        <Loader :size="20" class="spin" /><span>{{ $t(progress) || $t("云端处理中…") }}</span>
      </div>
      <template v-else-if="result">
        <div class="res-head">
          <span class="res-title"><Sparkles :size="20" /> {{ $t("反推出的提示词") }}</span>
          <el-button size="small" plain @click="copy">
            <template #icon><Copy :size="20" /></template>{{ $t("复制") }}
          </el-button>
        </div>
        <el-input v-model="result" type="textarea" :rows="6" resize="none" class="selectable"
          :placeholder="$t(&quot;反推出的提示词会显示在这里，可编辑后复制&quot;)" />
        <p class="res-hint">{{ $t("可直接粘到「文生视频 / 图生视频」的画面提示词里生成同款。") }}</p>
      </template>
      <el-alert v-else-if="error" type="error" :closable="false" show-icon :title="$t(error)" />
    </el-card>

  </div>
</template>

<script setup>
import { t as translate, locale } from '../i18n/index.js'

import { ref, onMounted, onBeforeUnmount } from 'vue'
import { open } from '@tauri-apps/plugin-dialog'
import { ElMessage } from '../i18n/messages.js'
import { Wand2, ScanText, Sparkles, Upload, FileVideo, Copy, Loader, AlertCircle } from '../icons/index.js'
import { videoToPrompt, VIDEO_TO_PROMPT_MODELS, VIDEO_TO_PROMPT_CUSTOM, vlModelLabel, PROMPT_LANGS, VL_KEY,
  buildPromptSystem, buildPromptUser } from '../localVideoToPrompt'
import { getSecret, hasSecret } from '../localKeys'
import { isOfficialMode, onKeyModeChanged } from '../keyMode'
import { proxyVlPrompt } from '../proxyGen'
import { confirmGenCost } from '../cloudGen'
import { uploadLocalFile, pickerDir } from '../api'
import { openModelSettings, onKeysSaved } from '../uiBus'
import KeyModeBar from '../components/KeyModeBar.vue'

const modeBar = ref(null)

const CUSTOM = VIDEO_TO_PROMPT_CUSTOM
const VIDEO_EXT = ['mp4', 'mov', 'm4v', 'mkv', 'avi', 'flv', 'webm']

const keyReady = ref(false)
const srcPath = ref('')
const srcName = ref('')
const instruction = ref('')
const lang = ref(locale.value === 'en' ? 'en' : 'zh')
const model = ref(VIDEO_TO_PROMPT_MODELS[0]?.id || '')
const customModel = ref('')
const busy = ref(false)
const progress = ref('')
const result = ref('')
const error = ref('')

// 代理模式恒可发起（余额由后端校验）；CYOK 需已配百炼 Key。
function loadKey() { keyReady.value = isOfficialMode() || hasSecret(VL_KEY) }
function resolvedModel() { return model.value === CUSTOM ? (customModel.value || '').trim() : model.value }

async function pick() {
  if (busy.value) return
  let picked
  try { picked = await open({ multiple: false, filters: [{ name: translate("视频"), extensions: VIDEO_EXT }], defaultPath: await pickerDir('video') }) } catch (_) { return }
  if (!picked) return
  srcPath.value = picked
  srcName.value = picked.split(/[\\/]/).pop() || 'video.mp4'
  result.value = ''
  error.value = ''
}

async function run() {
  if (busy.value) return
  if (!srcPath.value) { ElMessage.warning(translate("请先选择要反推的视频")); return }
  const m = resolvedModel()
  if (!m) { ElMessage.warning(translate("请选择或填写视觉模型")); return }
  const official = isOfficialMode()
  let apiKey = ''
  if (official) {
    if (m !== 'qwen-vl-max' && m !== 'qwen-vl-plus') {
      ElMessage.warning(translate("代理模式仅支持 qwen-vl-max / qwen-vl-plus，自定义模型请用自己的 Key（CYOK）"))
      return
    }
    // 代理模式：扣费前弹确认框明示预扣上限（按 token 结算，超出退回）
    const c = await confirmGenCost({ kind: 'vl-prompt', model: m })
    if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  } else {
    apiKey = await getSecret(VL_KEY)
    if (!apiKey) { ElMessage.warning(translate("请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为官方Key代理模式")); openModelSettings(); return }
  }
  busy.value = true
  error.value = ''
  result.value = ''
  try {
    progress.value = translate("上传视频…")
    const up = await uploadLocalFile('/api/video-rewrite/ephemeral-upload', srcPath.value)
    if (!up || !up.url) throw new Error(translate("视频上传失败"))
    progress.value = official ? translate("模型观看视频中（代理计费）…") : translate("模型观看视频中…")
    if (official) {
      result.value = await proxyVlPrompt({
        fileUrl: up.url, model: m,
        system: buildPromptSystem(lang.value, instruction.value),
        user: buildPromptUser(lang.value),
        note: srcName.value.slice(0, 60),
      })
    } else {
      result.value = await videoToPrompt({
        apiKey, model: m, fileUrl: up.url, lang: lang.value, instruction: instruction.value,
        onProgress: (t) => { progress.value = t },
      })
    }
    ElMessage.success(translate("反推完成！"))
  } catch (e) {
    error.value = e.message || translate("反推失败")
  } finally {
    busy.value = false
    progress.value = ''
    modeBar.value?.refresh()   // 代理模式扣费后刷新余额
  }
}

async function copy() {
  if (!result.value) return
  try { await navigator.clipboard.writeText(result.value); ElMessage.success(translate("提示词已复制")) }
  catch (_) { ElMessage.warning(translate("复制失败，请手动选择文本")) }
}

let offKeysSaved = null
let offKeyMode = null
onMounted(() => { loadKey(); offKeysSaved = onKeysSaved(loadKey); offKeyMode = onKeyModeChanged(loadKey) })
onBeforeUnmount(() => { offKeysSaved?.(); offKeyMode?.() })
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 920px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 660px; line-height: 1.6; }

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
.res-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
.res-title { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size:var(--font-card-title); color: var(--color-text-primary); }
.res-title :deep(svg) { color: var(--color-success-normal); }
.res-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); margin: 10px 0 0; }
.spin { animation: v2p-spin .9s linear infinite; }
@keyframes v2p-spin { to { transform: rotate(360deg); } }
</style>
