<script setup>
import { showInsufficientBalance } from '../../proxyCost'
// 视频去水印（阿里云 IMS 智能擦除）：上传 → 在首帧上框选水印位置 → 擦除 → 下载。
//
// ⚠️ 本功能**只有代理模式、没有 CYOK**：IMS 额度来自平台采购的资源包，用户拿自己的 Key 也跑不了。
//    所以页面不出现任何 Key 输入，扣费一律走钱包（1 元/分钟，不足 1 分钟按 1 分钟）。
// 区域用「归一化框选」而不是蒙版图：IMS 的 LimitRegion 收 [x, y, w, h]（0~1），比让用户
//    另做一张黑白 mask 简单得多；不框则用官方默认检测区（画面下方 30%，正好是硬字幕区）。
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from '../../i18n/messages.js'
import { Eraser, Upload, Download, Trash2 } from '../../icons/index.js'
import api, { apiErr } from '../../api'
import RechargeDialog from '../../components/RechargeDialog.vue'
import WsLayout from '../../components/workspace/WsLayout.vue'
import HowToDemo from '../../components/workspace/HowToDemo.vue'

const quota = ref(null)
const file = ref(null)
const objUrl = ref('')
const duration = ref(0)
const uploadPct = ref(0)
const busy = ref(false)
const stageText = ref('')
const job = ref(null)
const jobs = ref([])
const mode = ref('text')
const useTime = ref(false)
const tStart = ref(0)
const tEnd = ref(0)
const rechargeVisible = ref(false)

// 框选：normalized [x, y, w, h]
const regions = ref([])
const box = ref(null)          // 拖拽中的临时框（像素）
const stage = ref(null)        // 覆盖层 DOM
let dragStart = null

const available = computed(() => !!(quota.value && quota.value.enabled))
// 不可用提示：普通用户只看到一句「暂时不可用」；服务端仅对管理员下发 admin_detail
// （里面才是 pip 安装、AccessKey 未配等排查步骤）。
const unavailableText = computed(() => {
  const q = quota.value || {}
  return [q.reason || '服务暂时不可用，请稍后再试或联系客服', q.admin_detail]
    .filter(Boolean).join('\n')
})
const pricePerMin = computed(() => Number((quota.value && quota.value.price_per_minute) || 1).toFixed(2))
const minutes = computed(() => Math.max(1, Math.ceil((duration.value || 0) / 60 - 1e-9)))
const estCost = computed(() => (minutes.value * Number(pricePerMin.value)).toFixed(2))
const tooLong = computed(() => quota.value && minutes.value > quota.value.max_minutes)
const canStart = computed(() => !busy.value && available.value && !!file.value && duration.value > 0 && !tooLong.value)

async function loadQuota() {
  try { quota.value = (await api.get('/api/video-watermark/quota')).data } catch (_) {}
}
async function loadJobs() {
  try { jobs.value = (await api.get('/api/video-watermark/jobs', { params: { limit: 8 } })).data.rows || [] } catch (_) {}
}
onMounted(() => { loadQuota(); loadJobs() })
onBeforeUnmount(() => { if (objUrl.value) URL.revokeObjectURL(objUrl.value) })

const maxMb = computed(() => (quota.value && quota.value.max_mb) || 500)
const maxMinutes = computed(() => (quota.value && quota.value.max_minutes) || 30)

// 点选与拖入走同一个校验落库入口，避免拖进来的文件绕过大小/类型检查
function acceptFile(f) {
  if (!f) return
  if (!/^video\//.test(f.type) && !/\.(mp4|mov)$/i.test(f.name)) {
    ElMessage.error('请选择 MP4 / MOV 视频文件'); return
  }
  if (f.size > maxMb.value * 1024 * 1024) {
    ElMessage.error(`文件超过 ${maxMb.value}MB 上限`); return
  }
  if (objUrl.value) URL.revokeObjectURL(objUrl.value)
  file.value = f
  objUrl.value = URL.createObjectURL(f)
  duration.value = 0
  regions.value = []
  job.value = null
}

function pickFile() {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = 'video/mp4,video/quicktime'
  input.onchange = () => acceptFile(input.files && input.files[0])
  input.click()
}

// 拖放：投放区长得像能拖，就必须真的能拖，否则是在骗用户
const dragOver = ref(false)
function onDrop(e) {
  dragOver.value = false
  if (busy.value) return
  acceptFile(e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0])
}

