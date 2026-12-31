<script setup>
// AI 生成工作台（纯代理）：一个组件按 kind 驱动 文生视频/图生视频/文生图/图像编辑/视频延长 5 种表单。
// 共用 /api/proxy/gen + 地基组件（WalletBar / confirmProxyCost / mediaIo / genHistory）。
import { ref, computed, onMounted, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  Clapperboard, Film, Image as ImageIcon, Wand2, GalleryHorizontalEnd,
  Upload, Download, Sparkles, Boxes, Send,
} from '../../icons/index.js'
import WalletBar from '../../components/WalletBar.vue'
import RechargeDialog from '../../components/RechargeDialog.vue'
import PublishDialog from '../../components/PublishDialog.vue'
import { GEN_CONFIGS } from '../../aiCatalog'
import { getProxyStatus } from '../../proxyClient'
import { pickAndUpload, downloadUrl } from '../../mediaIo'
import { useProxyGen } from '../../useProxyGen'
import { listGenHistory } from '../../genHistory'
import OssImage from '../../shared/media/OssImage.vue'

const props = defineProps({ kind: { type: String, required: true } })

const ICONS = { Clapperboard, Film, Image: ImageIcon, Wand2, GalleryHorizontalEnd }
const cfg = computed(() => GEN_CONFIGS[props.kind])
const headIcon = computed(() => ICONS[cfg.value.icon] || Boxes)

// ---- 表单状态 ----
const model = ref('')
const func = ref('')
const prompt = ref('')
const negative = ref('')
const size = ref('')
const count = ref(1)
const uploaded = ref(null)       // { url, name, file }
const uploading = ref(false)

const walletBar = ref(null)
const rechargeVisible = ref(false)
const publishVisible = ref(false)
const status = ref(null)         // /api/proxy/status
const history = ref([])

const { running, progress, result, error, run } = useProxyGen()

const activeFunc = computed(() =>
  (cfg.value.funcs || []).find((f) => f.value === func.value) || (cfg.value.funcs || [])[0])
const needPromptNow = computed(() =>
  cfg.value.funcs ? !!(activeFunc.value && activeFunc.value.needPrompt) : !!cfg.value.needPrompt)
const available = computed(() => !!(status.value && status.value.enabled && status.value.key_configured))

const canRun = computed(() => {
  if (running.value || !available.value) return false
  if ((cfg.value.needImage || cfg.value.needVideo) && !uploaded.value) return false
  if (needPromptNow.value && !prompt.value.trim()) return false
  return !!(cfg.value.model || model.value)
})

function resetForm() {
  const c = cfg.value
  model.value = c.model || (c.models && c.models[0] && c.models[0].id) || ''
  func.value = c.funcs ? c.funcs[0].value : ''
  size.value = c.sizes ? c.sizes[0].value : ''
  count.value = 1
  prompt.value = ''; negative.value = ''; uploaded.value = null
  result.value = null; error.value = ''
}

async function loadStatus() { try { status.value = await getProxyStatus() } catch (_) {} }
async function loadHistory() {
  try { history.value = (await listGenHistory({ kind: props.kind, limit: 8 })).rows || [] } catch (_) {}
}

// kind 变化（同组件不同路由）时重置。
watch(() => props.kind, () => { resetForm(); loadHistory() })
onMounted(() => { resetForm(); loadStatus(); loadHistory() })

async function doUpload() {
  const c = cfg.value
  const accept = c.imageAccept || c.videoAccept || ''
  uploading.value = true
  try {
    const r = await pickAndUpload(accept, { maxMb: 200 })
    if (r) uploaded.value = { url: r.url, name: r.name, file: r.file }
  } catch (e) {
    ElMessage.error((e && e.message) || '上传失败')
  } finally { uploading.value = false }
}

function buildInput() {
  const c = cfg.value
  const input = {}
  if (needPromptNow.value && prompt.value.trim()) input.prompt = prompt.value.trim()
  else if (c.needImage && prompt.value.trim()) input.prompt = prompt.value.trim()   // i2v 提示词可选
  if (c.needNegative && negative.value.trim()) input.negative_prompt = negative.value.trim()
  if (c.needImage && uploaded.value) input[c.imageKey] = uploaded.value.url
  if (c.needVideo && uploaded.value) input[c.videoKey] = uploaded.value.url
  if (c.funcs) input.function = func.value
  return input
}
function buildParams() {
  const c = cfg.value
  const p = {}
  if (c.sizes && size.value) p.size = size.value
  if (c.needCount) p.n = count.value
  return p
}

