<script setup>
// 视频工具箱：IMS 智能生产的其余 8 项能力（横屏转竖屏 / 字幕提取 / 智能封面 / 绿幕抠像 /
// 美颜 / 摘要 / 声伴分离 / 语音降噪）。与「视频去水印」共用同一套后端任务链路，
// 只是 func 不同——去水印因为要框选水印位置，单独一页。
//
// ⚠️ 同样只有代理模式：IMS 额度来自平台采购的资源包（页面不出现任何 Key 概念）。
// 计费：视频类 1 元/分钟、音频类 0.5 元/分钟，均向上取整到分钟。
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Wrench, Upload, Download, Loader, Trash2,
  Smartphone, Type, Image as ImageIcon, Scissors, Sparkles, Film, Music, Volume2,
} from '../../icons/index.js'
import api, { apiErr } from '../../api'
import WalletBar from '../../components/WalletBar.vue'
import RechargeDialog from '../../components/RechargeDialog.vue'
import {useRoute,useRouter} from 'vue-router'
import {outputClient} from '../../creationClient'
import {useProcessing} from '../../creation/processing-ui.js'
import {processingWebAdapter} from '../../creation/processing-web.js'
import {executeMediaProcessing,pollProcessingTask} from '../../creation/processing.mjs'
import {extensionFromMime} from '../../creation/file-access.mjs'
import ProcessingPanel from '../../creation/ProcessingPanel.vue'
import OssImage from '../../shared/media/OssImage.vue'

const quota = ref(null)
const func = ref('h2v')
const file = ref(null)
const objUrl = ref('')
const duration = ref(0)
const uploadPct = ref(0)
const busy = ref(false)
const stageText = ref('')
const job = ref(null)
const jobs = ref([])
const walletBar = ref(null)
const rechargeVisible = ref(false)

// 功能专属参数
const coverGif = ref(false)          // 智能封面：出 GIF 还是静态图
const bgFile = ref(null)             // 绿幕抠像：背景图
const bgUrl = ref('')
const beauty = ref({ whitening: 50, smoothing: 50, slimming: 0 })

const toolbox = computed(() => (quota.value && quota.value.toolbox) || [])
const active = computed(() => toolbox.value.find((t) => t.key === func.value) || toolbox.value[0] || {})

// 功能卡片图标：按 key 固定映射，后端新增功能时这里补一个，缺失回落扳手
const FUNC_ICON = {
  h2v: Smartphone, caption: Type, cover: ImageIcon, matting: Scissors,
  beauty: Sparkles, clip: Film, demix: Music, denoise: Volume2,
}
const iconOf = (key) => FUNC_ICON[key] || Wrench

// 按「视频档 / 音频档」分组渲染：两档单价不同（1 元 vs 0.5 元/分钟），
// 分组比在每张卡上重复标价更清楚，也顺带把贵/便宜的功能分开了
const groups = computed(() => {
  const q = quota.value || {}
  return [
    { cat: 'video', title: '视频档', price: Number(q.price_per_minute || 1).toFixed(2),
      items: toolbox.value.filter((t) => t.cat !== 'audio') },
    { cat: 'audio', title: '音频档', price: Number(q.price_per_minute_audio || 0.5).toFixed(2),
      items: toolbox.value.filter((t) => t.cat === 'audio') },
  ].filter((g) => g.items.length)
})

function pickFunc(key) {
  if (busy.value) return
  func.value = key
}
const available = computed(() => !!(quota.value && quota.value.enabled))
// 不可用提示：普通用户只看到一句「暂时不可用」；服务端仅对管理员下发 admin_detail
// （里面才是 pip 安装、AccessKey 未配等排查步骤）。
const unavailableText = computed(() => {
  const q = quota.value || {}
  return [q.reason || '服务暂时不可用，请稍后再试或联系客服', q.admin_detail]
    .filter(Boolean).join('\n')
})
const isAudio = computed(() => active.value.cat === 'audio')
const perMin = computed(() => {
  const q = quota.value || {}
  return Number(isAudio.value ? (q.price_per_minute_audio || 0.5) : (q.price_per_minute || 1)).toFixed(2)
})
const minutes = computed(() => Math.max(1, Math.ceil((duration.value || 0) / 60 - 1e-9)))
const estCost = computed(() => (minutes.value * Number(perMin.value)).toFixed(2))
const tooLong = computed(() => quota.value && minutes.value > quota.value.max_minutes)
const canStart = computed(() => !processing.blocked.value && !busy.value && available.value && !!file.value && duration.value > 0 && !tooLong.value)