function onMeta(e) { duration.value = e.target.duration || 0; tEnd.value = Math.round(duration.value * 10) / 10 }

// ---- 首帧上拖框选水印区域 ----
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
  box.value = {
    x: Math.min(dragStart.x, cx), y: Math.min(dragStart.y, cy),
    w: Math.abs(cx - dragStart.x), h: Math.abs(cy - dragStart.y),
  }
}
function onUp() {
  window.removeEventListener('mousemove', onMove)
  window.removeEventListener('mouseup', onUp)
  const r = stage.value && stage.value.getBoundingClientRect()
  const b = box.value
  dragStart = null
  box.value = null
  if (!r || !b || b.w < 8 || b.h < 8) return           // 误点忽略
  if (regions.value.length >= 4) { ElMessage.warning('最多框选 4 个区域'); return }
  regions.value.push([
    +(b.x / r.width).toFixed(4), +(b.y / r.height).toFixed(4),
    +(b.w / r.width).toFixed(4), +(b.h / r.height).toFixed(4),
  ])
}
const pct = (v) => (v * 100).toFixed(2) + '%'
function delRegion(i) { regions.value.splice(i, 1) }

function putToOss(putUrl, buf) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', putUrl)
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) uploadPct.value = Math.round((e.loaded / e.total) * 100)
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) { uploadPct.value = 100; resolve() }
      else reject(new Error(`上传失败（HTTP ${xhr.status}）`))
    }
    xhr.onerror = () => reject(new Error('上传网络错误，请重试'))
    xhr.send(buf)   // ArrayBuffer：不会自动带 Content-Type，与签名一致
  })
}

async function onStart() {
  if (!canStart.value) return
  const balance = Number((quota.value && quota.value.balance) || 0)
  if (balance < Number(estCost.value)) {
    await showInsufficientBalance({ title: '视频去水印', total: estCost.value, total_balance: balance },
      { onRecharge: () => { rechargeVisible.value = true } }).catch(() => {})
    return
  }
  const timeNote = useTime.value ? `<br/>只擦 <b>${tStart.value}–${tEnd.value}</b> 秒这一段` : ''
  const regionNote = regions.value.length
    ? `已框选 <b>${regions.value.length}</b> 个区域` : '未框选 → 按默认检测画面<b>下方 30%</b>'
  try {
    await ElMessageBox.confirm(
      `擦除方式：<b>${mode.value === 'text' ? '去字幕 / 文字' : '去图标 / 水印'}</b><br/>` +
      `${regionNote}${timeNote}<br/>视频时长 ${duration.value.toFixed(1)} 秒，按 <b>${minutes.value}</b> 分钟计费<br/>` +
      `预计扣费 <b>¥${estCost.value}</b>（¥${pricePerMin.value}/分钟，不足 1 分钟按 1 分钟）<br/>` +
      `<span style="color:var(--color-text-secondary);font-size:var(--font-size-meta)">任务失败会自动全额退回余额</span>`,
      '确认扣费',
      { dangerouslyUseHTMLString: true, confirmButtonText: '确认并开始', cancelButtonText: '取消', type: 'warning' })
  } catch (_) { return }

  busy.value = true
  uploadPct.value = 0
  job.value = null
  try {
    stageText.value = '正在上传视频…'
    const { data: pre } = await api.post('/api/video-watermark/presign',
      { filename: file.value.name, size: file.value.size })
    await putToOss(pre.put_url, await file.value.arrayBuffer())

    stageText.value = '正在提交擦除任务…'
    await api.post(`/api/video-watermark/jobs/${pre.id}/start`,
      { mode: mode.value, regions: regions.value, note: file.value.name,
        time_range: useTime.value ? [tStart.value, tEnd.value] : [] })

    stageText.value = '云端擦除中，请稍候…'
    await poll(pre.id)
  } catch (e) {
    if (e && e.response && e.response.status === 402) {
      ElMessage.error('余额不足，请充值后重试'); rechargeVisible.value = true
    } else {
      ElMessage.error(apiErr(e, '处理失败'))
    }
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
    try { d = (await api.get(`/api/video-watermark/jobs/${id}`)).data } catch (_) { continue }
    if (d.status === 'success') { job.value = d; ElMessage.success(`已完成（扣费 ¥${d.cost.toFixed(2)}）`); return }
    if (d.status === 'failed') { ElMessage.error(d.error || '擦除失败，费用已退回'); job.value = d; return }
  }
  ElMessage.warning('处理时间较长，请稍后到下方历史里查看')
}

