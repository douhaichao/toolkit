<template>
  <div class="page">
    <header class="page-head">
      <div class="head-left">
        <div class="head-ic"><Clapperboard :size="22" /></div>
        <div>
          <h2 class="title">{{ $t("一键成片") }}</h2>
          <p class="subtitle">{{ $t("填选题 → AI 写脚本 → 逐镜头生成画面 → 自动配音字幕 → 本地拼接成片，解放双手。") }}</p>
        </div>
      </div>
      <span class="mode-tag" :class="mode">{{ $t(modeLabel) }}</span>
    </header>

    <!-- 流程指示 -->
    <div class="steps">
      <div v-for="(st, i) in stepDefs" :key="st.key" class="step" :class="{ active: stage >= i + 1, done: stage > i + 1 }">
        <div class="step-no"><component :is="st.icon" :size="20" /></div>
        <span>{{ $t(st.label) }}</span>
      </div>
    </div>

    <!-- 步骤 1：选题与脚本 -->
    <section class="card">
      <div class="card-title"><span class="idx">1</span> {{ $t("选题与脚本") }}</div>
      <el-input v-model="brief" type="textarea" :rows="3" :maxlength="600" show-word-limit
        :placeholder="$t(&quot;填写产品 / 卖点 / 选题，例如：新款便携榨汁杯，卖点是无线充电、一键清洗、颜值高，面向上班族。&quot;)" />
      <div class="row">
        <span class="lbl">{{ $t("目标时长") }}</span>
        <el-select v-model="durationHint" size="default" style="width: 160px">
          <el-option v-for="d in DURATIONS" :key="d" :label="$t(d)" :value="d" />
        </el-select>
        <el-button type="primary" :loading="busy.script" @click="onGenerateScript">
          <template #icon><Wand2 :size="20" /></template>
          {{ shots.length ? $t("重新生成脚本") : $t("AI 生成脚本") }}
        </el-button>
      </div>

      <template v-if="parsed">
        <div class="script-box">
          <div class="sb-head">
            <span>{{ $t("全文脚本 · 约") }} {{ parsed.totalSeconds || 0 }} {{ $t("秒 ·") }} {{ shots.length }} {{ $t("个镜头") }}</span>
          </div>
          <div class="sb-text">{{ parsed.fullScript }}</div>
        </div>
      </template>
    </section>

    <!-- 步骤 2：逐镜头生成画面 -->
    <section class="card" :class="{ disabled: !shots.length }">
      <div class="card-title">
        <span class="idx">2</span> {{ $t("逐镜头生成画面") }}
        <span class="hint">{{ $t("每个镜头 AI 生成一段画面（万相 · 无声短片），可逐条编辑提示词") }}</span>
      </div>

      <div v-if="shots.length" class="gen-bar">
        <span class="lbl">{{ $t("画面模型") }}</span>
        <el-select v-model="t2vModel" size="default" style="width: 220px">
          <el-option v-for="m in T2V_MODELS" :key="m.id" :label="genModelLabel(m)" :value="m.id" />
        </el-select>
        <span class="lbl">{{ $t("画幅") }}</span>
        <el-select v-model="t2vSize" size="default" style="width: 200px">
          <el-option v-for="s in GEN_VIDEO_SIZES" :key="s.value" :label="$t(s.label)" :value="s.value" />
        </el-select>
        <el-button type="primary" :loading="busy.clips" :disabled="!shots.length" @click="onGenerateClips">
          <template #icon><Film :size="20" /></template>
          {{ $t("生成全部画面（") }}{{ shots.length }} {{ $t("段）") }}
        </el-button>
      </div>

      <div v-if="shots.length" class="shots">
        <div v-for="s in shots" :key="s.index" class="shot">
          <div class="shot-no">{{ s.index }}</div>
          <div class="shot-main">
            <div class="shot-text">{{ s.text }}</div>
            <el-input v-model="s.prompt" type="textarea" :rows="2" size="small"
              :placeholder="$t(&quot;这一镜头的画面提示词（可编辑）&quot;)" />
          </div>
          <div class="shot-preview">
            <video v-if="s.clipUrl" :src="s.clipUrl" controls preload="metadata" class="clip" />
            <div v-else class="clip empty" :class="s.status">
              <Loader v-if="s.status === 'running'" :size="20" class="spin" />
              <AlertTriangle v-else-if="s.status === 'failed'" :size="20" />
              <ImageIcon v-else :size="20" />
              <span>{{ s.status === 'running' ? $t("生成中") : s.status === 'failed' ? $t("失败") : $t("待生成") }}</span>
            </div>
            <el-button link size="small" :loading="s.status === 'running'" @click="onGenerateOne(s)">
              {{ s.clipUrl ? $t("重生成") : $t("单独生成") }}
            </el-button>
          </div>
        </div>
      </div>
      <el-empty v-else :description="$t(&quot;先在上一步生成脚本&quot;)" :image-size="60" />
    </section>

    <!-- 步骤 3：配音与字幕 -->
    <section class="card" :class="{ disabled: !clipsReady }">
      <div class="card-title"><span class="idx">3</span> {{ $t("配音与字幕") }}</div>
      <div class="row">
        <span class="lbl">{{ $t("配音音色") }}</span>
        <el-select v-model="voice" size="default" style="width: 220px">
          <el-option v-for="v in VOICES" :key="v.value" :label="$t(v.label)" :value="v.value" />
        </el-select>
        <el-checkbox v-model="burnSub">{{ $t("烧录字幕（按分句时间轴）") }}</el-checkbox>
        <el-button type="primary" :loading="busy.voice" :disabled="!clipsReady" @click="onGenerateVoice">
          <template #icon><Mic :size="20" /></template>
          {{ $t("生成配音") }}
        </el-button>
      </div>
      <div class="voice-note">{{ $t("音色 id 为适配点：默认走百炼 CosyVoice 预置音色；如需你的专属音色，可在「音色库」复刻后填入。") }}</div>
      <div v-if="audioUrl" class="audio-done">
        <Captions :size="20" /> {{ $t("配音已生成，可试听：") }}
        <audio :src="audioUrl" controls class="audio" />
      </div>
    </section>

    <!-- 步骤 4：合成成片 -->
    <section class="card" :class="{ disabled: !audioUrl }">
      <div class="card-title"><span class="idx">4</span> {{ $t("合成成片") }}</div>

      <el-alert v-if="ffmpeg && !ffmpeg.available" type="warning" :closable="false" show-icon class="ff-alert">
        <template #title>{{ $t("需要本地 FFmpeg 才能拼接成片") }}</template>
        <div class="ff-body">
          <template v-if="ffmpeg.needUpdate">{{ $t("当前客户端版本不含本地合成能力，请更新到最新版后重试。") }}</template>
          <template v-else>
            {{ $t("未检测到 FFmpeg（成片拼接在你本机完成，需要它）。两种装法任选其一：") }}<br>
            {{ $t("① Windows 命令行执行") }} <code>winget install Gyan.FFmpeg</code>{{ $t("，最省事，装完自动进 PATH；") }}<br>
            {{ $t("② 点「下载 FFmpeg」打开构建下载页，选") }} <code>ffmpeg-master-latest-win64-gpl.zip</code> {{ $t("下载解压，\r\n            把解压出来的") }} <code>bin/ffmpeg.exe</code> {{ $t("加进系统 PATH，或直接在下方手填该 exe 完整路径。") }}<br>
            {{ $t("装好后点「重新检测」。") }}
          </template>
          <div class="ff-actions">
            <el-button size="small" type="primary" @click="openFfmpegDownload">
              <template #icon><ExternalLink :size="20" /></template>{{ $t("下载 FFmpeg") }}
            </el-button>
            <el-input v-model="ffmpegPathInput" size="small" style="width: 300px" :placeholder="$t(&quot;或手填 ffmpeg.exe 完整路径&quot;)" />
            <el-button size="small" @click="onSaveFfmpegPath">{{ $t("保存路径") }}</el-button>
            <el-button size="small" :loading="busy.probe" @click="probeFfmpeg">{{ $t("重新检测") }}</el-button>
          </div>
        </div>
      </el-alert>

      <div class="row">
        <el-button type="primary" size="large" :loading="busy.compose"
          :disabled="!audioUrl || !(ffmpeg && ffmpeg.available)" @click="onCompose">
          <template #icon><Scissors :size="20" /></template>
          {{ $t("拼接合成成片") }}
        </el-button>
        <span v-if="ffmpeg && ffmpeg.available" class="ff-ok"><Check :size="20" /> {{ $t("FFmpeg 就绪") }}</span>
      </div>

      <div v-if="finalPath" class="final">
        <video :src="finalSrc" controls class="final-video" />
        <div class="final-actions">
          <span class="final-path" :title="finalPath">{{ $t("已保存：") }}{{ finalPath }}</span>
          <el-button size="small" @click="onSaveAs">
            <template #icon><Download :size="20" /></template>{{ $t("另存为") }}
          </el-button>
          <el-button size="small" @click="onReveal">
            <template #icon><FolderOpen :size="20" /></template>{{ $t("打开所在文件夹") }}
          </el-button>
        </div>
      </div>
    </section>

    <!-- 进度浮条 -->
    <div v-if="progress" class="progress-bar">
      <Loader :size="20" class="spin" /><span>{{ $t(progress) }}</span>
    </div>
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { invoke, convertFileSrc } from '@tauri-apps/api/core'
import { join } from '@tauri-apps/api/path'
import { Clapperboard, Wand2, Film, Mic, Captions, Scissors, Loader, AlertTriangle,
  Image as ImageIcon, Check, Download, FolderOpen, ExternalLink } from '../icons/index.js'
