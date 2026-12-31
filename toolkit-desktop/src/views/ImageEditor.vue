<template>
  <div class="page">
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("AI 图片编辑器") }}</h2>
        <p class="subtitle">{{ $t("上传图片，按指令改画面 / 去水印 / 扩图 / 高清放大。支持官方Key代理（实时扣余额）或自己的 Key 直连（费用自付）。") }}</p>
      </div>
    </header>
    <ProcessingPanel :flow="processing" />

    <KeyModeBar ref="modeBar" kind="imageedit" :model="IMAGE_EDIT_MODEL" :params="{ n: 1 }" />

    <el-card class="form-card" shadow="never">
      <div class="picker" :class="{ ready: !!previewUrl }" @click="pick">
        <template v-if="!previewUrl">
          <div class="pk-icon"><ImagePlus :size="24" /></div>
          <div class="pk-title">{{ $t("点击选择要编辑的图片") }}</div>
          <div class="pk-desc">{{ $t("支持 JPG / PNG / WEBP") }}</div>
        </template>
        <template v-else>
          <img :src="previewUrl" class="preview" />
          <div class="pk-name">{{ srcName }}{{ $t("（点击可重选）") }}</div>
        </template>
      </div>

      <div class="lbl mt"><Wand2 :size="20" /><span>{{ $t("编辑方式") }}</span></div>
      <el-radio-group v-model="func" class="funcs">
        <el-radio-button v-for="f in IMAGE_EDIT_FUNCS" :key="f.value" :value="f.value">{{ $t(f.label) }}</el-radio-button>
      </el-radio-group>
      <div class="func-hint">{{ $t(activeFunc.hint) }}</div>

      <template v-if="activeFunc.needPrompt">
        <div class="lbl mt"><PencilLine :size="20" /><span>{{ $t("编辑指令") }}</span></div>
        <el-input v-model="prompt" type="textarea" :rows="2" resize="none" class="selectable"
          :placeholder="$t(&quot;用一句话说明想怎么改，例：把背景换成夕阳海边，整体暖色调&quot;)" maxlength="400" />
      </template>

      <div class="actions">
        <el-button type="primary" size="large" :loading="busy" :disabled="!srcPath||processing.blocked.value" @click="run">
          <template #icon><Sparkles :size="20" /></template>
          {{ busy ? ($t(progress) || $t("处理中…")) : $t("开始编辑") }}
        </el-button>
      </div>
      <div v-if="!keyReady" class="warn">
        <AlertCircle :size="20" /> {{ $t("尚未配置阿里百炼 Key，") }}<a @click="openModelSettings">{{ $t("去「设置 · 模型设置」填写") }}</a>
        {{ $t("（或切换为「官方Key · 代理模式」，实时从余额扣费）") }}
      </div>
    </el-card>

    <el-card v-if="busy || images.length || error" class="result-card" shadow="never">
      <div v-if="busy" class="doing">
        <Loader :size="20" class="spin" /><span>{{ $t(progress) || $t("云端处理中…") }}</span>
      </div>
      <template v-else-if="images.length">
        <div class="grid">
          <div v-for="(u, i) in images" :key="i" class="cell">
            <OssImage :src="u" class="img" loading="lazy" />
            <el-button class="save-btn" size="small" type="primary" @click="save(u, i)">
              <template #icon><Download :size="20" /></template>{{ $t("保存") }}
            </el-button>
          </div>
        </div>
        <div class="result-actions">
          <span class="result-meta">{{ $t("图片直链有时效，请及时保存") }}</span>
        </div>
      </template>
      <el-alert v-else-if="error" type="error" :closable="false" show-icon :title="$t(error)" />
    </el-card>

    <GenHistory ref="historyEl" :page="PAGE" @reuse="onReuse" />
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { open } from '@tauri-apps/plugin-dialog'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { Wand2, PencilLine, Sparkles, ImagePlus, Download, Loader, AlertCircle } from '../icons/index.js'
import { IMAGE_EDIT_MODEL, IMAGE_EDIT_FUNCS } from '../modelCatalog'
import { genImageEdit, genReady, confirmGenCost, saveGenTask, clearGenTask, loadGenTask, resumeGenTask } from '../cloudGen'
import { onKeyModeChanged, isOfficialMode } from '../keyMode'
import {getSecret} from '../localKeys'
import {proxySubmit} from '../proxyGen'
import {submitImageEditTask,queryImageTask} from '../localVideoGen'
import {useRoute,useRouter} from 'vue-router'
import {outputClient} from '../creationClient'
import {useProcessing} from '../../../toolkit-web/web/src/creation/processing-ui.js'
import {executeImageProcessing,pollProcessingTask} from '../../../toolkit-web/web/src/creation/processing.mjs'
import ProcessingPanel from '../../../toolkit-web/web/src/creation/ProcessingPanel.vue'
import {processingDesktopAdapter,processingLocalSource} from '../creation/processing-desktop.js'
import { addHistory } from '../genHistory'
import { convertFileSrc } from '@tauri-apps/api/core'
import { api, uploadLocalFile, downloadAbsoluteToFile, pickerDir } from '../api'
import { openModelSettings, onKeysSaved } from '../uiBus'
import GenHistory from '../components/GenHistory.vue'
import KeyModeBar from '../components/KeyModeBar.vue'
import OssImage from '../../../shared/media/OssImage.vue'

