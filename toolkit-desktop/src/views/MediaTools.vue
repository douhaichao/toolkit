<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("视频工具箱") }}</h2>
        <p class="subtitle">{{ $t("横屏转竖屏、字幕提取、智能封面、绿幕抠像、美颜、摘要、声伴分离、语音降噪。视频类") }} {{ vPrice }} {{ $t("元/分钟，音频类") }} {{ aPrice }} {{ $t("元/分钟，均向上取整到分钟。") }}</p>
      </div>
    </header>
    <ProcessingPanel :flow="processing" />

    <el-alert v-if="quota && !available" type="warning" :closable="false" show-icon
      :title="$t(&quot;视频工具箱暂不可用&quot;)" :description="$t(unavailableText)"
      style="margin-bottom:16px" />

    <el-alert type="info" :closable="false" show-icon style="margin-bottom:16px"
      :title="$t(&quot;本功能仅平台代理模式&quot;)"
      :description="$t(&quot;由平台统一调用云端媒体处理服务，不使用你自己的 Key——即使已在「模型设置」填了百炼 Key 也不影响这里，费用一律从账户余额按分钟扣。&quot;)" />

    <el-card class="form-card" shadow="never">
      <div class="lbl"><Wrench :size="20" /><span>{{ $t("功能") }}</span></div>
      <!-- 平铺成卡片而不是下拉：八个功能各自的适用场景差别很大，藏进下拉里得逐个点开才知道
           是干嘛的。与网页端同一套结构与样式。按视频档/音频档分组——两档单价不同。 -->
      <div v-for="g in groups" :key="g.cat" class="fg">
        <div class="fg-head">
          <span class="fg-title">{{ g.title }}</span>
          <span class="fg-price">¥{{ g.price }}{{ $t("/分钟") }}</span>
        </div>
        <div class="fg-grid">
          <button v-for="t in g.items" :key="t.key" type="button" class="fc"
            :class="{ on: t.key === func, dis: busy }" :disabled="busy"
            :aria-pressed="t.key === func" @click="pickFunc(t.key)">
            <span class="fc-ico"><component :is="iconOf(t.key)" :size="20" /></span>
            <span class="fc-body">
              <span class="fc-name">{{ $t(t.label) }}</span>
              <span class="fc-desc">{{ $t(t.desc) }}</span>
            </span>
          </button>
        </div>
      </div>
      <div class="tip-wm">
        {{ $t("找") }}<b>{{ $t("去水印") }}</b>{{ $t("？它在「AI 创作 → 视频去水印」——需要在画面上框选水印位置，\r\n        交互不一样，所以没并进这里。") }}
      </div>

      <div class="picker mt" :class="{ ready: !!srcUrl }" @click="pick">
        <template v-if="!srcUrl">
          <div class="pk-icon"><Wrench :size="20" /></div>
          <div class="pk-title">{{ $t("点击选择视频") }}</div>
          <div class="pk-desc">{{ $t("MP4 / MOV，不超过") }} {{ maxMb }}{{ $t("MB，单次最长") }} {{ maxMinutes }} {{ $t("分钟") }}</div>
        </template>
        <template v-else>
          <video :src="srcUrl" @loadedmetadata="onMeta" class="prev" muted preload="metadata" />
          <div class="pk-name">{{ srcName }}{{ $t("（点击可重选）") }}</div>
        </template>
      </div>

      <template v-if="func === 'cover'">
        <div class="lbl mt"><Image :size="20" /><span>{{ $t("封面类型") }}</span></div>
        <el-radio-group v-model="coverGif" :disabled="busy">
          <el-radio-button :value="false">{{ $t("静态图") }}</el-radio-button>
          <el-radio-button :value="true">{{ $t("GIF 动图") }}</el-radio-button>
        </el-radio-group>
      </template>

      <template v-if="func === 'matting'">
        <div class="lbl mt"><Image :size="20" /><span>{{ $t("背景图（可选）") }}</span></div>
        <el-button :disabled="busy" @click="pickBg">
          <template #icon><Upload :size="20" /></template>{{ bgPath ? $t("重新选择") : $t("选择背景图") }}
        </el-button>
        <span v-if="bgPath" class="fname">{{ bgName }}</span>
        <div class="hint">{{ $t("仅对") }}<b>{{ $t("绿幕拍摄") }}</b>{{ $t("的素材有效；普通背景的视频抠不出来。") }}</div>
      </template>

      <template v-if="func === 'beauty'">
        <div class="lbl mt"><Sparkles :size="20" /><span>{{ $t("美白") }} {{ beauty.whitening }}</span></div>
        <el-slider v-model="beauty.whitening" :min="0" :max="100" :disabled="busy" />
        <div class="lbl mt"><Sparkles :size="20" /><span>{{ $t("磨皮") }} {{ beauty.smoothing }}</span></div>
        <el-slider v-model="beauty.smoothing" :min="0" :max="100" :disabled="busy" />
        <div class="lbl mt"><Sparkles :size="20" /><span>{{ $t("瘦脸") }} {{ beauty.slimming }}</span></div>
        <el-slider v-model="beauty.slimming" :min="0" :max="100" :disabled="busy" />
      </template>

      <div v-if="duration" class="quote">
        <span>{{ $t("时长") }} {{ duration.toFixed(1) }} {{ $t("秒 → 计费") }} {{ minutes }} {{ $t("分钟") }}</span>
        <b>{{ $t("预计 ¥") }}{{ estCost }}</b>
      </div>
      <el-alert v-if="tooLong" type="error" :closable="false" show-icon style="margin-bottom:12px"
        :title="$t(&quot;视频过长（{p0} 分钟），单次最多 {p1} 分钟&quot;, { p0: minutes, p1: maxMinutes })" />

      <el-progress v-if="busy && uploadPct > 0 && uploadPct < 100" :percentage="uploadPct" :stroke-width="6" />
      <div class="actions">
        <el-button type="primary" size="large" :loading="busy" :disabled="!canStart" @click="start">
          <template #icon><Wrench :size="20" /></template>
          {{ busy ? (stageText || $t("处理中…")) : $t("开始处理") }}
        </el-button>
      </div>
    </el-card>

    <el-card v-if="busy || job || error" class="res" shadow="never">
      <div v-if="busy" class="doing"><Loader :size="20" class="spin" /><span>{{ stageText || $t("处理中…") }}</span></div>
      <template v-else-if="job && job.status === 'success'">
        <video v-if="active.out === 'video'" :src="job.video_url" controls class="out" />
        <audio v-else-if="active.out === 'audio'" :src="job.video_url" controls class="out" />
        <OssImage v-else-if="active.out === 'image'" :src="job.video_url" class="out" />
        <div class="res-b">
          <span class="meta">{{ $t("扣费 ¥") }}{{ job.cost.toFixed(2) }} · {{ job.minutes }} {{ $t("分钟 ·") }} {{ $t(job.mode_label) }}</span>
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
        <span class="r-mode">{{ $t(j.mode_label) }}</span>
        <el-tag size="small" :type="statusTag(j.status)" effect="light">{{ statusLabel(j.status) }}</el-tag>
        <span class="r-cost">¥{{ j.cost.toFixed(2) }}</span>
        <el-button v-if="j.video_url" text size="small" @click="save(j)">{{ $t("保存") }}</el-button>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