async function onRun() {
  const c = cfg.value
  const t = c.title + (prompt.value.trim() ? '：' + prompt.value.trim().slice(0, 20) : '')
  await run({
    kind: c.kind, model: c.model || model.value,
    input: buildInput(), parameters: buildParams(),
    count: c.needCount ? count.value : 1,
    title: t, note: prompt.value.trim().slice(0, 200), output: c.output,
    onRecharge: () => { rechargeVisible.value = true },
  })
  if (walletBar.value) walletBar.value.refresh()
  loadHistory()
}

function reopen(row) {
  try {
    const out = JSON.parse(row.outputs || '{}')
    if (out && (out.video || (out.images && out.images.length))) result.value = out
  } catch (_) {}
}
const statusTag = (s) => ({ success: 'success', failed: 'danger', running: 'info', pending: 'info' }[s] || 'info')
const statusLabel = (s) => ({ success: '已完成', failed: '失败', running: '生成中', pending: '排队' }[s] || s)
</script>

<template>
  <div class="ai-gen">
    <div class="head">
      <div class="h-icon" :class="{ 'image-icon': ['t2i', 'imageedit'].includes(kind) }"><component :is="headIcon" :size="32" weight="fill" /></div>
      <div>
        <h2 class="h-title">{{ $t(cfg.title) }}</h2>
        <p class="h-sub">{{ $t(cfg.subtitle) }}</p>
      </div>
    </div>

    <WalletBar ref="walletBar" />

    <el-alert v-if="status && !available" type="warning" :closable="false" show-icon
      :title="$t(&quot;AI 能力暂不可用&quot;)" description="平台代理服务未开启，请稍后再试或联系客服。" style="margin-bottom:16px" />

    <div class="body">
      <!-- 左：表单 -->
      <div class="form card">
        <!-- 模型 -->
        <div v-if="cfg.models" class="field">
          <label>{{ $t("模型") }}</label>
          <el-select v-model="model" style="width:100%">
            <el-option v-for="m in cfg.models" :key="m.id" :label="$t(m.label)" :value="m.id" />
          </el-select>
        </div>

        <!-- 图像编辑：功能 -->
        <div v-if="cfg.funcs" class="field">
          <label>{{ $t("功能") }}</label>
          <el-radio-group v-model="func">
            <el-radio-button v-for="f in cfg.funcs" :key="f.value" :value="f.value">{{ $t(f.label) }}</el-radio-button>
          </el-radio-group>
          <div class="hint">{{ activeFunc && $t(activeFunc.hint) }}</div>
        </div>

        <!-- 上传（图/视频） -->
        <div v-if="cfg.needImage || cfg.needVideo" class="field">
          <label>{{ $t(cfg.needVideo ? '源视频' : '图片') }}</label>
          <div class="upload">
            <el-button :loading="uploading" @click="doUpload">
              <Upload :size="15" style="margin-right:6px" />{{ $t(uploaded ? '重新选择' : '选择文件') }}
            </el-button>
            <span v-if="uploaded" class="up-name">{{ $t(uploaded.name) }}</span>
          </div>
          <div v-if="uploaded" class="preview">
            <OssImage v-if="cfg.needImage" :src="uploaded.url" :alt="$t(&quot;预览&quot;)" />
            <video v-else :src="uploaded.url" controls />
          </div>
        </div>

        <!-- 提示词 -->
        <div v-if="needPromptNow || cfg.needImage" class="field">
          <label>{{ $t(needPromptNow ? '提示词' : '提示词（可选）') }}</label>
          <el-input v-model="prompt" type="textarea" :rows="3"
            :placeholder="$t(cfg.needVideo ? '描述如何延长（可选）' : '描述你想要的画面')" maxlength="800" show-word-limit />
        </div>

        <!-- 负向词 -->
        <div v-if="cfg.needNegative" class="field">
          <label>{{ $t("不希望出现（可选）") }}</label>
          <el-input v-model="negative" type="textarea" :rows="2" :placeholder="$t(&quot;例：模糊、多余的手指&quot;)" maxlength="400" />
        </div>

        <!-- 尺寸 -->
        <div v-if="cfg.sizes" class="field">
          <label>{{ $t("尺寸") }}</label>
          <el-select v-model="size" style="width:100%">
            <el-option v-for="s in cfg.sizes" :key="s.value" :label="$t(s.label)" :value="s.value" />
          </el-select>
        </div>

        <!-- 张数 -->
        <div v-if="cfg.needCount" class="field">
          <label>{{ $t("数量") }}</label>
          <el-input-number v-model="count" :min="1" :max="4" />
        </div>

        <el-button type="primary" class="run" :loading="running" :disabled="!canRun" @click="onRun">
          <Sparkles :size="16" style="margin-right:6px" />
          {{ $t(running ? (progress || '生成中…') : '开始生成') }}
        </el-button>
        <div v-if="error" class="err">{{ $t(error) }}</div>
      </div>

      <!-- 右：结果 + 历史 -->
      <div class="output">
        <div class="card result-card">
          <div class="card-title">{{ $t("生成结果") }}</div>
          <div v-if="running" class="placeholder"><el-icon class="is-loading"><Boxes /></el-icon> {{ $t(progress || '生成中…') }}</div>
          <template v-else-if="result">
            <div v-if="result.type === 'video'" class="res-video">
              <video :src="result.video" controls />
              <el-button size="small" @click="downloadUrl(result.video, cfg.title + '.mp4')">
                <Download :size="14" style="margin-right:5px" />{{ $t("下载视频 ") }}</el-button>
            </div>
            <div v-else class="res-images">
              <div v-for="(u, i) in result.images" :key="i" class="res-img">
                <OssImage :src="u" loading="lazy" />
                <el-button size="small" @click="downloadUrl(u, cfg.title + '-' + (i + 1) + '.png')">
                  <Download :size="14" style="margin-right:5px" />{{ $t("下载 ") }}</el-button>
              </div>
            </div>
            <el-button type="primary" plain class="publish-btn" @click="publishVisible = true">
              <Send :size="15" style="margin-right:6px" />{{ $t("一键发布 ") }}</el-button>
          </template>
          <div v-else class="placeholder muted">{{ $t("填写左侧参数，点击「开始生成」") }}</div>
        </div>

        <div v-if="history.length" class="card hist-card">
          <div class="card-title">{{ $t("最近生成") }}</div>
          <div v-for="r in history" :key="r.id" class="hist-row" @click="reopen(r)">
            <span class="hr-title">{{ r.title || cfg.title }}</span>
            <el-tag size="small" :type="statusTag(r.status)" effect="light">{{ $t(statusLabel(r.status)) }}</el-tag>
            <span class="hr-time">{{ $t(r.created_at) }}</span>
          </div>
        </div>
      </div>
    </div>

    <RechargeDialog v-model="rechargeVisible" @paid="walletBar && walletBar.refresh()" />
    <PublishDialog v-if="result" v-model="publishVisible"
      :video="result.type === 'video' ? result.video : ''"
      :images="result.type === 'images' ? result.images : []" />
  </div>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center;
  justify-content: center; color: #fff; background: var(--color-category-video);  }
