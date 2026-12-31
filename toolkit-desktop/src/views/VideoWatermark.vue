<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("视频去水印") }}</h2>
        <p class="subtitle">{{ $t("擦掉视频里的硬字幕与台标水印，按周围画面自然填充。") }}{{ pricePerMin }} {{ $t("元/分钟，不足 1 分钟按 1 分钟，任务失败自动全额退回。") }}</p>
      </div>
    </header>

    <el-alert v-if="quota && !available" type="warning" :closable="false" show-icon
      :title="$t(&quot;视频去水印暂不可用&quot;)" :description="$t(unavailableText)"
      style="margin-bottom:16px" />

    <!-- 本功能没有 CYOK：额度来自平台采购的资源包，用户的 Key 跑不了 -->
    <el-alert type="info" :closable="false" show-icon style="margin-bottom:16px"
      :title="$t(&quot;本功能仅平台代理模式&quot;)"
      :description="$t(&quot;视频擦除由平台统一调用云端服务，不使用你自己的 Key——即使你已在「模型设置」填了阿里百炼 Key 也不影响这里，费用一律从账户余额按分钟扣。&quot;)" />

    <el-card class="form-card" shadow="never">
      <div class="picker" :class="{ ready: !!srcUrl }" @click="pick">
        <template v-if="!srcUrl">
          <div class="pk-icon"><Eraser :size="24" /></div>
          <div class="pk-title">{{ $t("点击选择视频") }}</div>
          <div class="pk-desc">{{ $t("MP4 / MOV，不超过") }} {{ maxMb }}{{ $t("MB，单次最长") }} {{ maxMinutes }} {{ $t("分钟") }}</div>
        </template>
        <template v-else>
          <div class="pk-name">{{ srcName }}{{ $t("（点击可重选）") }}</div>
        </template>
      </div>

      <template v-if="srcUrl">
        <div class="lbl mt"><Crop :size="20" /><span>{{ $t("在画面上框出水印位置（可框多个；不框则自动检测画面下方 30%）") }}</span></div>
        <div class="stage" ref="stage" @mousedown="onDown">
          <video :src="srcUrl" @loadedmetadata="onMeta" muted playsinline preload="metadata" />
          <div v-for="(r, i) in regions" :key="i" class="rg"
               :style="{ left: pct(r[0]), top: pct(r[1]), width: pct(r[2]), height: pct(r[3]) }">
            <span class="rg-x" @mousedown.stop @click.stop="delRegion(i)">×</span>
          </div>
          <div v-if="box" class="rg drawing"
               :style="{ left: box.x + 'px', top: box.y + 'px', width: box.w + 'px', height: box.h + 'px' }" />
        </div>
        <div class="hint">{{ $t("按住左键拖动框选，点框右上角 × 删除。框比水印稍大一点效果更好。") }}</div>

        <div class="lbl mt"><Type :size="20" /><span>{{ $t("擦除方式") }}</span></div>
        <el-radio-group v-model="mode" :disabled="busy">
          <el-radio-button value="text">{{ $t("去字幕 / 文字") }}</el-radio-button>
          <el-radio-button value="logo">{{ $t("去图标 / 水印") }}</el-radio-button>
        </el-radio-group>
        <div class="hint">
          {{ mode === 'text' ? $t("适合烧死在画面里的硬字幕、台词条、滚动文字。") : $t("适合固定位置的台标、LOGO、平台角标。") }}
        </div>

        <div class="lbl mt"><Clock :size="20" /><span>{{ $t("处理范围") }}</span></div>
        <el-checkbox v-model="useTime" :disabled="busy">{{ $t("只擦某个时间段（不勾=整片）") }}</el-checkbox>
        <div v-if="useTime" class="trow">
          <el-input-number v-model="tStart" :min="0" :max="Math.max(0, duration - 0.5)" :step="1" :precision="1" size="small" />
          <span class="tsep">{{ $t("至") }}</span>
          <el-input-number v-model="tEnd" :min="0" :max="duration || 0" :step="1" :precision="1" size="small" />
          <span class="tsep">{{ $t("秒") }}</span>
        </div>
        <div v-if="useTime" class="hint">{{ $t("例：片头 0–8 秒有一行标题字幕，只擦这段，正片字幕保留。") }}</div>

        <div v-if="duration" class="quote">
          <span>{{ $t("时长") }} {{ duration.toFixed(1) }} {{ $t("秒 → 计费") }} {{ minutes }} {{ $t("分钟") }}</span>
          <b>{{ $t("预计 ¥") }}{{ estCost }}</b>
        </div>
        <el-alert v-if="tooLong" type="error" :closable="false" show-icon style="margin-bottom:12px"
          :title="$t(&quot;视频过长（{p0} 分钟），单次最多 {p1} 分钟，请先裁剪&quot;, { p0: minutes, p1: maxMinutes })" />
      </template>

      <el-progress v-if="busy && uploadPct > 0 && uploadPct < 100" :percentage="uploadPct" :stroke-width="6" />
      <div class="actions">
        <el-button type="primary" size="large" :loading="busy" :disabled="!canStart" @click="start">
          <template #icon><Eraser :size="20" /></template>
          {{ busy ? (stageText || $t("处理中…")) : $t("开始去水印") }}
        </el-button>
      </div>
    </el-card>

    <el-card v-if="busy || job || error" class="res" shadow="never">
      <div v-if="busy" class="doing"><Loader :size="20" class="spin" /><span>{{ stageText || $t("处理中…") }}</span></div>
      <template v-else-if="job && job.status === 'success'">
        <video :src="job.video_url" controls class="out" />
        <div class="res-b">
          <span class="meta">{{ $t("扣费 ¥") }}{{ job.cost.toFixed(2) }} · {{ job.minutes }} {{ $t("分钟") }}</span>
          <el-button type="primary" size="small" @click="save(job)">
            <template #icon><Download :size="20" /></template>{{ $t("保存到本地") }}
          </el-button>
        </div>
      </template>
      <el-alert v-else-if="error" type="error" :closable="false" show-icon :title="$t(error)" />
    </el-card>

    <el-card v-if="jobs.length" class="res" shadow="never">
      <div class="lbl"><History :size="20" /><span>{{ $t("最近任务") }}</span></div>
      <div v-for="j in jobs" :key="j.id" class="row">
        <span class="r-name">{{ j.filename }}</span>
        <el-tag size="small" :type="statusTag(j.status)" effect="light">{{ statusLabel(j.status) }}</el-tag>
        <span class="r-cost">¥{{ j.cost.toFixed(2) }}</span>
        <el-button v-if="j.video_url" text size="small" @click="save(j)">{{ $t("保存") }}</el-button>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