import { getKeyMode, MODE_LABEL, isOfficialMode } from '../keyMode'
import { getFfmpegPath, setFfmpegPath } from '../config'
import { T2V_MODELS, GEN_VIDEO_SIZES, genModelLabel } from '../modelCatalog'
import { confirmGenCost } from '../cloudGen'
import { saveLocalFileAs, openExternal } from '../api'
import { generateScript, buildShots, genShotClip, synthVoiceover, buildSrt,
  resolveAutoDir, downloadTo } from '../autoProduce'
import { ffmpegProbe, ffmpegConcat, ffmpegCompose } from '../localFfmpeg'

const DURATIONS = ['15-30秒', '30-60秒', '60-90秒']
// 配音音色（适配点：百炼 CosyVoice 预置音色 id，以控制台文档为准；也可填音色库复刻的 voice_id）。
const VOICES = [
  { label: "龙小淳（女声 · 通用）", value: 'longxiaochun' },
  { label: "龙小夏（女声 · 亲和）", value: 'longxiaoxia' },
  { label: "龙城（男声 · 沉稳）", value: 'longcheng' },
  { label: "龙婉（女声 · 温柔）", value: 'longwan' },
]

const stepDefs = [
  { key: 'script', label: "脚本", icon: Wand2 },
  { key: 'clips', label: "画面", icon: Film },
  { key: 'voice', label: "配音字幕", icon: Mic },
  { key: 'final', label: "成片", icon: Scissors },
]

