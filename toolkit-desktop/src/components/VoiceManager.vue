<template>
  <div class="vm">
    <!-- 音色列表：点一条即设为「使用中」 -->
    <div v-if="voices.length" class="vlist">
      <div v-for="v in voices" :key="v.id" class="vitem" :class="{ active: v.id === currentId }"
        @click="select(v.id)">
        <span class="vradio"><span class="dot" /></span>
        <div class="vmeta">
          <div class="vname" :title="v.name">{{ v.name }}</div>
          <div class="vsub">
            <el-tag size="small" effect="plain" :type="v.source === 'upload' ? 'info' : 'warning'">
              {{ v.source === 'upload' ? $t("上传") : $t("录音") }}
            </el-tag>
            <span v-if="v.createdAt" class="vdate">{{ fmtDate(v.createdAt) }}</span>
          </div>
        </div>
        <div class="vacts">
          <el-tag v-if="v.id === currentId" size="small" type="success" effect="light">{{ $t("使用中") }}</el-tag>
          <el-button link size="small" type="primary" :disabled="!v.localPath" @click.stop="togglePlay(v)">
            <component :is="playingId === v.id ? Square : Play" :size="13" style="vertical-align:-2px; margin-right:2px" />
            {{ playingId === v.id ? $t("停止") : $t("试听") }}
          </el-button>
          <el-button link size="small" @click.stop="doRename(v)">{{ $t("重命名") }}</el-button>
          <el-button link size="small" type="danger" @click.stop="doRemove(v)">{{ $t("删除") }}</el-button>
        </div>
      </div>
    </div>
    <div v-else class="vempty">
      <Mic :size="22" />
      <p>{{ $t("还没有音色。用下面「新建音色」录一段或传一个音频文件，起个名字创建你的第一个专属音色。") }}</p>
    </div>

    <!-- 新建音色 -->
    <div class="vcreate">
      <div class="vc-title"><Plus :size="20" /> {{ $t("新建音色") }}</div>

      <div class="vc-tabs">
        <button type="button" class="vc-tab" :class="{ active: srcTab === 'record' }" @click="srcTab = 'record'">
          <Mic :size="20" /> {{ $t("麦克风录音") }}
        </button>
        <button type="button" class="vc-tab" :class="{ active: srcTab === 'upload' }" @click="srcTab = 'upload'">
          <Upload :size="20" /> {{ $t("上传音频文件") }}
        </button>
      </div>

      <VoiceCloneRecorder v-if="srcTab === 'record'" v-model="sample" />
      <div v-else class="vc-upload">
        <el-button @click="pickAudio">
          <template #icon><Upload :size="20" /></template>{{ $t("选择音频文件") }}
        </el-button>
        <span v-if="pickedName" class="vc-file">{{ $t("已选：") }}{{ pickedName }}</span>
        <span v-else class="vc-hint">{{ $t("支持 wav / mp3 / m4a（约 10~20 秒清晰人声效果最佳）") }}</span>
      </div>

      <el-input v-model="voiceName" class="vc-name selectable" maxlength="20" show-word-limit
        :placeholder="$t(&quot;给这个音色起个名字，如：我的口播音、老板配音…&quot;)" />

      <div class="vc-act">
        <el-button type="primary" :loading="creating" :disabled="!canCreate" @click="create">
          <template #icon><Check :size="20" /></template>{{ $t("创建音色") }}
        </el-button>
        <span class="vc-hint">{{ $t(progress) || $t("录音保存到下载目录的 audio 文件夹，仅存本机；创建后自动设为「使用中」。") }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { open } from '@tauri-apps/plugin-dialog'
import { convertFileSrc } from '@tauri-apps/api/core'
import { pickerDir } from '../api'
import { Mic, Upload, Plus, Check, Play, Square } from '../icons/index.js'
import VoiceCloneRecorder from './VoiceCloneRecorder.vue'
import {
  getVoices, getCurrentVoiceId, setCurrentVoiceId, renameVoice, removeVoice, createVoice,
} from '../voiceLibrary'

const emit = defineEmits(['change'])

const voices = ref([])
const currentId = ref('')
const srcTab = ref('record')      // 'record' | 'upload'
const sample = ref(null)          // 录音结果 { blob, ext, ... }
const pickedPath = ref('')        // 上传选中的本地音频路径
const pickedName = ref('')
const voiceName = ref('')
const creating = ref(false)
const progress = ref('')

function refresh() {
  voices.value = getVoices()
  currentId.value = getCurrentVoiceId()
}
onMounted(refresh)
defineExpose({ refresh })

const canCreate = computed(() =>
  !!voiceName.value.trim() && (srcTab.value === 'record' ? !!sample.value?.blob : !!pickedPath.value))

function fmtDate(ts) {
  try {
    const d = new Date(ts)
    const p = (n) => String(n).padStart(2, '0')
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
  } catch (_) { return '' }
}

function select(id) {
  setCurrentVoiceId(id)
  currentId.value = id
  emit('change', id)
}

// —— 试听：直接播放条目引用的本机音频（Tauri asset 协议，不联网）。再点一次停止；切放别条自动停上一条 ——
const playingId = ref('')
let _audio = null
function stopPlay() {
  if (_audio) { try { _audio.pause() } catch (_) { /* ignore */ } _audio = null }
  playingId.value = ''
}
function togglePlay(v) {
  if (playingId.value === v.id) { stopPlay(); return }
  stopPlay()
  if (!v.localPath) { ElMessage.warning(translate("该音色没有本机音频文件（旧版云端音色），无法试听")); return }
  let src = ''
  try { src = convertFileSrc(v.localPath) } catch (_) { /* 浏览器预览无 Tauri */ }
  if (!src) { ElMessage.error(translate("当前环境不支持播放本地文件（请在桌面客户端内使用）")); return }
  const a = new Audio(src)
  a.onended = () => { if (playingId.value === v.id) stopPlay() }
  a.onerror = () => { if (playingId.value === v.id) { stopPlay(); ElMessage.error(translate("播放失败：音频文件可能已被移动或删除")) } }
  _audio = a
  playingId.value = v.id
  a.play().catch((e) => { stopPlay(); ElMessage.error(translate("播放失败：") + (e.message || e)) })
}
onBeforeUnmount(stopPlay)

async function doRename(v) {
  try {
    const { value } = await ElMessageBox.prompt(translate("给音色改个名字"), translate("重命名音色"), {
      inputValue: v.name, inputValidator: (s) => (!!s && s.trim().length > 0) || translate("名字不能为空"),
      confirmButtonText: translate("保存"), cancelButtonText: translate("取消"),
    })
    renameVoice(v.id, value)
    refresh()
    ElMessage.success(translate("已重命名"))
  } catch (_) { /* 取消 */ }
}

async function doRemove(v) {
  try {
    await ElMessageBox.confirm(translate("确认删除音色「{p0}」？删除后合成将无法再选用它。", { p0: v.name }), translate("删除音色"), {
      type: 'warning', confirmButtonText: translate("删除"), cancelButtonText: translate("取消"),
    })
  } catch (_) { return }
  removeVoice(v.id)
  refresh()
  emit('change', currentId.value)
  ElMessage.success(translate("已删除"))
}

async function pickAudio() {
  try {
    const picked = await open({
      multiple: false, directory: false,
      filters: [{ name: translate("音频"), extensions: ['wav', 'mp3', 'm4a'] }],
      defaultPath: await pickerDir('audio'),
    })
    if (!picked) return
    pickedPath.value = picked
    pickedName.value = picked.replace(/\\/g, '/').split('/').pop()
    if (!voiceName.value.trim()) voiceName.value = pickedName.value.replace(/\.[^.]+$/, '').slice(0, 20)
  } catch (e) {
    ElMessage.error(translate("选择文件失败：") + (e.message || e))
  }
}

async function create() {
  if (!canCreate.value) return
  creating.value = true
  progress.value = ''
  try {
    await createVoice({
      name: voiceName.value.trim(),
      blob: srcTab.value === 'record' ? sample.value?.blob : null,
      ext: sample.value?.ext,
      filePath: srcTab.value === 'upload' ? pickedPath.value : '',
      onProgress: (p) => { progress.value = p },
    })
    // 重置录入区
    sample.value = null
    pickedPath.value = ''
    pickedName.value = ''
    voiceName.value = ''
    refresh()
    emit('change', currentId.value)
    ElMessage.success(translate("音色已创建（已存到本机），并设为「使用中」"))
  } catch (e) {
    ElMessage({ message: e.message || translate("创建音色失败"), type: 'error', duration: 6000, showClose: true })
  } finally {
    creating.value = false
    progress.value = ''
  }
}
</script>

<style scoped>
.vm { display: flex; flex-direction: column; gap: var(--space-md); }

/* 列表 */
.vlist { display: flex; flex-direction: column; gap: var(--space-sm); }
.vitem { display: flex; align-items: center; gap: var(--space-sm); cursor: pointer;
  padding: 10px 12px; border-radius: var(--radius-m); border: 1px solid var(--color-border-primary);
  background: var(--color-fill-white); transition: border-color .15s ease, background .15s ease; }
.vitem:hover { border-color: var(--primitive-brand-4, #c7d2fe); }
.vitem.active { border-color: transparent; background: linear-gradient(135deg, #eff4ff 0%, #f5f0ff 100%);
  box-shadow: inset 0 0 0 1.5px var(--color-text-brand); }
.vradio { flex: none; width: 16px; height: 16px; border-radius: 50%; border: 2px solid var(--color-border-strong, #c7ccd6);
  display: grid; place-items: center; }
.vitem.active .vradio { border-color: var(--color-text-brand); }
.vradio .dot { width: 8px; height: 8px; border-radius: 50%; background: transparent; }
.vitem.active .vradio .dot { background: var(--color-text-brand); }
.vmeta { flex: 1; min-width: 0; }
.vname { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.vsub { display: flex; align-items: center; gap: 8px; margin-top: 3px; }
.vdate { font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.vacts { display: flex; align-items: center; gap: 4px; flex: none; }

.vempty { display: flex; flex-direction: column; align-items: center; gap: 8px; text-align: center;
  padding: 20px; border: 1px dashed var(--color-border-primary); border-radius: var(--radius-m); color: var(--color-text-tertiary); }
.vempty :deep(svg) { color: var(--color-text-quaternary); }
.vempty p { margin: 0; font-size: var(--font-meta); line-height: 1.6; max-width: 360px; }

/* 新建区 */
.vcreate { border: 1px solid var(--color-border-primary); border-radius: var(--radius-m); padding: var(--space-md);
  display: flex; flex-direction: column; gap: var(--space-sm); background: var(--color-fill-primary); }
.vc-title { display: flex; align-items: center; gap: 6px; font-size:var(--font-card-title); font-weight: 600; color: var(--color-text-primary); }
.vc-tabs { display: flex; gap: var(--space-sm); }
.vc-tab { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; font-size: var(--font-meta);
  padding: 6px 12px; border-radius: var(--radius-m); border: 1px solid var(--color-border-primary);
  background: var(--color-fill-white); color: var(--color-text-secondary); }
.vc-tab.active { border-color: transparent; box-shadow: inset 0 0 0 1.5px var(--color-text-brand);
  color: var(--color-text-brand); font-weight: 600; }
.vc-upload { display: flex; align-items: center; gap: var(--space-sm); flex-wrap: wrap; }
.vc-file { font-size: var(--font-meta); color: var(--color-success-normal); word-break: break-all; }
.vc-name { max-width: 320px; }
.vc-act { display: flex; align-items: center; gap: var(--space-sm); flex-wrap: wrap; margin-top: 2px; }
.vc-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); line-height: 1.5; }
</style>
