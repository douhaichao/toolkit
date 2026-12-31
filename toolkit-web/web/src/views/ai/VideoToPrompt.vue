<script setup>
// 视频转提示词（纯代理）：上传本地视频，用 qwen-vl 多模态“看视频”反推出可用于文/图生视频的提示词。
// 复用地基组件（WalletBar / confirmProxyCost / vlPrompt / mediaIo / genHistory），固定代理模式（无 CYOK）。
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from '../../i18n/messages.js'
import { Wand2, Upload, Copy, Sparkles, Loader } from '../../icons/index.js'
import WalletBar from '../../components/WalletBar.vue'
import RechargeDialog from '../../components/RechargeDialog.vue'
import { getProxyStatus, vlPrompt, isInsufficient } from '../../proxyClient'
import { confirmProxyCost } from '../../proxyCost'
import { pickAndUpload } from '../../mediaIo'
import { createGenHistory, updateGenHistory } from '../../genHistory'

const MODELS = [
  { id: 'qwen-vl-max', label: 'qwen-vl-max（推荐）' },
  { id: 'qwen-vl-plus', label: 'qwen-vl-plus' },
]

// ---- 状态 ----
const model = ref('qwen-vl-max')
const extra = ref('')           // 补充要求 → vlPrompt 的 user
const uploaded = ref(null)      // { url, name, file }
const uploading = ref(false)

const walletBar = ref(null)
const rechargeVisible = ref(false)
const status = ref(null)        // /api/proxy/status
const running = ref(false)
const result = ref('')          // 反推出的提示词
const error = ref('')

const available = computed(() => !!(status.value && status.value.enabled && status.value.key_configured))
const canRun = computed(() => !running.value && available.value && !!uploaded.value)

async function loadStatus() { try { status.value = await getProxyStatus() } catch (_) {} }
onMounted(loadStatus)

async function doUpload() {
  uploading.value = true
  try {
    const r = await pickAndUpload('video/*', { maxMb: 200 })
    if (r) uploaded.value = { url: r.url, name: r.name, file: r.file }
  } catch (e) {
    ElMessage.error((e && e.message) || '上传失败')
  } finally { uploading.value = false }
}

async function onRun() {
  if (!canRun.value) return
  error.value = ''

  // 1) 扣费前报价确认
  try {
    await confirmProxyCost(
      { kind: 'vl-prompt', model: model.value },
      { onRecharge: () => { rechargeVisible.value = true } },
    )
  } catch (e) {
    if (e === 'cancel' || e === 'recharge') return
    ElMessage.error((e && e.message) || '获取报价失败')
    return
  }

  // 2) 留痕 + 3) 调用
  running.value = true
  result.value = ''
  let hid = null
  try {
    hid = await createGenHistory({
      kind: 'vl-prompt',
      title: '视频反推提示词',
      status: 'running',
      inputs: { model: model.value, file_url: uploaded.value.url, user: extra.value.trim() },
    })
    const res = await vlPrompt({
      file_url: uploaded.value.url,
      model: model.value,
      user: extra.value.trim() || undefined,
      note: '视频反推',
    })
    result.value = res.content || ''
    await updateGenHistory(hid, { status: 'success', outputs: res.content, cost: res.cost }).catch(() => {})
    if (walletBar.value) walletBar.value.refresh()
  } catch (e) {
    const msg = (e && e.response && e.response.data && e.response.data.detail) || (e && e.message) || '反推失败'
    error.value = msg
    if (hid) await updateGenHistory(hid, { status: 'failed', error: msg }).catch(() => {})
    if (isInsufficient(e)) rechargeVisible.value = true
    else ElMessage.error(msg)
  } finally {
    running.value = false
  }
}

async function copyResult() {
  if (!result.value) return
  try {
    await navigator.clipboard.writeText(result.value)
    ElMessage.success('已复制到剪贴板')
  } catch (_) {
    ElMessage.error('复制失败，请手动选择文本复制')
  }
}
</script>