const IMG_EXT = ['jpg', 'jpeg', 'png', 'webp']
const PAGE = 'image-editor'   // 进行中任务留痕键（重进可续轮询）

const keyReady = ref(false)
const modeBar = ref(null)
const srcPath = ref('')
const srcName = ref('')
const previewUrl = ref('')
const func = ref(IMAGE_EDIT_FUNCS[0].value)
const prompt = ref('')
const busy = ref(false)
const progress = ref('')
const images = ref([])
const error = ref('')
const historyEl = ref(null)
const processing=useProcessing({route:useRoute(),router:useRouter(),outputs:outputClient,adapter:processingDesktopAdapter(outputClient,async(step,row,guard)=>{const apiKey=await getSecret('key_qwen');guard();return queryImageTask({apiKey,taskId:step.taskId})}),tool:'image-editor',kind:'image',onReset:()=>{srcPath.value='';srcName.value='';previewUrl.value='';images.value=[]},onSource:async(data,source,guard)=>{if(data.bytes.byteLength>10*1024*1024)throw Error(translate("图片超过原工具10MB上限"));const local=await processingLocalSource(data,source);guard();srcPath.value=local.path;srcName.value=local.name;previewUrl.value=convertFileSrc(local.path)}})

const activeFunc = computed(() => IMAGE_EDIT_FUNCS.find((f) => f.value === func.value) || IMAGE_EDIT_FUNCS[0])

function loadKey() { keyReady.value = genReady() }

function recordHistory(urls) {
  addHistory({ page: PAGE, kind: 'images',
    summary: ((activeFunc.value.label || translate("图片编辑")) + (prompt.value.trim() ? ' · ' + prompt.value.trim() : '')).slice(0, 60),
    urls, params: { func: func.value, prompt: prompt.value } })
  historyEl.value?.refresh()
}

function onReuse(r) {
  const p = r.params || {}
  if (p.func) func.value = p.func
  if (p.prompt != null) prompt.value = p.prompt
  ElMessage.success(translate("已回填该次参数；图片请重新选择"))
}

async function pick() {
  if(processing.active.value)return
  if (busy.value) return
  let picked
  try { picked = await open({ multiple: false, filters: [{ name: translate("图片"), extensions: IMG_EXT }], defaultPath: await pickerDir('image') }) } catch (_) { return }
  if (!picked) return
  srcPath.value = picked
  srcName.value = picked.split(/[\\/]/).pop() || 'image.png'
  images.value = []
  error.value = ''
  // 本地预览：Tauri asset 协议（HTTP 客户端不支持 file://，不能走 fetch）
  try { previewUrl.value = convertFileSrc(picked) } catch (_) { previewUrl.value = '' }
}

