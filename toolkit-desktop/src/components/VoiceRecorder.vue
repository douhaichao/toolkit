<template>
  <div class="recorder">
    <div class="rec-row">
      <!-- 录制 / 停止 -->
      <el-button v-if="!recording" type="primary" size="small" :disabled="preparing" @click="start">
        <template #icon><Mic :size="20" /></template>
        {{ blobUrl ? $t("重新录制") : $t("开始录音") }}
      </el-button>
      <el-button v-else type="danger" size="small" @click="stop">
        <template #icon><Square :size="20" /></template>
        {{ $t("停止（") }}{{ elapsedText }}）
      </el-button>

      <!-- 试听 -->
      <span v-if="recording" class="rec-dot" />
      <span v-else-if="blobUrl" class="rec-meta">{{ $t("已录制") }} {{ elapsedText }} · {{ prettySize(size) }}</span>

      <!-- 下载：WebView2 原生控件的「下载」在桌面壳内不可用，用自带按钮存盘 -->
      <el-button v-if="blobUrl && !recording" size="small" :loading="saving" @click="download">
        <template #icon><Download :size="20" /></template>{{ $t("下载") }}
      </el-button>
    </div>

    <audio v-if="blobUrl" :src="blobUrl" controls controlsList="nodownload" class="rec-audio" />

    <div v-if="error" class="rec-err">{{ $t(error) }}</div>
    <div v-else-if="!blobUrl && !recording" class="rec-hint">
      {{ $t("点「开始录音」用麦克风朗读优化后的文案；录完可试听、重录。首次使用需在系统里允许麦克风权限。") }}
    </div>
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

import { ref, computed, onBeforeUnmount } from 'vue'
import { Mic, Square, Download } from '../icons/index.js'
import { ElMessage } from '../i18n/messages.js'
import { saveBytesToFile } from '../api'

// 录音结果通过 v-model 暴露给父组件：{ blob, mime, ext, seconds, size } 或 null
const emit = defineEmits(['update:modelValue'])

const preparing = ref(false)
const recording = ref(false)
const error = ref('')
const blobUrl = ref('')
const size = ref(0)
const saving = ref(false)
const elapsed = ref(0)          // 秒

let mediaRecorder = null
let mediaStream = null
let chunks = []
let timer = null
let currentBlob = null

const elapsedText = computed(() => {
  const s = Math.floor(elapsed.value)
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
})

function prettySize(n) {
  if (!n) return '—'
  const kb = n / 1024
  return kb >= 1024 ? (kb / 1024).toFixed(1) + ' MB' : kb.toFixed(0) + ' KB'
}

// 选一个 WebView 支持的音频 mime；优先 opus/webm，回落 mp4/aac。
function pickMime() {
  const cands = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/aac', 'audio/ogg']
  for (const m of cands) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m)) return m
  }
  return ''
}
function extOf(mime) {
  if (mime.includes('webm')) return 'webm'
  if (mime.includes('mp4') || mime.includes('aac')) return 'm4a'
  if (mime.includes('ogg')) return 'ogg'
  return 'webm'
}

function clearBlob() {
  if (blobUrl.value) URL.revokeObjectURL(blobUrl.value)
  blobUrl.value = ''
  currentBlob = null
  size.value = 0
  emit('update:modelValue', null)
}

async function start() {
  error.value = ''
  clearBlob()
  preparing.value = true
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true })
  } catch (e) {
    preparing.value = false
    error.value = translate("无法访问麦克风：请在系统设置中允许本应用使用麦克风后重试。")
    return
  }
  const mime = pickMime()
  try {
    mediaRecorder = mime ? new MediaRecorder(mediaStream, { mimeType: mime }) : new MediaRecorder(mediaStream)
  } catch (e) {
    preparing.value = false
    stopStream()
    error.value = translate("当前环境不支持录音（MediaRecorder 不可用）。")
    return
  }
  chunks = []
  mediaRecorder.ondataavailable = (ev) => { if (ev.data && ev.data.size) chunks.push(ev.data) }
  mediaRecorder.onstop = onStopped
  mediaRecorder.start()
  recording.value = true
  preparing.value = false
  elapsed.value = 0
  timer = setInterval(() => { elapsed.value += 0.25 }, 250)
}

function stop() {
  if (mediaRecorder && recording.value) mediaRecorder.stop()
}

function onStopped() {
  if (timer) { clearInterval(timer); timer = null }
  recording.value = false
  stopStream()
  const mime = (mediaRecorder && mediaRecorder.mimeType) || pickMime() || 'audio/webm'
  const blob = new Blob(chunks, { type: mime })
  chunks = []
  currentBlob = blob
  size.value = blob.size
  blobUrl.value = URL.createObjectURL(blob)
  emit('update:modelValue', {
    blob,
    mime,
    ext: extOf(mime),
    seconds: Math.round(elapsed.value),
    size: blob.size,
  })
}

async function download() {
  if (!currentBlob) return
  saving.value = true
  try {
    const ext = extOf(currentBlob.type || '')
    const name = translate("用户原声-{p0}s.{p1}", { p0: elapsedText.value.replace(':', 'm'), p1: ext })
    // 存到下载目录的 audio/ 子目录，与视频、成片分开存放
    const dest = await saveBytesToFile(currentBlob, name, 'audio')
    if (dest) ElMessage.success(translate("已保存到：") + dest)
  } catch (e) {
    ElMessage.error(translate("下载失败：") + (e.message || e))
  } finally {
    saving.value = false
  }
}

function stopStream() {
  if (mediaStream) {
    mediaStream.getTracks().forEach((t) => t.stop())
    mediaStream = null
  }
}

onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
  try { if (mediaRecorder && recording.value) mediaRecorder.stop() } catch (_) { /* ignore */ }
  stopStream()
  if (blobUrl.value) URL.revokeObjectURL(blobUrl.value)
})
</script>

<style scoped>
.recorder { display: flex; flex-direction: column; gap: var(--space-sm); }
.rec-row { display: flex; align-items: center; gap: var(--space-md); }
.rec-meta { font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.rec-dot { width: 10px; height: 10px; border-radius: 50%; background: var(--color-error-normal); animation: pulse 1s ease-in-out infinite; }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: .3; } }
.rec-audio { width: 100%; max-width: 360px; height: 36px; }
.rec-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); line-height: 1.5; }
.rec-err { font-size: var(--font-meta); color: var(--color-error-normal); line-height: 1.5; }
</style>