<template>
  <div class="v2p">
    <div class="head">
      <div class="h-icon"><Wand2 :size="32" weight="fill" /></div>
      <div>
        <h2 class="h-title">{{ $t("视频转提示词") }}</h2>
        <p class="h-sub">{{ $t("上传视频，AI 多模态反推出可用于文生视频 / 图生视频的提示词") }}</p>
      </div>
    </div>

    <WalletBar ref="walletBar" />

    <el-alert v-if="status && !available" type="warning" :closable="false" show-icon
      :title="$t(&quot;AI 能力暂不可用&quot;)" :description="$t(&quot;平台代理服务未开启，请稍后再试或联系客服。&quot;)" style="margin-bottom:16px" />

    <div class="body">
      <!-- 左：表单 -->
      <div class="form card">
        <!-- 模型 -->
        <div class="field">
          <label>{{ $t("模型") }}</label>
          <el-select v-model="model" style="width:100%">
            <el-option v-for="m in MODELS" :key="m.id" :label="$t(m.label)" :value="m.id" />
          </el-select>
        </div>

        <!-- 上传视频 -->
        <div class="field">
          <label>{{ $t("视频文件") }}</label>
          <div class="upload">
            <el-button :loading="uploading" @click="doUpload">
              <Upload :size="15" style="margin-right:6px" />{{ $t(uploaded ? '重新选择' : '选择视频') }}
            </el-button>
            <span v-if="uploaded" class="up-name">{{ uploaded.name }}</span>
          </div>
          <div v-if="uploaded" class="preview">
            <video :src="uploaded.url" controls />
          </div>
        </div>

        <!-- 补充要求 -->
        <div class="field">
          <label>{{ $t("补充要求（可选）") }}</label>
          <el-input v-model="extra" type="textarea" :rows="3"
            :placeholder="$t(&quot;例：突出镜头运动与光影，输出英文提示词；留空则用默认反推。&quot;)"
            maxlength="500" show-word-limit />
        </div>

        <el-button type="primary" class="run" :loading="running" :disabled="!canRun" @click="onRun">
          <Sparkles :size="16" style="margin-right:6px" />
          {{ $t(running ? '反推中…' : '开始反推') }}
        </el-button>
        <div v-if="error" class="err">{{ $t(error) }}</div>
      </div>

      <!-- 右：结果 -->
      <div class="output">
        <div class="card result-card">
          <div class="card-title">
            <span>{{ $t("反推提示词") }}</span>
            <el-button v-if="result && !running" size="small" @click="copyResult">
              <Copy :size="14" style="margin-right:5px" />{{ $t("复制 ") }}</el-button>
          </div>
          <div v-if="running" class="placeholder">
            <Loader :size="18" class="spin" />{{ $t(" 正在观看视频并反推… ") }}</div>
          <el-input v-else-if="result" v-model="result" type="textarea" :rows="14" readonly resize="none" />
          <div v-else class="placeholder muted">{{ $t("上传视频后点击「开始反推」，结果将显示在这里") }}</div>
        </div>
      </div>
    </div>

    <RechargeDialog v-model="rechargeVisible" @paid="walletBar && walletBar.refresh()" />
  </div>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center;
  justify-content: center; color: #fff; background: var(--color-category-video);  }
.h-title { font-size: var(--font-size-page-title); font-weight: 700; margin: 0; }
.h-sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin: 2px 0 0; }
.body { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr); gap: 20px; }
@media (max-width: 900px) { .body { grid-template-columns: 1fr; } }
.card { border: 1px solid var(--color-border, #E5E7EB); border-radius: 12px; padding: 20px; background: var(--color-fill-white, #fff); }
.field { margin-bottom: 16px; }
.field > label { display: block; font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 6px; }
.upload { display: flex; align-items: center; gap: 10px; }
.up-name { font-size: var(--font-size-meta); color: var(--color-text-tertiary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 200px; }
.preview { margin-top: 10px; }
.preview video { max-width: 100%; max-height: 180px; border-radius: 8px; border: 1px solid var(--color-border); }
.run { width: 100%; margin-top: 4px; }
.err { color: var(--color-error, #B53333); font-size: var(--font-size-meta); margin-top: 10px; }
.card-title { display: flex; align-items: center; justify-content: space-between; font-size: var(--font-size-card-title); font-weight: 600; margin-bottom: 14px; }
.result-card { min-height: 220px; }
.placeholder { display: flex; align-items: center; justify-content: center; gap: 8px; min-height: 160px; color: var(--color-text-secondary); }
.placeholder.muted { color: var(--color-text-tertiary); }
.spin { animation: v2p-spin 1s linear infinite; }
@keyframes v2p-spin { to { transform: rotate(360deg); } }
</style>