async function run() {
  if(processing.active.value)return startProject()
  if (busy.value) return
  if (!srcPath.value) { ElMessage.warning(translate("请先选择要编辑的图片")); return }
  if (activeFunc.value.needPrompt && !prompt.value.trim()) { ElMessage.warning(translate("请填写编辑指令")); return }
  if (!genReady()) { ElMessage.warning(translate("请先在「设置 · 模型设置」填写你的阿里百炼 API Key，或切换为官方Key代理模式")); openModelSettings(); return }
  // 官方代理模式：扣费前弹确认框明示金额（CYOK 直接放行）
  const c = await confirmGenCost({ kind: 'imageedit', model: IMAGE_EDIT_MODEL, parameters: { n: 1 } })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  busy.value = true
  error.value = ''
  images.value = []
  try {
    progress.value = translate("上传图片…")
    const up = await uploadLocalFile('/api/video-rewrite/ephemeral-upload', srcPath.value)
    if (!up || !up.url) throw new Error(translate("图片上传失败"))
    images.value = await genImageEdit({
      model: IMAGE_EDIT_MODEL, func: func.value, baseImageUrl: up.url,
      prompt: prompt.value, onProgress: (t) => { progress.value = t },
      onTask: (id) => saveGenTask(PAGE, id, 'images'),
    })
    recordHistory(images.value)
    ElMessage.success(translate("编辑完成！"))
  } catch (e) {
    error.value = e.message || translate("编辑失败")
  } finally {
    clearGenTask(PAGE)
    busy.value = false
    progress.value = ''
    modeBar.value?.refresh()   // 代理模式下扣费后刷新提示条余额
  }
}

async function startProject(){
 if(busy.value||processing.blocked.value)return
 if(activeFunc.value.needPrompt&&!prompt.value.trim()){ElMessage.warning(translate("请填写编辑指令"));return}
 if(!genReady()){openModelSettings();return}
 const mode=isOfficialMode()?'official':'byok',options={function:func.value,label:activeFunc.value.label,prompt:prompt.value.trim(),model:IMAGE_EDIT_MODEL,parameters:{n:1}}
 const checkMode=()=>{if((isOfficialMode()?'official':'byok')!==mode)throw Error(translate("执行模式已变化，请重新确认费用"))}
 busy.value=true
 try{await processing.start({mode,model:IMAGE_EDIT_MODEL,options,outputKind:'image'},async frozen=>{
  checkMode();const confirmed=await confirmGenCost({kind:'imageedit',model:frozen.options.model,parameters:{n:1}});if(!confirmed.ok){if(confirmed.reason)throw Error(confirmed.reason);return false}
  checkMode();if(mode==='byok')await ElMessageBox.confirm(translate("本次使用你自己的 Key 处理这张图片，费用由供应商结算，工具不把未知费用记为零。"),translate("确认本次处理"),{confirmButtonText:translate("确认并开始"),cancelButtonText:translate("取消"),type:'warning'})
  return {amount:confirmed.quote?.total??null}
 },async(hooks,execution,data)=>{
  const apiKey=mode==='byok'?await getSecret('key_qwen'):null;hooks.assertExecution();if(mode==='byok'&&!apiKey)throw Error(translate("原模式缺少本机 Key"))
  const local=await processingLocalSource(data,processing.source.value);hooks.assertExecution()
  return executeImageProcessing({hooks,execution,capabilities:{upload:()=>uploadLocalFile('/api/video-rewrite/ephemeral-upload',local.path),submit:(uploaded,o)=>mode==='official'?proxySubmit('imageedit',{model:o.model,input:{function:o.function,base_image_url:uploaded.url,...(o.prompt?{prompt:o.prompt}:{})},parameters:{n:1},note:'作品图片处理'}):submitImageEditTask({apiKey,model:o.model,func:o.function,baseImageUrl:uploaded.url,prompt:o.prompt}),poll:id=>pollProcessingTask(()=>mode==='official'?api.get(`/api/proxy/gen/tasks/${encodeURIComponent(id)}`):queryImageTask({apiKey,taskId:id}),hooks.assertExecution,{timeout:12*60*1000})}})
 },checkMode)}catch(e){if(e!=='cancel'&&e!=='close')ElMessage.error(e.message||translate("处理未完成，请核实原记录"))}finally{busy.value=false;modeBar.value?.refresh()}
}