// 视频工具箱（桌面端）：与网页端同一套后端 /api/video-watermark/*，只是 func 不同。
// ⚠️ 仅代理模式、无 CYOK（IMS 额度来自平台采购的资源包）。
import { ref, computed, onMounted } from 'vue'
import { open } from '@tauri-apps/plugin-dialog'
import { convertFileSrc } from '@tauri-apps/api/core'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { Wrench, Loader, Download, History, Upload, Image, Sparkles,
  Smartphone, Type, Image as ImageIcon, Scissors, Film, Music, Volume2 } from '../icons/index.js'
import { api, putFileToUrl, statFile, downloadAbsoluteToFile, pickerDir, uploadLocalFile } from '../api'
import {useRoute,useRouter} from 'vue-router'
import {outputClient} from '../creationClient'
import {useProcessing} from '../../../toolkit-web/web/src/creation/processing-ui.js'
import {executeMediaProcessing,pollProcessingTask} from '../../../toolkit-web/web/src/creation/processing.mjs'
import ProcessingPanel from '../../../toolkit-web/web/src/creation/ProcessingPanel.vue'
import OssImage from '../../../shared/media/OssImage.vue'
import {processingDesktopAdapter,processingLocalSource} from '../creation/processing-desktop.js'

const quota = ref(null)
const func = ref('h2v')
const srcPath = ref(''); const srcName = ref(''); const srcUrl = ref(''); const srcSize = ref(0)
const duration = ref(0)
const busy = ref(false); const stageText = ref(''); const uploadPct = ref(0)
const job = ref(null); const jobs = ref([]); const error = ref('')