.h-icon.image-icon { background: var(--color-category-image); }
.h-title { font-size: var(--font-size-page-title); font-weight: 700; margin: 0; }
.h-sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin: 2px 0 0; }
.body { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr); gap: 20px; }
@media (max-width: 900px) { .body { grid-template-columns: 1fr; } }
.card { border: 1px solid var(--color-border, #E5E7EB); border-radius: 12px; padding: 20px; background: var(--color-fill-white, #fff); }
.field { margin-bottom: 16px; }
.field > label { display: block; font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 6px; }
.hint { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 6px; }
.upload { display: flex; align-items: center; gap: 10px; }
.up-name { font-size: var(--font-size-meta); color: var(--color-text-tertiary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 200px; }
.preview { margin-top: 10px; }
.preview img, .preview video { max-width: 100%; max-height: 180px; border-radius: 8px; border: 1px solid var(--color-border); }
.run { width: 100%; margin-top: 4px; }
.err { color: var(--color-error, #B53333); font-size: var(--font-size-meta); margin-top: 10px; }
.card-title { font-size: var(--font-size-card-title); font-weight: 600; margin-bottom: 14px; }
.result-card { min-height: 220px; }
.placeholder { display: flex; align-items: center; justify-content: center; gap: 8px; min-height: 160px; color: var(--color-text-secondary); }
.placeholder.muted { color: var(--color-text-tertiary); }
.res-video video { width: 100%; border-radius: 8px; margin-bottom: 10px; }
.res-images { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
.publish-btn { width: 100%; margin-top: 12px; }
.res-img img { width: 100%; border-radius: 8px; border: 1px solid var(--color-border); margin-bottom: 6px; }
.hist-card { margin-top: 16px; }
.hist-row { display: flex; align-items: center; gap: 10px; padding: 8px 0; cursor: pointer;
  border-top: 1px solid var(--color-border-secondary, #f0f0f0); font-size: var(--font-size-meta); }
.hist-row:first-of-type { border-top: none; }
.hr-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--color-text-primary); }
.hr-time { color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-variant-numeric: tabular-nums; }
</style>
