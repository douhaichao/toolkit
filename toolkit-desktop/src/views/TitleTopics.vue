<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("标题话题助手") }}</h2>
        <p class="subtitle">{{ $t("粘贴口播文案或主题，AI 一键产出吸睛标题 + 话题标签。支持官方Key代理（实时扣余额）或自己的 Key 直连（费用自付）。") }}</p>
      </div>
    </header>

    <KeyModeBar ref="modeBar" kind="chat" :model="model" />

    <el-card class="form-card" shadow="never">
      <div class="lbl"><FileText :size="20" /><span>{{ $t("文案 / 主题") }}</span></div>
      <el-input v-model="text" type="textarea" :rows="5" resize="none" class="selectable"
        :placeholder="$t(&quot;把口播文案或视频主题粘贴到这里，例：教你3招在家做出餐厅级别的煎牛排…&quot;)" maxlength="2000" show-word-limit />

      <div class="opts">
        <div class="opt">
          <span class="opt-lbl">{{ $t("文本模型") }}</span>
          <el-select v-model="model" class="opt-ctrl">
            <el-option v-for="m in QWEN.models" :key="m.id" :label="modelOptionLabel(m)" :value="m.id" />
          </el-select>
        </div>
      </div>

      <div class="actions">
        <el-button type="primary" size="large" :loading="busy" :disabled="!text.trim()" @click="run">
          <template #icon><Sparkles :size="20" /></template>
          {{ busy ? $t("生成中…") : $t("生成标题 & 话题") }}
        </el-button>
      </div>
      <div v-if="!keyReady" class="warn">
        <AlertCircle :size="20" /> {{ $t("尚未配置阿里百炼 Key，") }}<a @click="openModelSettings">{{ $t("去「设置 · 模型设置」填写") }}</a>
        {{ $t("（或切换为「官方Key · 代理模式」，实时从余额扣费）") }}
      </div>
    </el-card>

    <el-card v-if="busy || result || error" class="result-card" shadow="never">
      <div v-if="busy" class="doing"><Loader :size="20" class="spin" /><span>{{ $t("AI 生成中…") }}</span></div>
      <template v-else-if="result">
        <div class="res-head">
          <span class="res-title"><Hash :size="20" /> {{ $t("生成结果") }}</span>
          <el-button size="small" plain @click="copyAll"><template #icon><Copy :size="20" /></template>{{ $t("复制全部") }}</el-button>
        </div>
        <el-input v-model="result" type="textarea" :rows="10" resize="none" class="selectable" />
      </template>
      <el-alert v-else-if="error" type="error" :closable="false" show-icon :title="$t(error)" />
    </el-card>

  </div>
</template>

<script setup>
import { t as translate, locale } from '../i18n/index.js'

import { ref, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { FileText, Sparkles, Hash, Copy, Loader, AlertCircle } from '../icons/index.js'
import { LLM_CATALOG, modelOptionLabel } from '../modelCatalog'
import { chat } from '../localAI'
import { getSecret, hasSecret } from '../localKeys'
import { isOfficialMode, onKeyModeChanged } from '../keyMode'
import { proxyChat } from '../proxyGen'
import { confirmGenCost } from '../cloudGen'
import { openModelSettings, onKeysSaved } from '../uiBus'
import KeyModeBar from '../components/KeyModeBar.vue'

const QWEN = LLM_CATALOG.qwen

const SYSTEM_ZH = '你是资深短视频运营。根据用户提供的口播文案或主题，产出内容，严格按下面格式输出，不要任何多余解释：\n'
  + '【爆款标题】\n1. （不超过20字，带钩子）\n2. \n3. \n【话题标签】\n#标签1 #标签2 #标签3 #标签4 #标签5 #标签6 #标签7 #标签8'

const keyReady = ref(false)
const modeBar = ref(null)
const text = ref('')
const model = ref(QWEN.models.find((m) => m.level === '中级')?.id || QWEN.models[0].id)
const busy = ref(false)
const result = ref('')
const error = ref('')

function loadKey() { keyReady.value = isOfficialMode() || hasSecret('key_qwen') }

async function run() {
  if (busy.value) return
  if (!text.value.trim()) { ElMessage.warning(translate("请先粘贴文案或主题")); return }
  const official = isOfficialMode()
  let apiKey = ''
  if (!official) {
    apiKey = await getSecret('key_qwen')
    if (!apiKey) { ElMessage.warning(translate("请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为官方Key代理模式")); openModelSettings(); return }
  } else {
    // 官方代理模式：扣费前弹确认框明示预扣上限（按实际 tokens 结算，超出部分退回）
    const c = await confirmGenCost({ kind: 'chat', model: model.value })
    if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  }
  busy.value = true
  error.value = ''
  result.value = ''
  try {
    const system = locale.value === 'en' ? 'You are an experienced short-video editor. Based on the user script or topic, output exactly three catchy English titles (at most 20 characters each) under [Titles], followed by eight hashtags under [Hashtags]. Do not add explanations. Preserve user facts.' : SYSTEM_ZH
    result.value = official
      ? await proxyChat({ model: model.value, system, user: text.value.trim(), note: '标题话题' })
      : await chat({ baseUrl: QWEN.base_url, apiKey, model: model.value, system, user: text.value.trim() })
    if (!result.value) throw new Error(translate("模型未返回内容，请重试"))
    ElMessage.success(translate("生成完成！"))
  } catch (e) {
    error.value = e.message || translate("生成失败")
  } finally {
    busy.value = false
    modeBar.value?.refresh()   // 代理模式下扣费后刷新提示条余额
  }
}

async function copyAll() {
  try { await navigator.clipboard.writeText(result.value); ElMessage.success(translate("已复制")) }
  catch (_) { ElMessage.warning(translate("复制失败，请手动选择文本")) }
}

let offKeysSaved = null
let offKeyMode = null
onMounted(() => {
  loadKey()
  offKeysSaved = onKeysSaved(loadKey)
  offKeyMode = onKeyModeChanged(loadKey)
  // 从「视频转文本」一键带入的文案（sessionStorage 中转，用完即清）
  try {
    const seed = sessionStorage.getItem('tk_tt_seed')
    if (seed) {
      text.value = seed
      sessionStorage.removeItem('tk_tt_seed')
      ElMessage.success(translate("已带入提取的文案，点「生成标题 & 话题」即可"))
    }
  } catch (_) { /* ignore */ }
})
onBeforeUnmount(() => { offKeysSaved?.(); offKeyMode?.() })
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 920px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 640px; line-height: 1.6; }

.form-card { margin-bottom: var(--space-lg); }
.lbl { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-meta); color: var(--color-text-primary); margin-bottom: 10px; }
.lbl :deep(svg) { color: var(--color-text-secondary); }
.opts { display: flex; flex-wrap: wrap; gap: var(--space-lg); margin-top: var(--space-lg); }
.opt { display: flex; flex-direction: column; gap: 6px; min-width: 220px; }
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
.spin { animation: tt-spin .9s linear infinite; }
@keyframes tt-spin { to { transform: rotate(360deg); } }
</style>