async function removeJob(j) {
  try {
    await ElMessageBox.confirm('删除这条记录？', '删除', { type: 'warning' })
    await api.delete(`/api/video-watermark/jobs/${j.id}`)
    loadJobs()
  } catch (_) {}
}
const statusTag = (s) => ({ success: 'success', failed: 'danger', running: 'info', pending: 'info' }[s] || 'info')
const statusLabel = (s) => ({ success: '已完成', failed: '失败', running: '处理中', pending: '待处理' }[s] || s)
</script>

<template>
  <div class="vw" style="height:100%">
  <WsLayout canvas-label="画面框选与结果">
    <el-alert v-if="quota && !available" type="warning" :closable="false" show-icon
      :title="$t(&quot;视频去水印暂不可用&quot;)" :description="$t(unavailableText)" />

    <!-- 主卡片：模式说明 + 选视频 -->
    <div class="ws-card">
      <div class="ws-mode">
        <span class="vtile vt-amber ws-mode-ic"><Eraser :size="26" weight="fill" /></span>
        <div><h2>{{ $t("视频去水印") }}</h2><p>{{ $t("擦掉视频里的硬字幕与台标水印，按周围画面自然填充。") }}{{ $t(pricePerMin) }}{{ $t(" 元/分钟，不足 1 分钟按 1 分钟，失败自动退回") }}</p></div>
      </div>

      <!-- 投放区而不是小按钮：选文件是这一页的第一步主动作，得有相称的分量。
           选好之后收成一行摘要 —— 画面预览在右侧框选区里，不必重复显示。 -->
      <div class="picker" :class="{ ready: !!objUrl, over: dragOver, dis: busy }"
        @click="busy || pickFile()"
        @dragover.prevent="dragOver = !busy"
        @dragleave.prevent="dragOver = false"
        @drop.prevent="onDrop">
        <template v-if="!objUrl">
          <span class="pk-icon"><Upload :size="18" /></span>
          <span class="pk-title">{{ $t("点击选择视频，或把文件拖到这里") }}</span>
          <span class="pk-desc">{{ $t("MP4 / MOV，不超过 ") }}{{ $t(maxMb) }}{{ $t("MB，单次最长 ") }}{{ $t(maxMinutes) }}{{ $t(" 分钟") }}</span>
        </template>
        <span v-else class="pk-name">{{ file.name }}{{ $t("（点击可重选）") }}</span>
      </div>
    </div>

    <!-- 参数卡：一行一项（选完视频后出现） -->
    <template v-if="objUrl">
      <div class="ws-card ws-rows">
        <div class="ws-row">
          <label>{{ $t("擦除方式") }}</label>
          <div class="ws-ctl">
            <el-radio-group v-model="mode" :disabled="busy">
              <el-radio-button value="text">{{ $t("去字幕 / 文字") }}</el-radio-button>
              <el-radio-button value="logo">{{ $t("去图标 / 水印") }}</el-radio-button>
            </el-radio-group>
          </div>
        </div>
        <p class="vw-hint">{{ $t(mode === 'text' ? '适合烧死在画面里的硬字幕、台词条、滚动文字。' : '适合固定位置的台标、LOGO、平台角标。') }}</p>
        <div class="ws-row is-stack">
          <label>
            <el-checkbox v-model="useTime" :disabled="busy">{{ $t("只擦某个时间段（不勾=整片）") }}</el-checkbox>
          </label>
          <div v-if="useTime" class="ws-ctl trow">
            <el-input-number v-model="tStart" :min="0" :max="Math.max(0, duration - 0.5)" :step="1" :precision="1" size="small" :aria-label="$t(&quot;开始秒&quot;)" />
            <span class="tsep">{{ $t("至") }}</span>
            <el-input-number v-model="tEnd" :min="0" :max="duration || 0" :step="1" :precision="1" size="small" :aria-label="$t(&quot;结束秒&quot;)" />
            <span class="tsep">{{ $t("秒") }}</span>
          </div>
          <p v-if="useTime" class="vw-hint">{{ $t("例：片头 0–8 秒有一行标题字幕，只擦这段，后面的正片字幕保留。") }}</p>
        </div>
      </div>

      <div v-if="duration" class="ws-card vw-quote">
        <p><span>{{ $t("时长 ") }}{{ $t(duration.toFixed(1)) }}{{ $t(" 秒 → 计费 ") }}{{ $t(minutes) }}{{ $t(" 分钟") }}</span><b>{{ $t("预计 ¥") }}{{ $t(estCost) }}</b></p>
        <el-alert v-if="tooLong" type="error" :closable="false" show-icon
          :title="$t(`视频过长（${minutes} 分钟），单次最多 ${quota.max_minutes} 分钟，请先裁剪`)" />
      </div>
    </template>

    <el-progress v-if="busy && uploadPct > 0 && uploadPct < 100" :percentage="uploadPct" :stroke-width="6" :aria-label="$t(&quot;上传进度&quot;)" style="padding: 0 4px" />

    <template #action>
      <el-button type="primary" class="ws-run" :loading="busy" :disabled="!canStart" @click="onStart">
        <Eraser :size="18" style="margin-right:6px" />{{ $t(busy ? (stageText || '处理中…') : '开始去水印') }}
      </el-button>
      <div class="ws-run-meta">
        <span>{{ $t("余额 ") }}<b>¥{{ $t(Number((quota && quota.balance) || 0).toFixed(2)) }}</b> · ¥{{ $t(pricePerMin) }}{{ $t("/分钟，开始前确认扣费，失败自动退回") }}</span>
        <a @click="rechargeVisible = true">{{ $t("充值") }}</a>
      </div>
    </template>

    <template #canvas>
      <div class="ws-canvas-in">
        <div class="vw-stage-wrap">
          <!-- 框选舞台：首帧上拖框出水印位置 -->
          <div v-if="objUrl" class="stage" ref="stage" @mousedown="onDown">
            <video :src="objUrl" @loadedmetadata="onMeta" muted playsinline preload="metadata" />
            <div v-for="(r, i) in regions" :key="i" class="rg"
                 :style="{ left: pct(r[0]), top: pct(r[1]), width: pct(r[2]), height: pct(r[3]) }">
              <span class="rg-x" @mousedown.stop @click.stop="delRegion(i)">×</span>
            </div>
            <div v-if="box" class="rg drawing"
                 :style="{ left: box.x + 'px', top: box.y + 'px', width: box.w + 'px', height: box.h + 'px' }" />
            <p class="stage-tip">{{ $t("按住左键拖动框选水印位置（可框多个；不框则自动检测画面下方 30%）") }}</p>
          </div>

          <!-- 结果 -->
          <div v-if="busy" class="ws-working" role="status">
            <div class="ws-breath" aria-hidden="true" />
            <b>{{ $t(stageText || '处理中…') }}</b>
            <span>{{ $t("擦除通常需要几分钟，可以先离开本页，结果会保存在下方历史") }}</span>
          </div>
          <div v-else-if="job && job.status === 'success'" class="vw-result">
            <video :src="job.video_url" controls class="out" />
            <div class="ws-result-actions">
              <el-button type="primary" @click="() => window.open(job.video_url, '_blank')">
                <Download :size="16" style="margin-right:6px" />{{ $t("下载成片 ") }}</el-button>
              <span class="vw-hint">{{ $t("成片链接约 6 小时内有效，请及时保存。") }}</span>
            </div>
          </div>
          <div v-else-if="job && job.status === 'failed'" class="ws-working" role="alert">
            <b class="vw-err">{{ $t(job.error || '擦除失败，费用已退回') }}</b>
          </div>
          <HowToDemo v-if="!objUrl" :title="$t(&quot;如何使用视频去水印&quot;)" input="video" output="video"
            action-label="开始去水印" progress-label="去水印处理中" result-label="处理后的视频显示在这里"
            :steps="[
              { title: '选择源视频', desc: 'MP4 / MOV，支持直接拖入' },
              { title: '在画面上框出水印', desc: '可框多个区域，不框则自动检测下方 30%' },
              { title: '确认扣费开始擦除', desc: '按分钟计费，失败自动退回' }]" />
        </div>

        <div v-if="jobs.length" class="ws-history">
          <h3>{{ $t("最近任务") }}</h3>
          <div class="ws-history-list">
            <div v-for="j in jobs" :key="j.id" class="ws-history-item vw-hist-item">
              <b>{{ $t(j.filename) }}</b>
              <span><el-tag size="small" :type="statusTag(j.status)" effect="light">{{ $t(statusLabel(j.status)) }}</el-tag>¥{{ $t(j.cost.toFixed(2)) }}</span>
              <span class="vw-hist-ops">
                <el-button v-if="j.video_url" link size="small" @click="() => window.open(j.video_url, '_blank')">
                  <Download :size="14" /><span class="vw-dl-text">{{ $t("下载") }}</span>
                </el-button>
                <el-button link size="small" :aria-label="$t(&quot;删除&quot;)" @click="removeJob(j)"><Trash2 :size="13" /></el-button>
              </span>
            </div>
          </div>
        </div>
      </div>
    </template>
  </WsLayout>

  <RechargeDialog v-model="rechargeVisible" @paid="() => { loadQuota(); loadJobs() }" />
  </div>