async function loadQuota() {
  try {
    quota.value = (await api.get('/api/video-watermark/quota')).data
    if (toolbox.value.length && !toolbox.value.find((t) => t.key === func.value)) func.value = toolbox.value[0].key
  } catch (_) {}
}
async function loadJobs() {
  try { jobs.value = (await api.get('/api/video-watermark/jobs', { params: { limit: 8 } })).data.rows || [] } catch (_) {}
}
onMounted(() => { loadQuota(); loadJobs() })
onBeforeUnmount(() => { if (objUrl.value) URL.revokeObjectURL(objUrl.value) })

const maxMb = computed(() => (quota.value && quota.value.max_mb) || 500)
const maxMinutes = computed(() => (quota.value && quota.value.max_minutes) || 30)
const processing=useProcessing({route:useRoute(),router:useRouter(),outputs:outputClient,adapter:processingWebAdapter(outputClient),tool:'media-tools',kind:'video',onReset:()=>{file.value=null;job.value=null;if(objUrl.value)URL.revokeObjectURL(objUrl.value);objUrl.value=''},onSource:async (data,source)=>{acceptMedia(new File([data.bytes],`作品-${source.output.outputRevisionId}.${data.extension||extensionFromMime(data.mime)}`,{type:data.mime}),true)}})

// 点选与拖入走同一个校验落库入口，避免拖进来的文件绕过大小/类型检查
function acceptMedia(f,fromProject=false) {
  if(processing.active.value&&!fromProject)return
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
  job.value = null
}

function acceptBg(f) {
  if (!f) return
  if (!/^image\//.test(f.type)) { ElMessage.error('背景图请选择图片文件'); return }
  if (bgUrl.value) URL.revokeObjectURL(bgUrl.value)
  bgFile.value = f
  bgUrl.value = URL.createObjectURL(f)
}

function openFile(accept, onPick) {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = accept
  input.onchange = () => onPick(input.files && input.files[0])
  input.click()
}
const pickMedia = () => openFile('video/mp4,video/quicktime', acceptMedia)
const pickBg = () => openFile('image/*', acceptBg)

// 拖放：投放区长得像能拖，就必须真的能拖，否则是在骗用户
const dragOver = ref(false)
const dragOverBg = ref(false)
function onDrop(e, onPick, flag) {
  flag.value = false
  onPick(e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0])
}
function onMeta(e) { duration.value = e.target.duration || 0 }

function putToOss(putUrl, buf) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', putUrl)
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) uploadPct.value = Math.round((e.loaded / e.total) * 100)
    }
    xhr.onload = () => (xhr.status >= 200 && xhr.status < 300)
      ? (uploadPct.value = 100, resolve()) : reject(new Error(`上传失败（HTTP ${xhr.status}）`))
    xhr.onerror = () => reject(new Error('上传网络错误，请重试'))
    xhr.send(buf)
  })
}

// 功能专属参数 → IMS JobParams
function buildExtra() {
  if (func.value === 'cover') return { Model: coverGif.value ? 'gif' : '' }
  if (func.value === 'beauty') return { beauty_params: { ...beauty.value } }
  return {}
}