const mode = ref(getKeyMode())
const modeLabel = computed(() => MODE_LABEL[mode.value] || '')

const brief = ref('')
const durationHint = ref('30-60秒')
const parsed = ref(null)
const shots = ref([])

const t2vModel = ref(T2V_MODELS[1]?.id || T2V_MODELS[0]?.id || 'wanx2.1-t2v-turbo')
const t2vSize = ref(GEN_VIDEO_SIZES[0]?.value || '720*1280')

const voice = ref(VOICES[0].value)
const burnSub = ref(true)
const audioUrl = ref('')

const ffmpeg = ref(null)
const ffmpegPathInput = ref(getFfmpegPath())
const finalPath = ref('')

const busy = ref({ script: false, clips: false, voice: false, compose: false, probe: false })
const progress = ref('')

const clipsReady = computed(() => shots.value.length > 0 && shots.value.every((s) => s.clipUrl))
const finalSrc = computed(() => (finalPath.value ? convertFileSrc(finalPath.value) : ''))
const stage = computed(() => {
  if (finalPath.value) return 4
  if (audioUrl.value) return 4
  if (clipsReady.value) return 3
  if (shots.value.length) return 2
  return 1
})

function setProgress(m) { progress.value = m || '' }

async function onGenerateScript() {
  if (busy.value.script) return
  busy.value.script = true
  try {
    const res = await generateScript({ brief: brief.value, durationHint: durationHint.value, onProgress: setProgress })
    parsed.value = res
    shots.value = buildShots(res)
    audioUrl.value = ''
    finalPath.value = ''
    ElMessage.success(translate("脚本已生成：约 {p0} 秒 · {p1} 个镜头", { p0: res.totalSeconds || 0, p1: shots.value.length }))
  } catch (e) {
    ElMessage.error(e.message || String(e))
  } finally {
    busy.value.script = false
    setProgress('')
  }
}