const coverGif = ref(false)
const bgPath = ref(''); const bgName = ref('')
const beauty = ref({ whitening: 50, smoothing: 50, slimming: 0 })

const toolbox = computed(() => (quota.value && quota.value.toolbox) || [])
const active = computed(() => toolbox.value.find((t) => t.key === func.value) || toolbox.value[0] || {})

// 功能卡图标：按 key 固定映射（与网页端同一份），后端新增功能时这里补一个，缺失回落扳手
const FUNC_ICON = {
  h2v: Smartphone, caption: Type, cover: ImageIcon, matting: Scissors,
  beauty: Sparkles, clip: Film, demix: Music, denoise: Volume2,
}
const iconOf = (key) => FUNC_ICON[key] || Wrench

// 按「视频档 / 音频档」分组：两档单价不同（1 元 vs 0.5 元/分钟），
// 分组比在每张卡上重复标价更清楚，也顺带把贵/便宜的功能分开了
const groups = computed(() => {
  const q = quota.value || {}
  return [
    { cat: 'video', title: translate("视频档"), price: Number(q.price_per_minute || 1).toFixed(2),
      items: toolbox.value.filter((t) => t.cat !== 'audio') },
    { cat: 'audio', title: translate("音频档"), price: Number(q.price_per_minute_audio || 0.5).toFixed(2),
      items: toolbox.value.filter((t) => t.cat === 'audio') },
  ].filter((g) => g.items.length)
})

function pickFunc(key) {
  if (busy.value) return
  func.value = key
}
const available = computed(() => !!(quota.value && quota.value.enabled))
// 不可用提示：普通用户只看到一句「暂时不可用」；服务端仅对管理员下发 admin_detail
// （里面才是 pip 安装、AccessKey 未配等排查步骤），终端用户拿不到也不该看到。
const unavailableText = computed(() => {
  const q = quota.value || {}
  return [q.reason || translate("服务暂时不可用，请稍后再试或联系客服"), q.admin_detail]
    .filter(Boolean).join('\n')
})
const isAudio = computed(() => active.value.cat === 'audio')
const vPrice = computed(() => Number((quota.value && quota.value.price_per_minute) || 1).toFixed(2))
const aPrice = computed(() => Number((quota.value && quota.value.price_per_minute_audio) || 0.5).toFixed(2))
const perMin = computed(() => (isAudio.value ? aPrice.value : vPrice.value))
const maxMb = computed(() => (quota.value && quota.value.max_mb) || 500)
const maxMinutes = computed(() => (quota.value && quota.value.max_minutes) || 30)
const minutes = computed(() => Math.max(1, Math.ceil((duration.value || 0) / 60 - 1e-9)))
const estCost = computed(() => (minutes.value * Number(perMin.value)).toFixed(2))
const tooLong = computed(() => minutes.value > maxMinutes.value)
const canStart = computed(() => !processing.blocked.value && !busy.value && available.value && !!srcPath.value && duration.value > 0 && !tooLong.value)

