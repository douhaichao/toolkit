<template>
  <div class="recorder">
    <div class="clone-prompt">
      <div class="clone-prompt-h">{{ $t("照着下面这段话，用你平时说话的语气自然读一遍（约 15 秒，安静环境更佳）：") }}</div>
      <div class="clone-prompt-text selectable">{{ promptText || defaultPromptText }}</div>
    </div>

    <div class="rec-row">
      <el-button v-if="!recording" type="primary" size="small" :disabled="preparing" @click="start">
        <template #icon><Mic :size="20" /></template>
        {{ blobUrl ? $t("重新录制") : $t("开始录音") }}
      </el-button>
      <el-button v-else type="danger" size="small" @click="stop">
        <template #icon><Square :size="20" /></template>
        {{ $t("停止（") }}{{ elapsedText }}）
      </el-button>
      <span v-if="recording" class="rec-dot" />
      <span v-else-if="blobUrl" class="rec-meta">{{ $t("已录制") }} {{ elapsedText }} · {{ prettySize(size) }}</span>
    </div>

    <audio v-if="blobUrl" :src="blobUrl" controls controlsList="nodownload" class="rec-audio" />

    <div v-if="error" class="rec-err">{{ $t(error) }}</div>
    <div v-else-if="tooShort" class="rec-err">{{ $t("录音偏短，建议 10~20 秒，重录一下效果更好。") }}</div>
    <div v-else-if="!blobUrl && !recording" class="rec-hint">
      {{ $t("录音以 WAV 保存（声音复刻要求 WAV/MP3/M4A）；首次使用需在系统里允许麦克风权限。") }}
    </div>
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

import { ref, computed, onBeforeUnmount } from 'vue'
import { Mic, Square } from '../icons/index.js'

// v-model 暴露：{ blob, ext:'wav', seconds, size, sampleRate } 或 null
const emit = defineEmits(['update:modelValue'])
defineProps({ promptText: { type: String, default: '' } })
const defaultPromptText = computed(() => translate("大家好，我正在录制我的专属音色。这段话大概十几秒，我会用平时聊天的语气自然地把它读完，") + translate("尽量吐字清楚、语速平稳。录制环境比较安静，这样复刻出来的声音会更像我自己。"))

const preparing = ref(false)
const recording = ref(false)
const error = ref('')
const blobUrl = ref('')
const size = ref(0)
const elapsed = ref(0)
const tooShort = ref(false)

let audioCtx = null
let mediaStream = null
let sourceNode = null
let procNode = null
let pcmChunks = []      // Float32Array 分片（单声道）
let sampleRate = 44100
let timer = null

const elapsedText = computed(() => {
  const s = Math.floor(elapsed.value)
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
})

function prettySize(n) {
  if (!n) return '—'
  const kb = n / 1024
  return kb >= 1024 ? (kb / 1024).toFixed(1) + ' MB' : kb.toFixed(0) + ' KB'
}

function clearBlob() {
  if (blobUrl.value) URL.revokeObjectURL(blobUrl.value)
  blobUrl.value = ''
  size.value = 0
  tooShort.value = false
  emit('update:modelValue', null)
}

async function start() {
  error.value = ''
  clearBlob()
  preparing.value = true
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    })
  } catch (e) {
    preparing.value = false
    error.value = translate("无法访问麦克风：请在系统设置中允许本应用使用麦克风后重试。")
    return
  }
  try {
    audioCtx = new (window.AudioContext || window.webkitAudioContext)()
    sampleRate = audioCtx.sampleRate
    sourceNode = audioCtx.createMediaStreamSource(mediaStream)
    // ScriptProcessorNode 已废弃但在 WebView2/Chromium 稳定可用，采集 PCM 最省事
    procNode = audioCtx.createScriptProcessor(4096, 1, 1)
    pcmChunks = []
    procNode.onaudioprocess = (ev) => {
      const ch = ev.inputBuffer.getChannelData(0)
      pcmChunks.push(new Float32Array(ch))   // 必须拷贝，底层 buffer 会被复用
    }
    sourceNode.connect(procNode)
    procNode.connect(audioCtx.destination)   // 某些实现下不接 destination 不触发 onaudioprocess
  } catch (e) {
    preparing.value = false
    stopStream()
    error.value = translate("当前环境不支持录音（Web Audio 不可用）。")
    return
  }
  recording.value = true
  preparing.value = false
  elapsed.value = 0
  timer = setInterval(() => { elapsed.value += 0.25 }, 250)
}