// 视频去水印（桌面端）：与网页端同一套后端 /api/video-watermark/*。
// ⚠️ 仅代理模式、无 CYOK——IMS 额度来自平台采购的资源包，用户自己的 Key 跑不了（页面已明示）。
// 区域用归一化框选（IMS 的 LimitRegion），不需要用户另做蒙版图。
import { ref, computed, onMounted } from 'vue'
import { open } from '@tauri-apps/plugin-dialog'
import { convertFileSrc } from '@tauri-apps/api/core'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { Eraser, Crop, Type, Loader, Download, History, Clock } from '../icons/index.js'
import { api, putFileToUrl, statFile, downloadAbsoluteToFile, pickerDir } from '../api'

const quota = ref(null)
const srcPath = ref('')
const srcName = ref('')
const srcUrl = ref('')
const srcSize = ref(0)
const duration = ref(0)
const mode = ref('text')
const useTime = ref(false)
const tStart = ref(0)
const tEnd = ref(0)
const regions = ref([])
const box = ref(null)
const stage = ref(null)
let dragStart = null

const busy = ref(false)
const stageText = ref('')
const uploadPct = ref(0)
const job = ref(null)
const jobs = ref([])
const error = ref('')

const available = computed(() => !!(quota.value && quota.value.enabled))
// 不可用提示：普通用户只看到一句「暂时不可用」；服务端仅对管理员下发 admin_detail
// （里面才是 pip 安装、AccessKey 未配等排查步骤），终端用户拿不到也不该看到。
const unavailableText = computed(() => {
  const q = quota.value || {}
  return [q.reason || translate("服务暂时不可用，请稍后再试或联系客服"), q.admin_detail]
    .filter(Boolean).join('\n')
})
const pricePerMin = computed(() => Number((quota.value && quota.value.price_per_minute) || 1).toFixed(2))
const maxMb = computed(() => (quota.value && quota.value.max_mb) || 500)
const maxMinutes = computed(() => (quota.value && quota.value.max_minutes) || 30)
const minutes = computed(() => Math.max(1, Math.ceil((duration.value || 0) / 60 - 1e-9)))
const estCost = computed(() => (minutes.value * Number(pricePerMin.value)).toFixed(2))
const tooLong = computed(() => minutes.value > maxMinutes.value)
const canStart = computed(() => !busy.value && available.value && !!srcPath.value && duration.value > 0 && !tooLong.value)

async function loadQuota() { try { quota.value = await api.get('/api/video-watermark/quota') } catch (_) {} }
async function loadJobs() {
  try { jobs.value = (await api.get('/api/video-watermark/jobs', { limit: 8 })).rows || [] } catch (_) {}
}
onMounted(() => { loadQuota(); loadJobs() })