async function onStart() {
  if(processing.active.value)return startProject()
  if (!canStart.value) return
  const bal = Number((quota.value && quota.value.balance) || 0)
  if (bal < Number(estCost.value)) {
    try {
      await ElMessageBox.confirm(
        `本次需 <b>¥${estCost.value}</b>，当前余额 ¥${bal.toFixed(2)}。`, '余额不足',
        { dangerouslyUseHTMLString: true, confirmButtonText: '去充值', cancelButtonText: '取消', type: 'warning' })
    } catch (_) { return }
    rechargeVisible.value = true
    return
  }
  try {
    await ElMessageBox.confirm(
      `功能：<b>${active.value.label}</b><br/>` +
      `视频 ${duration.value.toFixed(1)} 秒 → 计费 <b>${minutes.value}</b> 分钟<br/>` +
      `预计扣费 <b>¥${estCost.value}</b>（¥${perMin.value}/分钟${isAudio.value ? '，音频档' : ''}）<br/>` +
      `<span style="color:#686b70;font-size:var(--font-size-meta)">失败自动全额退回余额</span>`,
      '确认扣费',
      { dangerouslyUseHTMLString: true, confirmButtonText: '确认并开始', cancelButtonText: '取消', type: 'warning' })
  } catch (_) { return }

  busy.value = true
  uploadPct.value = 0
  job.value = null
  try {
    stageText.value = '正在上传…'
    const { data: pre } = await api.post('/api/video-watermark/presign',
      { filename: file.value.name, size: file.value.size })
    await putToOss(pre.put_url, await file.value.arrayBuffer())

    // 绿幕背景图：走临时素材区拿直链，再作为 bgimage 传给 IMS
    const extra = buildExtra()
    if (func.value === 'matting' && bgFile.value) {
      const form = new FormData()
      form.append('file', bgFile.value)
      const up = await api.post('/api/video-rewrite/ephemeral-upload', form,
        { headers: { 'Content-Type': 'multipart/form-data' } })
      if (up.data && up.data.url) extra.bgimage = up.data.url
    }

    stageText.value = '正在提交任务…'
    await api.post(`/api/video-watermark/jobs/${pre.id}/start`,
      { mode: func.value, regions: [], extra, note: file.value.name })

    stageText.value = '云端处理中，请稍候…'
    await poll(pre.id)
  } catch (e) {
    if (e && e.response && e.response.status === 402) {
      ElMessage.error('余额不足，请充值后重试'); rechargeVisible.value = true
    } else ElMessage.error(apiErr(e, '处理失败'))
  } finally {
    busy.value = false
    stageText.value = ''
    if (walletBar.value) walletBar.value.refresh()
    loadQuota(); loadJobs()
  }
}

async function startProject(){
 if(!canStart.value)return
 if(!['video','image','audio'].includes(active.value.out)||coverGif.value||bgFile.value){ElMessage.warning('项目接力支持单个视频、静态封面或音频结果；字幕、GIF 和额外背景图请先在原工具独立保存。');return}
 const options={mode:func.value,extra:buildExtra(),name:file.value.name,label:active.value.label,duration:duration.value,minutes:minutes.value,amount:Number(estCost.value),perMin:perMin.value,balance:Number(quota.value?.balance||0)}
 busy.value=true
 try{await processing.start({mode:'official',model:'ims-'+options.mode,options,outputKind:active.value.out},async frozen=>{
  const o=frozen.options;if(o.balance<o.amount){rechargeVisible.value=true;throw Error('余额不足，请充值后重试')}
  await ElMessageBox.confirm(`功能：${o.label}\n视频 ${o.duration.toFixed(1)} 秒 → 计费 ${o.minutes} 分钟\n预计扣费 ¥${o.amount.toFixed(2)}（¥${o.perMin}/分钟）\n失败按原任务退费规则处理。`,'确认扣费',{type:'warning',confirmButtonText:'确认并开始',cancelButtonText:'取消'})
  return {amount:o.amount}
 },async (hooks,execution,data)=>{
  const input=new File([data.bytes],execution.options.name,{type:data.mime})
  return executeMediaProcessing({hooks,execution,capabilities:{presign:async()=>{hooks.assertExecution();return (await api.post('/api/video-watermark/presign',{filename:input.name,size:input.size})).data},upload:pre=>putToOss(pre.put_url,input),start:(id,o)=>api.post(`/api/video-watermark/jobs/${id}/start`,{mode:o.mode,regions:[],extra:o.extra,note:o.name}),poll:id=>pollProcessingTask(async()=>{const value=(await api.get(`/api/video-watermark/jobs/${id}`)).data;return value},hooks.assertExecution)}})
 })}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message||'处理未完成，请核实原记录')}finally{busy.value=false;walletBar.value?.refresh();loadQuota();loadJobs()}
}