function stop() {
  if (!recording.value) return
  if (timer) { clearInterval(timer); timer = null }
  recording.value = false
  try { if (procNode) procNode.disconnect() } catch (_) { /* ignore */ }
  try { if (sourceNode) sourceNode.disconnect() } catch (_) { /* ignore */ }
  const secs = Math.round(elapsed.value)
  const blob = encodeWav(pcmChunks, sampleRate)
  pcmChunks = []
  if (audioCtx) { audioCtx.close().catch(() => {}); audioCtx = null }
  stopStream()

  size.value = blob.size
  blobUrl.value = URL.createObjectURL(blob)
  tooShort.value = secs < 8
  emit('update:modelValue', { blob, ext: 'wav', seconds: secs, size: blob.size, sampleRate })
}

// 把 Float32 PCM 分片合并并编码成 16-bit 单声道 WAV。
function encodeWav(chunks, rate) {
  let total = 0
  for (const c of chunks) total += c.length
  const pcm = new Float32Array(total)
  let off = 0
  for (const c of chunks) { pcm.set(c, off); off += c.length }

  const bytesPerSample = 2
  const blockAlign = 1 * bytesPerSample
  const byteRate = rate * blockAlign
  const dataSize = pcm.length * bytesPerSample
  const buf = new ArrayBuffer(44 + dataSize)
  const view = new DataView(buf)
  const wr = (o, s) => { for (let i = 0; i < s.length; i++) view.setUint8(o + i, s.charCodeAt(i)) }

  wr(0, 'RIFF')
  view.setUint32(4, 36 + dataSize, true)
  wr(8, 'WAVE')
  wr(12, 'fmt ')
  view.setUint32(16, 16, true)      // PCM 子块大小
  view.setUint16(20, 1, true)       // 音频格式 1 = PCM
  view.setUint16(22, 1, true)       // 单声道
  view.setUint32(24, rate, true)
  view.setUint32(28, byteRate, true)
  view.setUint16(32, blockAlign, true)
  view.setUint16(34, 16, true)      // 位深 16
  wr(36, 'data')
  view.setUint32(40, dataSize, true)

  let p = 44
  for (let i = 0; i < pcm.length; i++, p += 2) {
    let s = Math.max(-1, Math.min(1, pcm[i]))
    view.setInt16(p, s < 0 ? s * 0x8000 : s * 0x7fff, true)
  }
  return new Blob([view], { type: 'audio/wav' })
}

function stopStream() {
  if (mediaStream) {
    mediaStream.getTracks().forEach((t) => t.stop())
    mediaStream = null
  }
}

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
  try { if (procNode) procNode.disconnect() } catch (_) { /* ignore */ }
  try { if (sourceNode) sourceNode.disconnect() } catch (_) { /* ignore */ }
  if (audioCtx) { audioCtx.close().catch(() => {}); audioCtx = null }
  stopStream()
  if (blobUrl.value) URL.revokeObjectURL(blobUrl.value)
})
</script>

<style scoped>
.recorder { display: flex; flex-direction: column; gap: var(--space-sm); }
.clone-prompt { padding: var(--space-md); border: 1px solid var(--color-border-secondary); border-radius: var(--radius-m); background: var(--color-fill-primary); }
.clone-prompt-h { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-bottom: 6px; }
.clone-prompt-text { font-size: var(--font-meta); color: var(--color-text-primary); line-height: 1.7; }
.rec-row { display: flex; align-items: center; gap: var(--space-md); }
.rec-meta { font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.rec-dot { width: 10px; height: 10px; border-radius: 50%; background: var(--color-error-normal); animation: pulse 1s ease-in-out infinite; }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: .3; } }
.rec-audio { width: 100%; max-width: 360px; height: 36px; }
.rec-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); line-height: 1.5; }
.rec-err { font-size: var(--font-meta); color: var(--color-error-normal); line-height: 1.5; }
</style>