const processing=useProcessing({route:useRoute(),router:useRouter(),outputs:outputClient,adapter:processingDesktopAdapter(outputClient),tool:'media-tools',kind:'video',onReset:()=>{srcPath.value='';srcName.value='';srcUrl.value='';job.value=null},onSource:async(data,source,guard)=>{const local=await processingLocalSource(data,source);guard();srcPath.value=local.path;srcName.value=local.name;srcSize.value=data.bytes.byteLength;srcUrl.value=convertFileSrc(local.path);duration.value=0}})

async function loadQuota() {
  try {
    quota.value = await api.get('/api/video-watermark/quota')
    if (toolbox.value.length && !toolbox.value.find((t) => t.key === func.value)) func.value = toolbox.value[0].key
  } catch (_) {}
}
async function loadJobs() {
  try { jobs.value = (await api.get('/api/video-watermark/jobs', { limit: 8 })).rows || [] } catch (_) {}
}
onMounted(() => { loadQuota(); loadJobs() })

async function pick() {
  if(processing.active.value)return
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
  duration.value = 0; job.value = null; error.value = ''
  if (srcSize.value > maxMb.value * 1024 * 1024) ElMessage.error(translate("文件超过 {p0}MB 上限", { p0: maxMb.value }))
}
async function pickBg() {
  let p
  try { p = await open({ multiple: false, filters: [{ name: translate("图片"), extensions: ['jpg', 'jpeg', 'png', 'webp'] }] }) }
  catch (_) { return }
  if (!p) return
  bgPath.value = p
  bgName.value = p.split(/[\\/]/).pop() || 'bg.png'
}
function onMeta(e) { duration.value = e.target.duration || 0 }

function buildExtra() {
  if (func.value === 'cover') return { Model: coverGif.value ? 'gif' : '' }
  if (func.value === 'beauty') return { beauty_params: { ...beauty.value } }
  return {}
}

async function start() {
  if(processing.active.value)return startProject()
  if (!canStart.value) return
  const bal = Number((quota.value && quota.value.balance) || 0)
  if (bal < Number(estCost.value)) {
    ElMessage.error(translate("余额不足：本次需 ¥{p0}，当前 ¥{p1}，请到网页端充值", { p0: estCost.value, p1: bal.toFixed(2) }))
    return
  }
  try {
    await ElMessageBox.confirm(
      translate("功能：{p0}\n视频 {p1} 秒 → 计费 {p2} 分钟\n", { p0: active.value.label, p1: duration.value.toFixed(1), p2: minutes.value }) +
      translate("预计扣费 ¥{p0}（¥{p1}/分钟{p2}）\n\n失败自动全额退回余额。", { p0: estCost.value, p1: perMin.value, p2: isAudio.value ? translate("，音频档") : '' }),
      translate("确认扣费"), { confirmButtonText: translate("确认并开始"), cancelButtonText: translate("取消"), type: 'warning' })
  } catch (_) { return }

  busy.value = true; uploadPct.value = 0; job.value = null; error.value = ''
  try {
    stageText.value = translate("正在上传…")
    const pre = await api.post('/api/video-watermark/presign', { filename: srcName.value, size: srcSize.value })
    await putFileToUrl(pre.put_url, srcPath.value)
    uploadPct.value = 100

    const extra = buildExtra()
    if (func.value === 'matting' && bgPath.value) {
      const up = await uploadLocalFile('/api/video-rewrite/ephemeral-upload', bgPath.value)
      if (up && up.url) extra.bgimage = up.url
    }

    stageText.value = translate("正在提交任务…")
    await api.post(`/api/video-watermark/jobs/${pre.id}/start`,
      { mode: func.value, regions: [], extra, note: srcName.value })

    stageText.value = translate("云端处理中，请稍候…")
    await poll(pre.id)
  } catch (e) {
    error.value = e.message || translate("处理失败")
  } finally {
    busy.value = false; stageText.value = ''
    loadQuota(); loadJobs()
  }
}