async function pick() {
  if (busy.value) return
  let p
  try {
    p = await open({ multiple: false, filters: [{ name: translate("视频"), extensions: ['mp4', 'mov', 'm4v'] }],
      defaultPath: await pickerDir('video') })
  } catch (_) { return }
  if (!p) return
  srcPath.value = p
  srcName.value = p.split(/[\\/]/).pop() || 'video.mp4'
  try { srcUrl.value = convertFileSrc(p) } catch (_) { srcUrl.value = '' }
  try { srcSize.value = (await statFile(p)).size || 0 } catch (_) { srcSize.value = 0 }
  duration.value = 0
  regions.value = []
  job.value = null
  error.value = ''
  if (srcSize.value > maxMb.value * 1024 * 1024) ElMessage.error(translate("文件超过 {p0}MB 上限", { p0: maxMb.value }))
}

function onMeta(e) { duration.value = e.target.duration || 0; tEnd.value = Math.round(duration.value * 10) / 10 }

function onDown(e) {
  if (busy.value) return
  const r = stage.value.getBoundingClientRect()
  dragStart = { x: e.clientX - r.left, y: e.clientY - r.top }
  box.value = { x: dragStart.x, y: dragStart.y, w: 0, h: 0 }
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}
function onMove(e) {
  if (!dragStart) return
  const r = stage.value.getBoundingClientRect()
  const cx = Math.min(Math.max(e.clientX - r.left, 0), r.width)
  const cy = Math.min(Math.max(e.clientY - r.top, 0), r.height)
  box.value = { x: Math.min(dragStart.x, cx), y: Math.min(dragStart.y, cy),
                w: Math.abs(cx - dragStart.x), h: Math.abs(cy - dragStart.y) }
}
function onUp() {
  window.removeEventListener('mousemove', onMove)
  window.removeEventListener('mouseup', onUp)
  const r = stage.value && stage.value.getBoundingClientRect()
  const b = box.value
  dragStart = null; box.value = null
  if (!r || !b || b.w < 8 || b.h < 8) return
  if (regions.value.length >= 4) { ElMessage.warning(translate("最多框选 4 个区域")); return }
  regions.value.push([+(b.x / r.width).toFixed(4), +(b.y / r.height).toFixed(4),
                      +(b.w / r.width).toFixed(4), +(b.h / r.height).toFixed(4)])
}
const pct = (v) => (v * 100).toFixed(2) + '%'
function delRegion(i) { regions.value.splice(i, 1) }

async function start() {
  if (!canStart.value) return
  const bal = Number((quota.value && quota.value.balance) || 0)
  if (bal < Number(estCost.value)) {
    ElMessage.error(translate("余额不足：本次需 ¥{p0}，当前 ¥{p1}，请到网页端充值", { p0: estCost.value, p1: bal.toFixed(2) }))
    return
  }
  const tnote = useTime.value ? translate("\n只擦 {p0}–{p1} 秒这一段", { p0: tStart.value, p1: tEnd.value }) : ''
  const rnote = regions.value.length ? translate("已框选 {p0} 个区域", { p0: regions.value.length }) : translate("未框选 → 按默认检测画面下方 30%")
  try {
    await ElMessageBox.confirm(
      translate("擦除方式：{p0}\n{p1}\n", { p0: mode.value === 'text' ? translate("去字幕 / 文字") : translate("去图标 / 水印"), p1: rnote }) +
      translate("视频 {p0} 秒 → 计费 {p1} 分钟\n", { p0: duration.value.toFixed(1), p1: minutes.value }) +
      translate("预计扣费 ¥{p0}（¥{p1}/分钟）\n\n任务失败会自动全额退回余额。", { p0: estCost.value, p1: pricePerMin.value }),
      translate("确认扣费"), { confirmButtonText: translate("确认并开始"), cancelButtonText: translate("取消"), type: 'warning' })
  } catch (_) { return }

  busy.value = true
  uploadPct.value = 0
  job.value = null
  error.value = ''
  try {
    stageText.value = translate("正在上传视频…")
    const pre = await api.post('/api/video-watermark/presign', { filename: srcName.value, size: srcSize.value })
    await putFileToUrl(pre.put_url, srcPath.value)
    uploadPct.value = 100

    stageText.value = translate("正在提交擦除任务…")
    await api.post(`/api/video-watermark/jobs/${pre.id}/start`,
      { mode: mode.value, regions: regions.value, note: srcName.value,
        time_range: useTime.value ? [tStart.value, tEnd.value] : [] })

    stageText.value = translate("云端擦除中，请稍候…")
    await poll(pre.id)
  } catch (e) {
    error.value = e.message || translate("处理失败")
  } finally {
    busy.value = false
    stageText.value = ''
    loadQuota(); loadJobs()
  }
}