async function poll(id) {
  const deadline = Date.now() + 35 * 60 * 1000
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 5000))
    let d
    try { d = (await api.get(`/api/video-watermark/jobs/${id}`)).data } catch (_) { continue }
    if (d.status === 'success') { job.value = d; ElMessage.success(`已完成（扣费 ¥${d.cost.toFixed(2)}）`); return }
    if (d.status === 'failed') { ElMessage.error(d.error || '处理失败，费用已退回'); job.value = d; return }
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
  <div class="mt">
    <div class="head">
      <div class="h-icon"><Wrench :size="32" weight="fill" /></div>
      <div>
        <h2 class="h-title">{{ $t("视频工具箱") }}</h2>
        <p class="h-sub">{{ $t("横屏转竖屏、字幕提取、智能封面、绿幕抠像、美颜、摘要、声伴分离、语音降噪。视频类 ") }}{{ $t((quota && quota.price_per_minute) || 1) }}{{ $t(" 元/分钟，音频类 ") }}{{ $t((quota && quota.price_per_minute_audio) || 0.5) }}{{ $t(" 元/分钟") }}</p>
      </div>
    </div>

    <WalletBar ref="walletBar" />
    <ProcessingPanel :flow="processing" />

    <el-alert v-if="quota && !available" type="warning" :closable="false" show-icon
      :title="$t(&quot;视频工具箱暂不可用&quot;)" :description="unavailableText" style="margin-bottom:16px" />

    <div class="body">
      <div class="left card">
        <div class="field">
          <label>{{ $t("功能") }}</label>
          <div v-for="g in groups" :key="g.cat" class="fg">
            <div class="fg-head">
              <span class="fg-title">{{ $t(g.title) }}</span>
              <span class="fg-price">¥{{ $t(g.price) }}{{ $t("/分钟") }}</span>
            </div>
            <div class="fg-grid">
              <button v-for="t in g.items" :key="t.key" type="button" class="fc"
                :class="{ on: t.key === func, dis: busy }" :disabled="busy"
                :aria-pressed="t.key === func" @click="pickFunc(t.key)">
                <span class="fc-ico"><component :is="iconOf(t.key)" :size="14" /></span>
                <span class="fc-body">
                  <span class="fc-name">{{ $t(t.label) }}</span>
                  <span class="fc-desc">{{ $t(t.desc) }}</span>
                </span>
              </button>
            </div>
          </div>
        </div>

        <div class="field">
          <label>{{ $t("源文件") }}</label>
          <!-- 投放区而不是一个小按钮：选文件是这一页的主动作，得有和功能卡对等的分量 -->
          <div class="picker" :class="{ ready: !!objUrl, over: dragOver, dis: busy }"
            @click="busy || pickMedia()"
            @dragover.prevent="dragOver = !busy"
            @dragleave.prevent="dragOver = false"
            @drop.prevent="busy || onDrop($event, acceptMedia, dragOver)">
            <template v-if="!objUrl">
              <span class="pk-icon"><Upload :size="18" /></span>
              <span class="pk-title">{{ $t("点击选择视频，或把文件拖到这里") }}</span>
              <span class="pk-desc">{{ $t("MP4 / MOV，不超过 ") }}{{ $t(maxMb) }}{{ $t("MB，单次最长 ") }}{{ $t(maxMinutes) }}{{ $t(" 分钟") }}</span>
            </template>
            <template v-else>
              <video :src="objUrl" @loadedmetadata="onMeta" class="prev" muted preload="metadata" />
              <span class="pk-name">{{ file.name }}{{ $t("（点击可重选）") }}</span>
            </template>
          </div>
        </div>

        <!-- 智能封面 -->
        <div v-if="func === 'cover'" class="field">
          <label>{{ $t("封面类型") }}</label>
          <el-radio-group v-model="coverGif" :disabled="busy">
            <el-radio-button :value="false">{{ $t("静态图") }}</el-radio-button>
            <el-radio-button :value="true">{{ $t("GIF 动图") }}</el-radio-button>
          </el-radio-group>
        </div>

        <!-- 绿幕抠像 -->
        <div v-if="func === 'matting'" class="field">
          <label>{{ $t("背景图（可选，不传则输出透明/纯色）") }}</label>
          <div class="picker sm" :class="{ ready: !!bgUrl, over: dragOverBg, dis: busy }"
            @click="busy || pickBg()"
            @dragover.prevent="dragOverBg = !busy"
            @dragleave.prevent="dragOverBg = false"
            @drop.prevent="busy || onDrop($event, acceptBg, dragOverBg)">
            <template v-if="!bgUrl">
              <span class="pk-icon"><ImageIcon :size="16" /></span>
              <span class="pk-title">{{ $t("点击选择背景图，或拖到这里") }}</span>
            </template>
            <template v-else>
              <OssImage :src="bgUrl" class="bg-prev" />
              <span class="pk-name">{{ bgFile.name }}{{ $t("（点击可重选）") }}</span>
            </template>
          </div>
          <div class="hint">{{ $t("仅对") }}<b>{{ $t("绿幕拍摄") }}</b>{{ $t("的素材有效；普通背景的视频抠不出来。") }}</div>
        </div>

        <!-- 美颜 -->
        <template v-if="func === 'beauty'">
          <div class="field"><label>{{ $t("美白 ") }}{{ $t(beauty.whitening) }}</label>
            <el-slider v-model="beauty.whitening" :min="0" :max="100" :disabled="busy" /></div>
          <div class="field"><label>{{ $t("磨皮 ") }}{{ $t(beauty.smoothing) }}</label>
            <el-slider v-model="beauty.smoothing" :min="0" :max="100" :disabled="busy" /></div>
          <div class="field"><label>{{ $t("瘦脸 ") }}{{ $t(beauty.slimming) }}</label>
            <el-slider v-model="beauty.slimming" :min="0" :max="100" :disabled="busy" /></div>
        </template>

        <div v-if="duration" class="quote">
          <span>{{ $t("时长 ") }}{{ $t(duration.toFixed(1)) }}{{ $t(" 秒 → 计费 ") }}{{ $t(minutes) }}{{ $t(" 分钟") }}</span>
          <b>{{ $t("预计 ¥") }}{{ $t(estCost) }}</b>
        </div>
        <el-alert v-if="tooLong" type="error" :closable="false" show-icon style="margin-bottom:12px"
          :title="`视频过长（${minutes} 分钟），单次最多 ${quota.max_minutes} 分钟`" />

        <el-progress v-if="busy && uploadPct > 0 && uploadPct < 100" :percentage="uploadPct" :stroke-width="6" />
        <el-button type="primary" class="run" :loading="busy" :disabled="!canStart" @click="onStart">
          <Wrench :size="16" style="margin-right:6px" />
          {{ $t(busy ? (stageText || '处理中…') : '开始处理') }}
        </el-button>
      </div>

      <div class="right">
        <div class="card res">
          <div class="card-title">{{ $t("处理结果") }}</div>
          <div v-if="busy" class="ph"><Loader :size="18" class="spin" /> {{ $t(stageText || '处理中…') }}</div>
          <template v-else-if="job && job.status === 'success'">
            <video v-if="active.out === 'video'" :src="job.video_url" controls class="out" />
            <audio v-else-if="active.out === 'audio'" :src="job.video_url" controls class="out" />
            <OssImage v-else-if="active.out === 'image'" :src="job.video_url" class="out" />
            <a :href="job.video_url" target="_blank" class="dl-btn">
              <Download :size="15" style="margin-right:6px" />{{ $t("下载产物 ") }}</a>
            <div class="hint">{{ $t("产物链接约 6 小时内有效，请及时保存。") }}</div>
          </template>
          <div v-else-if="job && job.status === 'failed'" class="err">{{ $t(job.error || '处理失败，费用已退回') }}</div>
          <div v-else class="ph muted">{{ $t("选功能、传文件，点「开始处理」") }}</div>
        </div>

        <div v-if="jobs.length" class="card hist">
          <div class="card-title">{{ $t("最近任务") }}</div>
          <div v-for="j in jobs" :key="j.id" class="row">
            <span class="r-name">{{ $t(j.filename) }}</span>
            <span class="r-mode">{{ $t(j.mode_label) }}</span>
            <el-tag size="small" :type="statusTag(j.status)" effect="light">{{ $t(statusLabel(j.status)) }}</el-tag>
            <span class="r-cost">¥{{ $t(j.cost.toFixed(2)) }}</span>
            <a v-if="j.video_url" :href="j.video_url" target="_blank" class="r-dl">{{ $t("下载") }}</a>
            <el-button text size="small" @click="removeJob(j)"><Trash2 :size="13" /></el-button>
          </div>
        </div>
      </div>
    </div>

    <RechargeDialog v-model="rechargeVisible" @paid="() => { walletBar && walletBar.refresh(); loadQuota() }" />
  </div>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center;
  justify-content: center; color: #fff; background: var(--color-category-video);  }