async function startProject(){
 if(!canStart.value)return
 if(!['video','image','audio'].includes(active.value.out)||coverGif.value||bgPath.value){ElMessage.warning(translate("项目接力支持单个视频、静态封面或音频结果；字幕、GIF 和额外背景图请先在原工具独立保存。"));return}
 const options={mode:func.value,extra:buildExtra(),name:srcName.value,label:active.value.label,duration:duration.value,minutes:minutes.value,amount:Number(estCost.value),perMin:perMin.value,balance:Number(quota.value?.balance||0)}
 busy.value=true
 try{await processing.start({mode:'official',model:'ims-'+options.mode,options,outputKind:active.value.out},async frozen=>{
  const o=frozen.options;if(o.balance<o.amount)throw Error(translate("余额不足，请到网页端充值"))
  await ElMessageBox.confirm(translate("功能：{p0}\n视频 {p1} 秒 → 计费 {p2} 分钟\n预计扣费 ¥{p3}（¥{p4}/分钟）\n失败按原任务退费规则处理。", { p0: o.label, p1: o.duration.toFixed(1), p2: o.minutes, p3: o.amount.toFixed(2), p4: o.perMin }),translate("确认扣费"),{type:'warning',confirmButtonText:translate("确认并开始"),cancelButtonText:translate("取消")})
  return {amount:o.amount}
 },async(hooks,execution,data)=>{
  const local=await processingLocalSource(data,processing.source.value);hooks.assertExecution()
  return executeMediaProcessing({hooks,execution,capabilities:{presign:()=>api.post('/api/video-watermark/presign',{filename:local.name,size:data.bytes.byteLength}),upload:pre=>putFileToUrl(pre.put_url,local.path),start:(id,o)=>api.post(`/api/video-watermark/jobs/${id}/start`,{mode:o.mode,regions:[],extra:o.extra,note:o.name}),poll:id=>pollProcessingTask(()=>api.get(`/api/video-watermark/jobs/${id}`),hooks.assertExecution)}})
 })}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message||translate("处理未完成，请核实原记录"))}finally{busy.value=false;loadQuota();loadJobs()}
}

async function poll(id) {
  const deadline = Date.now() + 35 * 60 * 1000
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 5000))
    let d
    try { d = await api.get(`/api/video-watermark/jobs/${id}`) } catch (_) { continue }
    if (d.status === 'success') { job.value = d; ElMessage.success(translate("已完成（扣费 ¥{p0}）", { p0: d.cost.toFixed(2) })); return }
    if (d.status === 'failed') { error.value = d.error || translate("处理失败，费用已退回"); return }
  }
  ElMessage.warning(translate("处理时间较长，请稍后在下方「最近任务」里查看"))
}

async function save(j) {
  const ext = { video: 'mp4', audio: 'wav', image: 'jpg', text: 'srt' }[active.value.out] || 'mp4'
  try {
    const base = (j.filename || 'media').replace(/\.[^.]+$/, '').slice(0, 20)
    const dest = await downloadAbsoluteToFile(j.video_url, `${base}-${j.mode_label}.${ext}`, 'output')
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
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 680px; line-height: 1.6; }
.form-card, .res { margin-bottom: var(--space-lg); }
.lbl { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-meta); margin-bottom: 10px; }
.lbl.mt { margin-top: var(--space-lg); }
.lbl :deep(svg) { color: var(--color-text-secondary); }
.wide { width: 100%; }
.hint { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 8px; line-height: 1.6; }
.tip-wm { margin: 10px 0 0; padding: 9px 12px; border-radius: var(--radius-m); font-size: var(--font-meta);
  line-height: 1.7; color: var(--color-text-secondary); background: var(--color-fill-primary);
  border-left: 3px solid var(--color-info-normal); }
.fname { margin-left: 10px; font-size: var(--font-meta); color: var(--color-text-tertiary); }