async function genOne(s) {
  s.status = 'running'
  s.error = ''
  try {
    const url = await genShotClip(s, { model: t2vModel.value, size: t2vSize.value, onProgress: setProgress })
    s.clipUrl = url
    s.status = 'done'
  } catch (e) {
    s.status = 'failed'
    s.error = e.message || String(e)
    throw e
  }
}

async function onGenerateOne(s) {
  try { await genOne(s); ElMessage.success(translate("镜头 {p0} 画面已生成", { p0: s.index })) }
  catch (e) { ElMessage.error(translate("镜头 {p0} 生成失败：{p1}", { p0: s.index, p1: e.message || e })) }
  finally { setProgress('') }
}

async function onGenerateClips() {
  if (busy.value.clips || !shots.value.length) return
  // 扣费红线：官方代理模式生成前统一报价确认（CYOK 直接放行）。
  const pending = shots.value.filter((s) => !s.clipUrl)
  if (!pending.length) { ElMessage.info(translate("所有镜头都已生成")); return }
  const gate = await confirmGenCost({ kind: 't2v', model: t2vModel.value, count: pending.length })
  if (!gate.ok) { if (gate.reason) ElMessage.warning(gate.reason); return }
  busy.value.clips = true
  try {
    for (const s of pending) {
      await genOne(s) // 串行；任一段失败即中止（成本可控、便于定位）
    }
    ElMessage.success(translate("全部镜头画面已生成"))
  } catch (e) {
    ElMessage.error(translate("生成中止：{p0}", { p0: e.message || e }))
  } finally {
    busy.value.clips = false
    setProgress('')
  }
}

async function onGenerateVoice() {
  if (busy.value.voice || !clipsReady.value) return
  busy.value.voice = true
  try {
    const text = parsed.value?.fullScript || ''
    audioUrl.value = await synthVoiceover({ text, voice: voice.value, onProgress: setProgress })
    ElMessage.success(translate("配音已生成"))
  } catch (e) {
    ElMessage.error(e.message || String(e))
  } finally {
    busy.value.voice = false
    setProgress('')
  }
}

async function probeFfmpeg() {
  busy.value.probe = true
  try { ffmpeg.value = await ffmpegProbe() } finally { busy.value.probe = false }
}

function onSaveFfmpegPath() {
  setFfmpegPath(ffmpegPathInput.value.trim())
  ElMessage.success(translate("已保存 FFmpeg 路径"))
  probeFfmpeg()
}

// FFmpeg Windows 构建下载页。
// 原先指向 gyan.dev/ffmpeg/builds/，该站已长期返回 503；且 ffmpeg.org 在国内常连不上，
// 都不适合做落地页。改指 BtbN 的 GitHub Releases——它就是 ffmpeg.org 官网推荐的 Windows 构建源之一，
// 直接列出可下载的 win64 zip，解压即得 bin/ffmpeg.exe。
const FFMPEG_DOWNLOAD_URL = 'https://github.com/BtbN/FFmpeg-Builds/releases/latest'

async function openFfmpegDownload() {
  try { await openExternal(FFMPEG_DOWNLOAD_URL) }
  catch (_) {
    // 系统未能拉起浏览器时退到应用内新窗口；仍失败才提示手动访问
    try { window.open(FFMPEG_DOWNLOAD_URL, '_blank') }
    catch (_e) { ElMessage.info(translate("请手动访问 ") + FFMPEG_DOWNLOAD_URL + translate(" 下载")) }
  }
}