.h-title { font-size: var(--font-size-page-title); font-weight: 700; margin: 0; }
.h-sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin: 2px 0 0; }
.body { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 20px; }
@media (max-width: 980px) { .body { grid-template-columns: 1fr; } }
.card { border: 1px solid var(--color-border, #E5E7EB); border-radius: 12px; padding: 20px; background: #fff; }
.field { margin-bottom: 16px; }
.field > label { display: block; font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 6px; }
.hint { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 6px; line-height: 1.6; }

/* ---- 功能选择：分组卡片网格（替代原来的 el-select 下拉） ---- */
/* 功能卡整体收紧一档：原来 8 张卡各带两行说明，视觉重量压过了下面的「源文件 / 背景图」，
   一眼看过去像是整页只有选功能这一件事。缩小内距、图标与字号后，选功能与传文件的比重才平衡。 */
.fg + .fg { margin-top: 12px; }
.fg-head { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.fg-title { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-secondary); }
.fg-price { font-size: var(--font-size-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.fg-head::after { content: ''; flex: 1; height: 1px; background: var(--color-border-secondary, #f0f0f0); }
.fg-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
@media (max-width: 560px) { .fg-grid { grid-template-columns: 1fr; } }

.fc { display: flex; align-items: flex-start; gap: 8px; width: 100%; padding: 8px 9px; text-align: left;
  font: inherit; cursor: pointer; background: #fff; border: 1px solid var(--color-border, #E5E7EB);
  border-radius: 9px; transition: border-color .15s, box-shadow .15s, background .15s; }
.fc:hover:not(.dis) { border-color: var(--color-primary, #2563EB); background: var(--color-fill-primary, #f7f8fb); }
.fc.on { border-color: var(--color-primary, #2563EB); background: #fff;
  box-shadow: 0 0 0 1px var(--color-primary, #2563EB) inset, 0 2px 8px rgba(37, 99, 235, .10); }
.fc.dis { cursor: not-allowed; opacity: .55; }

.fc-ico { flex: none; width: 25px; height: 25px; border-radius: 7px; display: flex; align-items: center;
  justify-content: center; color: var(--color-text-tertiary); background: var(--color-fill-primary, #f7f8fb); }
.fc.on .fc-ico { color: #fff; background: var(--grad-primary, var(--color-primary, #2563EB)); }

/* min-width:0 才能让下面的 -webkit-line-clamp 在 grid 子项里正常收窄 */
.fc-body { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.fc-name { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-primary); line-height: 1.3; }
.fc.on .fc-name { color: var(--color-primary, #2563EB); }
.fc-desc { font-size: var(--font-size-meta); line-height: 1.45; color: var(--color-text-tertiary);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.fname { margin-left: 10px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }

/* 选文件投放区（与桌面端同一套观感）：原来只是个小 el-button，在一排功能卡下面完全被压住，
   而「传哪个文件」恰恰是这页的主动作。虚线框 + 渐变图标块把它的分量提回来，
   顺带支持拖放 —— 长得像投放区就得真能拖。 */
.picker { display: flex; flex-direction: column; align-items: center; gap: 5px;
  padding: 22px 16px; text-align: center; cursor: pointer;
  border: 1px dashed var(--color-border, #E5E7EB); border-radius: 12px;
  transition: border-color .15s, background .15s; }
/* :not(.over) 不能省：拖文件经过时指针也在框内，:hover 会一并命中，
   若不排除掉，它的灰底会盖过拖入态的蓝底（两者选择器权重 hover 更高），拖拽反馈就消失了 */
.picker:hover:not(.dis):not(.over) { border-color: var(--color-primary, #2563EB);
  background: var(--color-fill-primary, #f7f8fb); }
.picker.over { border-color: var(--color-primary, #2563EB); border-style: solid;
  background: #eff6ff; }
.picker.ready { border-style: solid; padding: 12px; }
.picker.dis { cursor: not-allowed; opacity: .6; }
.picker.sm { padding: 14px 16px; }
.pk-icon { width: 36px; height: 36px; border-radius: 10px; display: flex; align-items: center;
  justify-content: center; color: #fff;
  background: var(--grad-primary, var(--color-primary, #2563EB)); box-shadow: var(--grad-shadow); }
.picker.sm .pk-icon { width: 30px; height: 30px; border-radius: 8px; }
.pk-title { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-primary); }
.pk-desc { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.pk-name { font-size: var(--font-size-meta); color: var(--color-text-tertiary); word-break: break-all; }

.prev { width: 100%; border-radius: 8px; max-height: 180px; background: #000; }
.bg-prev { display: block; max-width: 100%; max-height: 110px; border-radius: 8px;
  border: 1px solid var(--color-border); }
.quote { display: flex; align-items: center; justify-content: space-between; padding: 10px 12px; margin-bottom: 12px;
  border-radius: 8px; background: var(--color-fill-primary, #f7f8fb); font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.quote b { color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.run { width: 100%; margin-top: 8px; }
.card-title { font-size: var(--font-size-card-title); font-weight: 600; margin-bottom: 14px; }
.res { min-height: 220px; }
.ph { display: flex; align-items: center; justify-content: center; gap: 8px; min-height: 170px; color: var(--color-text-secondary); }
.ph.muted { color: var(--color-text-tertiary); }
.spin { animation: mt-spin .9s linear infinite; }
@keyframes mt-spin { to { transform: rotate(360deg); } }
.out { width: 100%; border-radius: 8px; margin-bottom: 10px; }
.dl-btn { display: flex; align-items: center; justify-content: center; padding: 9px 0; border-radius: 8px;
  border: 1px solid var(--color-border); font-size: var(--font-size-body); color: var(--color-text-primary); text-decoration: none; }
.dl-btn:hover { border-color: var(--color-primary, #2563EB); color: var(--color-primary, #2563EB); }
.err { color: var(--color-error, #B53333); font-size: var(--font-size-meta); }
.hist { margin-top: 16px; }
.row { display: flex; align-items: center; gap: 8px; padding: 8px 0; font-size: var(--font-size-meta);
  border-top: 1px solid var(--color-border-secondary, #f0f0f0); }
.row:first-of-type { border-top: none; }
.r-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.r-mode { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.r-cost { color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.r-dl { color: var(--color-info-normal, #2C84DB); }
</style>