async function poll(id) {
  const deadline = Date.now() + 35 * 60 * 1000
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 5000))
    let d
    try { d = await api.get(`/api/video-watermark/jobs/${id}`) } catch (_) { continue }
    if (d.status === 'success') { job.value = d; ElMessage.success(translate("已完成（扣费 ¥{p0}）", { p0: d.cost.toFixed(2) })); return }
    if (d.status === 'failed') { error.value = d.error || translate("擦除失败，费用已退回"); return }
  }
  ElMessage.warning(translate("处理时间较长，请稍后在下方「最近任务」里查看"))
}

async function save(j) {
  try {
    const base = (j.filename || 'video').replace(/\.[^.]+$/, '').slice(0, 20)
    const dest = await downloadAbsoluteToFile(j.video_url, `${base}-已去水印.mp4`, 'output')
    if (dest) ElMessage.success(translate("已保存到：") + dest)
  } catch (e) { ElMessage.error(translate("保存失败：") + (e.message || translate("链接可能已过期"))) }
}

const statusTag = (s) => ({ success: 'success', failed: 'danger', running: 'info', pending: 'info' }[s] || 'info')
const statusLabel = (s) => ({ success: translate("已完成"), failed: translate("失败"), running: translate("处理中"), pending: translate("待处理") }[s] || s)
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 920px; }
.page-head { margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 660px; line-height: 1.6; }
.form-card, .res { margin-bottom: var(--space-lg); }

.picker { border: 1px dashed var(--color-border-primary); border-radius: var(--radius-lg); padding: var(--space-xl);
  text-align: center; cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 6px;
  transition: border-color .15s, background .15s; }
.picker:hover { border-color: var(--color-text-brand); background: var(--color-fill-primary); }
.picker.ready { border-style: solid; padding: var(--space-md); }
.pk-icon { width: 52px; height: 52px; border-radius: var(--radius-lg); display: flex; align-items: center;
  justify-content: center; background: linear-gradient(135deg, #fb7185, #e11d48); color: #fff; box-shadow: var(--grad-shadow); }
.pk-title { font-size: var(--font-body); font-weight: 600; }
.pk-desc, .hint { font-size: var(--font-meta); color: var(--color-text-tertiary); line-height: 1.6; }
.hint { margin-top: 8px; }
.pk-name { font-size: var(--font-meta); color: var(--color-text-tertiary); word-break: break-all; }

.lbl { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-meta); margin-bottom: 10px; }
.lbl.mt { margin-top: var(--space-lg); }
.lbl :deep(svg) { color: var(--color-text-secondary); }

.stage { position: relative; user-select: none; cursor: crosshair; border-radius: var(--radius-m);
  overflow: hidden; border: 1px solid var(--color-border-primary); background: #000; }
.stage video { width: 100%; display: block; pointer-events: none; }
.rg { position: absolute; border: 2px solid #2563EB; background: rgba(37, 99, 235, .18); }
.rg.drawing { border-style: dashed; }
.rg-x { position: absolute; right: -9px; top: -9px; width: 18px; height: 18px; border-radius: 50%;
  background: #B53333; color: #fff; font-size: var(--font-meta); line-height: 18px; text-align: center; cursor: pointer; }

.quote { display: flex; align-items: center; justify-content: space-between; padding: 10px 12px;
  margin: var(--space-lg) 0 12px; border-radius: var(--radius-m); background: var(--color-fill-primary);
  font-size: var(--font-meta); color: var(--color-text-secondary); }
.quote b { color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.actions { display: flex; justify-content: flex-end; margin-top: var(--space-lg); }
.trow { display: flex; align-items: center; gap: 8px; margin-top: 8px; }
.tsep { font-size: var(--font-meta); color: var(--color-text-tertiary); }

.doing { display: flex; align-items: center; gap: 8px; font-size: var(--font-meta); color: var(--color-text-secondary); padding: var(--space-md); }
.doing :deep(svg) { color: var(--color-text-brand); }
.spin { animation: vw-spin .9s linear infinite; }
@keyframes vw-spin { to { transform: rotate(360deg); } }
.out { width: 100%; border-radius: var(--radius-m); margin-bottom: 10px; }
.res-b { display: flex; align-items: center; justify-content: space-between; }
.meta { font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.row { display: flex; align-items: center; gap: 10px; padding: 8px 0; font-size: var(--font-meta);
  border-top: 1px solid var(--color-border-primary); }
.r-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.r-cost { color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
</style>