async function onCompose() {
  if (busy.value.compose || !audioUrl.value) return
  if (!(ffmpeg.value && ffmpeg.value.available)) { ElMessage.warning(translate("请先准备好本地 FFmpeg")); return }
  busy.value.compose = true
  try {
    const taskId = String(Date.now())
    const { dir, outRoot } = await resolveAutoDir(taskId)

    // 1) 逐段落盘（规避云端 24h 过期）
    const locals = []
    let i = 0
    for (const s of shots.value) {
      i += 1
      setProgress(translate("下载镜头 {p0}/{p1}…", { p0: i, p1: shots.value.length }))
      const dest = await join(dir, `clip_${String(i).padStart(2, '0')}.mp4`)
      await downloadTo(s.clipUrl, dest)
      locals.push(dest)
    }
    // 2) 无损拼接为无声长片
    setProgress(translate("拼接画面…"))
    const silent = await join(dir, 'silent.mp4')
    await ffmpegConcat(locals, silent)
    // 3) 配音落盘
    setProgress(translate("下载配音…"))
    const audioDest = await join(dir, 'voice.wav')
    await downloadTo(audioUrl.value, audioDest)
    // 4) 字幕（可选）
    let subPath = null
    if (burnSub.value) {
      const srt = buildSrt(parsed.value?.sentences || [])
      if (srt) {
        subPath = await join(dir, 'sub.srt')
        await invoke('save_bytes_as', { dest: subPath, data: Array.from(new TextEncoder().encode(srt)) })
      }
    }
    // 5) 合成成片
    setProgress(translate("合成成片（叠加配音 / 字幕）…"))
    const finalDest = await join(outRoot, `一键成片_${taskId}.mp4`)
    const out = await ffmpegCompose({ video: silent, audio: audioDest, subtitle: subPath, output: finalDest })
    finalPath.value = out
    ElMessage.success(translate("成片已生成"))
  } catch (e) {
    ElMessage.error(translate("合成失败：{p0}", { p0: e.message || e }))
  } finally {
    busy.value.compose = false
    setProgress('')
  }
}

async function onSaveAs() {
  try {
    const saved = await saveLocalFileAs(finalPath.value, `一键成片_${Date.now()}.mp4`)
    if (saved) ElMessage.success(translate("已另存到：") + saved)
  } catch (e) { ElMessage.error(translate("另存失败：") + (e.message || e)) }
}

async function onReveal() {
  try { await invoke('reveal_path', { path: finalPath.value }) }
  catch (e) { ElMessage.error(translate("打开目录失败：") + (e.message || e)) }
}