</template>


<style scoped>
.vw { height: 100%; }
.vw .vw-hint { margin: 6px 0 0; font-size: var(--font-size-meta); line-height: 1.6; color: var(--color-text-tertiary); }
.vw .trow { justify-content: flex-start; }
.vw .tsep { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.vw .vw-quote { padding: 4px 16px; }
.vw .vw-quote p { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 52px; margin: 0;
  font-size: var(--font-size-body); color: var(--color-text-secondary); }
.vw .vw-quote b { color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.vw .picker { display: flex; flex-direction: column; align-items: center; gap: 5px; padding: 22px 16px; text-align: center; cursor: pointer;
  border: 1px dashed var(--dark-border-strong); border-radius: var(--radius-m); transition: border-color .15s, background .15s; }
.vw .picker:hover:not(.dis):not(.over) { border-color: rgba(199, 210, 254, .5); background: rgba(199, 210, 254, .05); }
.vw .picker.over { border-color: var(--color-cta-bg); border-style: solid; background: rgba(199, 210, 254, .08); }
.vw .picker.ready { border-style: solid; padding: 10px 14px; }
.vw .picker.dis { cursor: not-allowed; opacity: .6; }
.vw .pk-icon { width: 36px; height: 36px; border-radius: 10px; display: flex; align-items: center; justify-content: center; color: #fff;
  background: linear-gradient(135deg, #2563EB, #9333EA); }
.vw .pk-title { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-primary); }
.vw .pk-desc { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.vw .pk-name { font-size: var(--font-size-meta); color: var(--color-text-secondary); word-break: break-all; }
/* 画布内：框选舞台 + 结果 */
.vw .vw-stage-wrap { flex: 1; display: flex; flex-direction: column; gap: 16px; align-items: center; justify-content: center; padding: 24px; min-height: 0; }
.vw .stage { position: relative; user-select: none; cursor: crosshair; width: 100%; max-width: 880px; border-radius: var(--radius-m); overflow: hidden;
  border: 1px solid var(--dark-border-strong); background: #000; }
.vw .stage video { width: 100%; display: block; pointer-events: none; }
.vw .stage-tip { position: absolute; left: 0; right: 0; bottom: 0; margin: 0; padding: 6px 10px; font-size: 12px; color: rgba(255, 255, 255, .85);
  background: linear-gradient(transparent, rgba(0, 0, 0, .65)); pointer-events: none; }
.vw .rg { position: absolute; border: 2px solid #2563EB; background: rgba(37, 99, 235, .18); }
.vw .rg.drawing { border-style: dashed; }
.vw .rg-x { position: absolute; right: -9px; top: -9px; width: 18px; height: 18px; border-radius: 50%;
  background: #B53333; color: #fff; font-size: var(--font-size-meta); line-height: 18px; text-align: center; cursor: pointer; }
.vw .vw-result { width: 100%; max-width: 880px; display: flex; flex-direction: column; gap: 12px; }
.vw .vw-result .out { width: 100%; border-radius: var(--radius-m); background: #000; }
.vw .vw-err { color: var(--color-error-normal); font-size: var(--font-size-body); }
.vw .vw-hist-item { gap: 8px; }
.vw .vw-hist-ops { display: flex; align-items: center; justify-content: flex-end; gap: 2px; }
.vw .vw-dl-text { margin-left: 2px; }
</style>