// 上次编辑中途关了页面 → 续轮询取回（云端已计费）
async function tryResume() {
  if(processing.active.value)return
  const t = loadGenTask(PAGE)
  if (!t) return
  busy.value = true
  progress.value = translate("发现上次未完成的编辑任务，正在取回…")
  try {
    images.value = await resumeGenTask({ taskId: t.taskId, kind: 'images', mode: t.mode,
      onProgress: (s) => { progress.value = s } })
    recordHistory(images.value)
    ElMessage.success(translate("已取回上次编辑的图片！"))
  } catch (e) {
    error.value = translate("上次任务：") + (e.message || translate("未能取回"))
  } finally {
    clearGenTask(PAGE)
    busy.value = false
    progress.value = ''
  }
}

async function save(url, i) {
  const base = (srcName.value.replace(/\.[^.]+$/, '') || 'edit').slice(0, 12).replace(/[\\/:*?"<>|\s]+/g, '-')
  try {
    const dest = await downloadAbsoluteToFile(url, `${base}-编辑-${Date.now()}-${i + 1}.png`, 'output')
    if (dest) ElMessage.success(translate("已保存到：") + dest)
  } catch (e) {
    ElMessage.error(translate("保存失败：") + (e.message || translate("图片链接可能已过期，请重试")))
  }
}

let offKeysSaved = null
let offKeyMode = null
onMounted(() => { loadKey(); tryResume(); offKeysSaved = onKeysSaved(loadKey); offKeyMode = onKeyModeChanged(loadKey) })
onBeforeUnmount(() => { offKeysSaved?.(); offKeyMode?.() })
</script>

<style scoped>
.page { padding: var(--space-xl) var(--space-2xl); max-width: 920px; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between; margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 640px; line-height: 1.6; }

.form-card { margin-bottom: var(--space-lg); }
.picker {
  border: 1px dashed var(--color-border-primary); border-radius: var(--radius-lg);
  padding: var(--space-xl); text-align: center; cursor: pointer; transition: border-color .15s ease, background .15s ease;
  display: flex; flex-direction: column; align-items: center; gap: 6px;
}
.picker:hover { border-color: var(--color-text-brand); background: var(--color-fill-primary); }
.picker.ready { border-style: solid; padding: var(--space-md); }
.pk-icon {
  width: 52px; height: 52px; border-radius: var(--radius-lg); display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #a855f7, #7c3aed); color: #fff; box-shadow: var(--grad-shadow); margin-bottom: 2px;
}
.pk-title { font-size: var(--font-body); font-weight: 600; color: var(--color-text-primary); }
.pk-desc { font-size: var(--font-body); color: var(--color-text-tertiary);  font-weight: 400;}
.preview { max-width: 100%; max-height: 240px; border-radius: var(--radius-m); }
.pk-name { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 6px; word-break: break-all; }

.lbl { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--font-meta); color: var(--color-text-primary); margin-bottom: 10px; }
.lbl.mt { margin-top: var(--space-lg); }
.lbl :deep(svg) { color: var(--color-text-secondary); }
.funcs { flex-wrap: wrap; }
.func-hint { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-top: 8px; }

.actions { display: flex; justify-content: flex-end; margin-top: var(--space-xl); }
.warn { font-size: var(--font-meta); color: var(--color-warning-normal); display: flex; align-items: center; gap: 4px; margin-top: 10px; }
.warn a { color: var(--color-text-brand); cursor: pointer; font-weight: 600; }

.result-card { margin-bottom: var(--space-lg); }
.doing { display: flex; align-items: center; gap: 8px; font-size: var(--font-meta); color: var(--color-text-secondary); padding: var(--space-md); }
.doing :deep(svg) { color: var(--color-text-brand); }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: var(--space-md); margin-bottom: var(--space-md); }
.cell { position: relative; border-radius: var(--radius-m); overflow: hidden; background: var(--color-fill-primary); }
.img { width: 100%; display: block; }
.save-btn { position: absolute; right: 8px; bottom: 8px; }
.result-actions { display: flex; align-items: center; gap: var(--space-md); }
.result-meta { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.spin { animation: ie-spin .9s linear infinite; }
@keyframes ie-spin { to { transform: rotate(360deg); } }
</style>