onMounted(() => {
  mode.value = getKeyMode()
  void isOfficialMode
  probeFfmpeg()
  // 「广告工坊」跳转带入的内容（一次性，取后即清），沿用 dh_script_prefill 约定
  import('../adStudio').then(({ takeAutoProducePrefill }) => {
    const p = takeAutoProducePrefill()
    if (!p) return
    if (p.brief) brief.value = p.brief
    if (p.durationHint && DURATIONS.includes(p.durationHint)) durationHint.value = p.durationHint
    if (p.project && Array.isArray(p.project.shots) && p.project.shots.length) {
      // 网页端已定稿的工程：分镜直接落位，跳过「AI 写脚本」，不重复花钱
      shots.value = p.project.shots
      parsed.value = {
        totalSeconds: p.project.totalSeconds || 0,
        fullScript: p.project.fullScript || '',
        sentences: p.project.sentences || [],
        segments: [],
      }
      ElMessage.success(
        translate("已带入网页端工程「{p0}」：{p1} 个镜头，可直接生成画面", { p0: p.project.name, p1: shots.value.length }))
    } else if (p.brief) {
      ElMessage.success(translate("已带入广告工坊的选题与风格要求，点「AI 生成脚本」继续"))
    }
  })
})
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 1000px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: var(--space-lg); }
.head-left { display: flex; gap: var(--space-md); align-items: center; }
.head-ic { width: 44px; height: 44px; border-radius: var(--radius-m); flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #fb923c, #ea580c); color: #fff; box-shadow: var(--grad-shadow); }
.title { font-size:var(--font-page-title); font-weight:700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: 4px 0 0; font-size: var(--font-body);  font-weight: 400;}
.mode-tag { flex-shrink: 0; padding: 3px 10px; border-radius: var(--radius-pill); font-size: var(--font-meta); font-weight: 600;
  background: #eaf1fd; color: #2c84db; }
.mode-tag.official { background: #f1edfb; color: #5645a1; }

.steps { display: flex; gap: var(--space-sm); margin-bottom: var(--space-lg); }
.step { display: flex; align-items: center; gap: 6px; font-size: var(--font-meta); color: var(--color-text-quaternary);
  padding: 5px 12px; border-radius: var(--radius-pill); background: var(--color-fill-white);
  border: 1px solid var(--color-border-secondary); }
.step-no { width: 20px; height: 20px; border-radius: var(--radius-pill); display: flex; align-items: center;
  justify-content: center; background: var(--primitive-gray-2); color: var(--color-text-quaternary); }
.step.active { color: var(--color-text-primary); border-color: #fdba74; }
.step.active .step-no { background: linear-gradient(135deg, #fb923c, #ea580c); color: #fff; }
.step.done .step-no { background: var(--color-success-normal, #2f7613); color: #fff; }

.card { background: var(--color-fill-white); border-radius: var(--radius-lg); padding: var(--space-lg) var(--space-xl);
  margin-bottom: var(--space-lg); box-shadow: var(--shadow-bottom); }
.card.disabled { opacity: .6; }
.card-title { font-size: var(--font-body); font-weight: 600; color: var(--color-text-primary); margin-bottom: var(--space-md);
  display: flex; align-items: center; gap: 8px; }
.card-title .idx { width: 22px; height: 22px; border-radius: var(--radius-pill); flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center; font-size: var(--font-meta);
  background: linear-gradient(135deg, #fb923c, #ea580c); color: #fff; }
.card-title .hint { font-size: var(--font-meta); font-weight: 400; color: var(--color-text-tertiary); }

.row { display: flex; align-items: center; gap: var(--space-md); margin-top: var(--space-md); flex-wrap: wrap; }
.lbl { font-size: var(--font-meta); color: var(--color-text-secondary); }

.script-box { margin-top: var(--space-md); border: 1px solid var(--color-border-secondary); border-radius: var(--radius-m); overflow: hidden; }
.sb-head { padding: 8px 12px; font-size: var(--font-meta); color: var(--color-text-tertiary); background: var(--color-fill-light, #f7f8fa);
  border-bottom: 1px solid var(--color-border-secondary); font-variant-numeric: tabular-nums; }
.sb-text { padding: 12px; font-size: var(--font-meta); line-height: 1.7; color: var(--color-text-primary); white-space: pre-wrap; }

.gen-bar { display: flex; align-items: center; gap: var(--space-md); flex-wrap: wrap; margin-bottom: var(--space-md); }

.shots { display: flex; flex-direction: column; gap: var(--space-sm); }
.shot { display: flex; gap: var(--space-md); padding: var(--space-md); border: 1px solid var(--color-border-secondary);
  border-radius: var(--radius-m); }
.shot-no { width: 24px; height: 24px; border-radius: var(--radius-pill); flex-shrink: 0; font-size: var(--font-meta); font-weight: 600;
  display: flex; align-items: center; justify-content: center; background: var(--primitive-gray-2); color: var(--color-text-secondary); }
.shot-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.shot-text { font-size: var(--font-meta); color: var(--color-text-primary); line-height: 1.5; }
.shot-preview { width: 150px; flex-shrink: 0; display: flex; flex-direction: column; align-items: center; gap: 4px; }
.clip { width: 150px; height: 200px; border-radius: var(--radius-m); object-fit: cover; background: #000; }
.clip.empty { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px;
  background: var(--color-fill-light, #f7f8fa); border: 1px dashed var(--color-border-secondary);
  color: var(--color-text-quaternary); font-size: var(--font-meta); }
.clip.empty.failed { color: var(--color-error-normal); border-color: var(--color-error-normal); }
.clip.empty.running { color: #ea580c; border-color: #fdba74; }

.voice-note { margin-top: 8px; font-size: var(--font-meta); color: var(--color-text-tertiary); }
.audio-done { margin-top: var(--space-md); display: flex; align-items: center; gap: 8px; font-size: var(--font-meta); color: var(--color-text-secondary); flex-wrap: wrap; }
.audio { height: 32px; }

.ff-alert { margin-bottom: var(--space-md); }
.ff-body { font-size: var(--font-meta); line-height: 1.7; }
.ff-body code { background: rgba(0,0,0,.06); padding: 1px 6px; border-radius: 4px; }
.ff-actions { display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
.ff-ok { display: inline-flex; align-items: center; gap: 4px; font-size: var(--font-meta); color: var(--color-success-normal, #2f7613); }

.final { margin-top: var(--space-lg); }
.final-video { width: 280px; max-width: 100%; border-radius: var(--radius-m); background: #000; }
.final-actions { display: flex; align-items: center; gap: var(--space-sm); margin-top: var(--space-sm); flex-wrap: wrap; }
.final-path { font-size: var(--font-meta); color: var(--color-text-tertiary); max-width: 420px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.progress-bar { position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%);
  display: flex; align-items: center; gap: 8px; padding: 10px 18px; border-radius: var(--radius-pill);
  background: rgba(17,24,39,.9); color: #fff; font-size: var(--font-meta); box-shadow: 0 6px 20px rgba(0,0,0,.2); z-index: 20; }
.spin { animation: ap-spin .9s linear infinite; }
@keyframes ap-spin { to { transform: rotate(360deg); } }
</style>