/* 功能卡：与网页端 web/src/views/ai/MediaTools.vue 保持同一套尺寸与状态样式 */
.fg + .fg { margin-top: 12px; }
.fg:first-of-type { margin-top: 10px; }
.fg-head { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.fg-title { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-secondary); }
.fg-price { font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.fg-head::after { content: ''; flex: 1; height: 1px; background: var(--color-border-primary); }
.fg-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
@media (max-width: 720px) { .fg-grid { grid-template-columns: 1fr; } }

.fc { display: flex; align-items: flex-start; gap: 8px; width: 100%; padding: 8px 9px; text-align: left;
  font: inherit; cursor: pointer; background: #fff; border: 1px solid var(--color-border-primary);
  border-radius: 9px; transition: border-color .15s, box-shadow .15s, background .15s; }
.fc:hover:not(.dis) { border-color: #2563eb; background: var(--color-fill-primary); }
.fc.on { border-color: #2563eb; background: #fff;
  box-shadow: 0 0 0 1px #2563eb inset, 0 2px 8px rgba(37, 99, 235, .10); }
.fc.dis { cursor: not-allowed; opacity: .55; }
.fc-ico { flex: none; width: 25px; height: 25px; border-radius: 7px; display: flex; align-items: center;
  justify-content: center; color: var(--color-text-tertiary); background: var(--color-fill-primary); }
.fc.on .fc-ico { color: #fff; background: var(--grad-primary); }
/* min-width:0 才能让下面的 line-clamp 在 grid 子项里正常收窄 */
.fc-body { min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.fc-name { font-size: var(--font-meta); font-weight: 600; line-height: 1.3; }
.fc.on .fc-name { color: #2563eb; }
.fc-desc { font-size: var(--font-body); line-height: 1.45; color: var(--color-text-tertiary);
  display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;  font-weight: 400;}

/* 选文件区：原来 52px 渐变大图标 + 超大内距，抢了功能卡的视觉重量，收到与卡片同一量级 */
.picker { border: 1px dashed var(--color-border-primary); border-radius: var(--radius-lg);
  padding: var(--space-lg) var(--space-md);
  text-align: center; cursor: pointer; display: flex; flex-direction: column; align-items: center; gap: 5px; }
.picker:hover { border-color: var(--color-text-brand); background: var(--color-fill-primary); }
.picker.ready { border-style: solid; padding: var(--space-md); }
.picker.mt { margin-top: var(--space-md); }
.pk-icon { width: 36px; height: 36px; border-radius: var(--radius-m); display: flex; align-items: center;
  justify-content: center; background: var(--grad-primary); color: #fff; box-shadow: var(--grad-shadow); }
.pk-title { font-size: var(--font-meta); font-weight: 600; }
.pk-desc { font-size: var(--font-body); color: var(--color-text-tertiary);  font-weight: 400;}
.pk-name { font-size: var(--font-meta); color: var(--color-text-tertiary); word-break: break-all; }
.prev { width: 100%; max-height: 200px; border-radius: var(--radius-m); background: #000; }
.quote { display: flex; align-items: center; justify-content: space-between; padding: 10px 12px;
  margin: var(--space-lg) 0 12px; border-radius: var(--radius-m); background: var(--color-fill-primary);
  font-size: var(--font-meta); color: var(--color-text-secondary); }
.quote b { color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.actions { display: flex; justify-content: flex-end; margin-top: var(--space-lg); }
.doing { display: flex; align-items: center; gap: 8px; font-size: var(--font-meta); color: var(--color-text-secondary); padding: var(--space-md); }
.doing :deep(svg) { color: var(--color-text-brand); }
.spin { animation: mt-spin .9s linear infinite; }
@keyframes mt-spin { to { transform: rotate(360deg); } }
.out { width: 100%; border-radius: var(--radius-m); margin-bottom: 10px; }
.res-b { display: flex; align-items: center; justify-content: space-between; }
.meta { font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.row { display: flex; align-items: center; gap: 8px; padding: 8px 0; font-size: var(--font-meta);
  border-top: 1px solid var(--color-border-primary); }
.r-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.r-mode { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.r-cost { color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
</style>
