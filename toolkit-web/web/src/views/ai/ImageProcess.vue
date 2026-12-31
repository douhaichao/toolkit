<script setup>
// 产品图处理（kind=imgproc）：万相「通用图像编辑」10 种功能全支持，面向电商/产品图做优化。
// 计费按次 0.20 元（一次出 1 张），走与其它 AI 页同一套地基：WalletBar / confirmProxyCost /
// useProxyGen（报价确认 → 预扣 → 轮询 → 结算/退款）/ genHistory / RechargeDialog。
// 右侧另挂「AI 产品文案」：qwen-vl 看图写描述/卖点，走 /api/proxy/vl-prompt 的 image_url 分支，
// 按 token 结算（多退少补），可一键把「改图指令建议」填进左侧指令框。
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import {
  ImagePlus, Upload, Download, Sparkles, Boxes, Send, PenLine, Copy, CornerDownLeft,
} from '../../icons/index.js'
import WalletBar from '../../components/WalletBar.vue'
import RechargeDialog from '../../components/RechargeDialog.vue'
import PublishDialog from '../../components/PublishDialog.vue'
import {
  IMAGE_PROCESS_MODEL, IMAGE_PROCESS_FUNCS, IMAGE_PROCESS_PARAMS,
  PRODUCT_COPY_MODELS, PRODUCT_COPY_STYLES, PRODUCT_COPY_SYSTEM,
} from '../../aiCatalog'
import { getProxyStatus, vlImage, isInsufficient, genSubmit } from '../../proxyClient'
import { confirmProxyCost } from '../../proxyCost'
import { pickAndUpload, downloadUrl, uploadEphemeral } from '../../mediaIo'
import { useProxyGen } from '../../useProxyGen'
import { listGenHistory } from '../../genHistory'
import api from '../../api'
import {useRoute,useRouter} from 'vue-router'
import {outputClient} from '../../creationClient'
import {useProcessing} from '../../creation/processing-ui.js'
import {processingWebAdapter} from '../../creation/processing-web.js'
import {executeImageProcessing,pollProcessingTask} from '../../creation/processing.mjs'
import {extensionFromMime} from '../../creation/file-access.mjs'
import ProcessingPanel from '../../creation/ProcessingPanel.vue'
import OssImage from '../../shared/media/OssImage.vue'

const KIND = 'imgproc'

// 该功能生效参数的默认值（首屏就得有值，否则 slider/select 先渲染成空再被 onMounted 补上）
function defaultParams(value) {
  const f = IMAGE_PROCESS_FUNCS.find((x) => x.value === value) || IMAGE_PROCESS_FUNCS[0]
  const out = {}
  for (const k of f.params) out[k] = IMAGE_PROCESS_PARAMS[k] && IMAGE_PROCESS_PARAMS[k].default
  return out
}

// ---- 表单状态 ----
const func = ref(IMAGE_PROCESS_FUNCS[0].value)
const prompt = ref('')
const params = ref(defaultParams(IMAGE_PROCESS_FUNCS[0].value))
const base = ref(null)           // { url, name }
const mask = ref(null)
const uploading = ref('')        // '' | 'base' | 'mask'

const walletBar = ref(null)
const rechargeVisible = ref(false)
const publishVisible = ref(false)
const status = ref(null)
const history = ref([])

const { running, progress, result, error, run } = useProxyGen()
let processingPreview=''
const processing=useProcessing({route:useRoute(),router:useRouter(),outputs:outputClient,adapter:processingWebAdapter(outputClient),tool:'image-process',kind:'image',onReset:()=>{base.value=null;result.value=null;if(processingPreview)URL.revokeObjectURL(processingPreview);processingPreview=''},onSource:async(data,source)=>{if(data.bytes.byteLength>10*1024*1024)throw Error('原图片超过原工具10MB上限');if(processingPreview)URL.revokeObjectURL(processingPreview);processingPreview=URL.createObjectURL(new Blob([data.bytes],{type:data.mime}));base.value={url:processingPreview,name:`作品-${source.output.outputRevisionId}.${data.extension||extensionFromMime(data.mime)}`}}})
onBeforeUnmount(()=>{if(processingPreview)URL.revokeObjectURL(processingPreview)})

const activeFunc = computed(() =>
  IMAGE_PROCESS_FUNCS.find((f) => f.value === func.value) || IMAGE_PROCESS_FUNCS[0])
const activeParams = computed(() =>
  activeFunc.value.params.map((k) => ({ key: k, ...IMAGE_PROCESS_PARAMS[k] })).filter((p) => p.type))
const available = computed(() => !!(status.value && status.value.enabled && status.value.key_configured))

const canRun = computed(() => {
  if (processing.blocked.value || running.value || !available.value) return false
  if (!base.value) return false
  if (activeFunc.value.needMask && !mask.value) return false
  if (activeFunc.value.needPrompt && !prompt.value.trim()) return false
  return true
})

// 切功能：重置该功能的参数到默认值，清掉上一功能的残留。
function onFuncChange() {
  params.value = defaultParams(func.value)
  if (!activeFunc.value.needMask) mask.value = null
  result.value = null
  error.value = ''
}

// 单价以服务端价目为准（后台『代理价格』可改价即时生效），拿不到时退回兜底价展示。
const unitPrice = computed(() => {
  const p = status.value && status.value.prices && status.value.prices['image-process']
  return Number((p && p.price) != null ? p.price : 0.2).toFixed(2)
})

async function loadStatus() { try { status.value = await getProxyStatus() } catch (_) {} }
async function loadHistory() {
  try { history.value = (await listGenHistory({ kind: KIND, limit: 8 })).rows || [] } catch (_) {}
}

onMounted(() => { loadStatus(); loadHistory() })

async function doUpload(which) {
  if(processing.active.value){ElMessage.info('项目处理使用所选确切图片；需要更换来源请返回作品。');return}
  uploading.value = which
  try {
    const r = await pickAndUpload('image/*', { maxMb: 10 })   // 官方上限 10MB
    if (r) {
      const picked = { url: r.url, name: r.name }
      if (which === 'mask') mask.value = picked
      else { base.value = picked; result.value = null; error.value = '' }
    }
  } catch (e) {
    ElMessage.error((e && e.message) || '上传失败')
  } finally { uploading.value = '' }
}

function usePreset(p) { prompt.value = p.prompt }

async function onRun() {
  if(processing.active.value)return startProject()
  const input = { function: func.value, base_image_url: base.value.url }
  if (prompt.value.trim()) input.prompt = prompt.value.trim()
  if (activeFunc.value.needMask && mask.value) input.mask_image_url = mask.value.url
  const title = '产品图处理 · ' + activeFunc.value.label
  await run({
    kind: KIND, model: IMAGE_PROCESS_MODEL,
    input, parameters: { ...params.value }, count: 1,
    title, note: prompt.value.trim().slice(0, 200), output: 'images',
    onRecharge: () => { rechargeVisible.value = true },
  })
  if (walletBar.value) walletBar.value.refresh()
  loadHistory()
}

async function startProject(){
 if(!canRun.value)return
 if(activeFunc.value.needMask){ElMessage.warning('此项目接力暂不支持额外蒙版，请选择无需蒙版的处理方式。');return}
 const options={function:func.value,label:activeFunc.value.label,prompt:prompt.value.trim(),parameters:{...params.value},model:IMAGE_PROCESS_MODEL}
 running.value=true
 try{await processing.start({mode:'official',model:IMAGE_PROCESS_MODEL,options,outputKind:'image'},async frozen=>{
  const quote=await confirmProxyCost({kind:KIND,model:frozen.options.model,parameters:frozen.options.parameters,count:1},{onRecharge:()=>{rechargeVisible.value=true}})
  return {amount:Number(quote.total)}
 },async(hooks,execution,data)=>executeImageProcessing({hooks,execution,capabilities:{
  upload:()=>uploadEphemeral(new File([data.bytes],base.value.name,{type:data.mime}),{maxMb:10}),
  submit:(uploaded,o)=>genSubmit({kind:KIND,model:o.model,input:{function:o.function,base_image_url:uploaded.url,...(o.prompt?{prompt:o.prompt}:{})},parameters:o.parameters,note:'作品图片处理'}),
  poll:id=>pollProcessingTask(async()=>(await api.get(`/api/proxy/gen/tasks/${encodeURIComponent(id)}`)).data,hooks.assertExecution,{timeout:12*60*1000})
 }}))}catch(e){if(e!=='cancel'&&e!=='close'&&e!=='recharge')ElMessage.error(e.message||'处理未完成，请核实原记录')}finally{running.value=false;walletBar.value?.refresh();loadHistory()}
}

// ---- AI 产品文案（qwen-vl 看图写） ----
const copyModel = ref(PRODUCT_COPY_MODELS[0].id)
const copyStyle = ref(PRODUCT_COPY_STYLES[0].value)
const copyBusy = ref(false)
const copyText = ref('')
const copyErr = ref('')

const activeStyle = computed(() =>
  PRODUCT_COPY_STYLES.find((s) => s.value === copyStyle.value) || PRODUCT_COPY_STYLES[0])

async function onWriteCopy() {
  if(processing.active.value){ElMessage.info('项目接力仅执行本次明确的图片处理；文案生成请从原工具独立入口发起。');return}
  if (!base.value) { ElMessage.warning('请先上传产品图'); return }
  copyErr.value = ''
  try {
    await confirmProxyCost({ kind: 'vl-image', model: copyModel.value, count: 1 },
      { onRecharge: () => { rechargeVisible.value = true } })
  } catch (e) {
    if (e === 'cancel' || e === 'recharge') return
    ElMessage.error((e && e.message) || '暂时无法开始')
    return
  }
  copyBusy.value = true
  copyText.value = ''
  try {
    const r = await vlImage({
      image_url: base.value.url, model: copyModel.value,
      system: PRODUCT_COPY_SYSTEM, user: activeStyle.value.ask,
      note: '产品文案 · ' + activeStyle.value.label,
    })
    copyText.value = (r && r.content) || ''
    if (!copyText.value) copyErr.value = '模型没有返回内容，请重试'
    else ElMessage.success('文案已生成')
  } catch (e) {
    if (isInsufficient(e)) {
      copyErr.value = '余额不足，请充值后重试'
      rechargeVisible.value = true
    } else {
      copyErr.value = (e && e.response && e.response.data && e.response.data.detail)
        || (e && e.message) || '生成失败'
    }
  } finally {
    copyBusy.value = false
    if (walletBar.value) walletBar.value.refresh()
  }
}

async function copyToClipboard() {
  try {
    await navigator.clipboard.writeText(copyText.value)
    ElMessage.success('已复制')
  } catch (_) { ElMessage.error('复制失败，请手动选中复制') }
}

// 「改图指令建议」里以「指令：」开头的行 → 一键填进左侧指令框
const suggestedPrompts = computed(() => (copyText.value || '')
  .split('\n').map((l) => l.trim())
  .filter((l) => l.startsWith('指令：') || l.startsWith('指令:'))
  .map((l) => l.replace(/^指令[：:]\s*/, ''))
  .filter(Boolean))

function applySuggestion(text) {
  func.value = 'description_edit'   // 改图指令只对「指令编辑」有意义，顺手切过去
  onFuncChange()
  prompt.value = text
  ElMessage.success('已填入「指令编辑」的指令框')
}

function reopen(row) {
  try {
    const out = JSON.parse(row.outputs || '{}')
    if (out && out.images && out.images.length) result.value = out
  } catch (_) {}
}
const statusTag = (s) => ({ success: 'success', failed: 'danger', running: 'info', pending: 'info' }[s] || 'info')
const statusLabel = (s) => ({ success: '已完成', failed: '失败', running: '处理中', pending: '排队' }[s] || s)
</script>

<template>
  <div class="ai-gen">
    <div class="head">
      <div class="h-icon"><ImagePlus :size="32" weight="fill" /></div>
      <div>
        <h2 class="h-title">{{ $t("产品图处理") }}</h2>
        <p class="h-sub">{{ $t("上传产品图，10 种处理方式一键优化；另可让 AI 看图写产品描述与卖点。") }}{{ $t(unitPrice) }}{{ $t(" 元/次，每次出 1 张") }}</p>
      </div>
    </div>

    <WalletBar ref="walletBar" />
    <ProcessingPanel :flow="processing" />

    <el-alert v-if="status && !available" type="warning" :closable="false" show-icon
      :title="$t(&quot;AI 能力暂不可用&quot;)" description="平台代理服务未开启，请稍后再试或联系客服。" style="margin-bottom:16px" />

    <div class="body">
      <!-- 左：表单 -->
      <div class="form card">
        <!-- 产品图 -->
        <div class="field">
          <label>{{ $t("产品图") }}</label>
          <div class="upload">
            <el-button :loading="uploading === 'base'" @click="doUpload('base')">
              <Upload :size="15" style="margin-right:6px" />{{ $t(base ? '重新选择' : '选择图片') }}
            </el-button>
            <span v-if="base" class="up-name">{{ $t(base.name) }}</span>
          </div>
          <div v-if="base" class="preview"><OssImage :src="base.url" :alt="$t(&quot;预览&quot;)" /></div>
          <div class="hint">{{ $t("JPG / PNG / WEBP 等，边长 512–4096 像素，不超过 10MB") }}</div>
        </div>

        <!-- 处理方式（下拉） -->
        <div class="field">
          <label>{{ $t("处理方式") }}</label>
          <el-select v-model="func" style="width:100%" @change="onFuncChange">
            <el-option v-for="f in IMAGE_PROCESS_FUNCS" :key="f.value" :label="$t(f.label)" :value="f.value" />
          </el-select>
          <div class="hint">{{ $t(activeFunc.hint) }}</div>
        </div>

        <!-- 蒙版（仅局部重绘） -->
        <div v-if="activeFunc.needMask" class="field">
          <label>{{ $t("蒙版图（白=要改的区域，黑=保持不动）") }}</label>
          <div class="upload">
            <el-button :loading="uploading === 'mask'" @click="doUpload('mask')">
              <Upload :size="15" style="margin-right:6px" />{{ $t(mask ? '重新选择' : '选择蒙版') }}
            </el-button>
            <span v-if="mask" class="up-name">{{ $t(mask.name) }}</span>
          </div>
          <div v-if="mask" class="preview"><img :src="mask.url" :alt="$t(&quot;蒙版预览&quot;)" /></div>
          <div class="hint">{{ $t("蒙版尺寸必须与产品图完全一致") }}</div>
        </div>

        <!-- 产品优化预设 -->
        <div v-if="activeFunc.presets.length" class="field">
          <label>{{ $t("产品优化预设") }}</label>
          <div class="presets">
            <el-tag v-for="p in activeFunc.presets" :key="p.label" class="preset" effect="plain"
              @click="usePreset(p)">{{ $t(p.label) }}</el-tag>
          </div>
        </div>

        <!-- 指令 -->
        <div class="field">
          <label>{{ $t(activeFunc.needPrompt ? '处理指令' : '处理指令（可选）') }}</label>
          <el-input v-model="prompt" type="textarea" :rows="3" maxlength="800" show-word-limit
            :placeholder="$t(activeFunc.needPrompt ? '一句话说明想怎么改，例：把背景换成纯白电商主图底' : '留空即用默认处理，也可写一句补充要求')" />
        </div>

        <!-- 该功能生效的参数 -->
        <div v-for="p in activeParams" :key="p.key" class="field">
          <label>{{ $t(p.label) }}</label>
          <el-slider v-if="p.type === 'slider'" v-model="params[p.key]"
            :min="p.min" :max="p.max" :step="p.step" show-input :show-input-controls="false" />
          <el-select v-else-if="p.type === 'select'" v-model="params[p.key]" style="width:100%">
            <el-option v-for="o in p.options" :key="o.value" :label="$t(o.label)" :value="o.value" />
          </el-select>
          <el-switch v-else-if="p.type === 'switch'" v-model="params[p.key]" />
          <div v-if="p.hint" class="hint">{{ $t(p.hint) }}</div>
        </div>

        <el-button type="primary" class="run" :loading="running" :disabled="!canRun" @click="onRun">
          <Sparkles :size="16" style="margin-right:6px" />
          {{ $t(running ? (progress || '处理中…') : `开始处理（${unitPrice} 元/次）`) }}
        </el-button>
        <div v-if="error" class="err">{{ $t(error) }}</div>
      </div>

      <!-- 右：结果 + 文案 + 历史 -->
      <div class="output">
        <div class="card result-card">
          <div class="card-title">{{ $t("处理结果") }}</div>
          <div v-if="running" class="placeholder"><el-icon class="is-loading"><Boxes /></el-icon> {{ $t(progress || '处理中…') }}</div>
          <template v-else-if="result && result.images && result.images.length">
            <div class="res-images">
              <div v-for="(u, i) in result.images" :key="i" class="res-img">
                <OssImage :src="u" loading="lazy" />
                <el-button size="small" @click="downloadUrl(u, '产品图-' + (i + 1) + '.png')">
                  <Download :size="14" style="margin-right:5px" />{{ $t("下载 ") }}</el-button>
              </div>
            </div>
            <el-button plain class="publish-btn" @click="publishVisible = true">
              <Send :size="15" style="margin-right:6px" />{{ $t("一键发布 ") }}</el-button>
          </template>
          <div v-else class="placeholder muted">{{ $t("上传产品图、选好处理方式，点击「开始处理」") }}</div>
        </div>

        <!-- AI 产品文案 -->
        <div class="card copy-card">
          <div class="card-title"><PenLine :size="15" style="margin-right:6px;vertical-align:-2px" />{{ $t("AI 产品文案") }}</div>
          <div class="copy-form">
            <el-select v-model="copyStyle" class="copy-sel">
              <el-option v-for="s in PRODUCT_COPY_STYLES" :key="s.value" :label="$t(s.label)" :value="s.value" />
            </el-select>
            <el-select v-model="copyModel" class="copy-sel">
              <el-option v-for="m in PRODUCT_COPY_MODELS" :key="m.id" :label="$t(m.label)" :value="m.id" />
            </el-select>
            <el-button :loading="copyBusy" :disabled="!base || !available" @click="onWriteCopy">
              {{ $t(copyBusy ? '生成中…' : '看图写文案') }}
            </el-button>
          </div>
          <div class="hint">{{ $t("读取左侧已上传的产品图，按实际用量计费、多退少补") }}</div>
          <template v-if="copyText">
            <div class="copy-out selectable">{{ $t(copyText) }}</div>
            <div class="copy-actions">
              <el-button size="small" @click="copyToClipboard">
                <Copy :size="14" style="margin-right:5px" />{{ $t("复制 ") }}</el-button>
              <el-button v-for="(t, i) in suggestedPrompts" :key="i" size="small" plain
                @click="applySuggestion(t)">
                <CornerDownLeft :size="14" style="margin-right:5px" />{{ $t("用第 ") }}{{ $t(i + 1) }}{{ $t(" 条改图 ") }}</el-button>
            </div>
          </template>
          <div v-if="copyErr" class="err">{{ $t(copyErr) }}</div>
        </div>

        <div v-if="history.length" class="card hist-card">
          <div class="card-title">{{ $t("最近处理") }}</div>
          <div v-for="r in history" :key="r.id" class="hist-row" @click="reopen(r)">
            <span class="hr-title">{{ $t(r.title || '产品图处理') }}</span>
            <el-tag size="small" :type="statusTag(r.status)" effect="light">{{ $t(statusLabel(r.status)) }}</el-tag>
            <span class="hr-time">{{ $t(r.created_at) }}</span>
          </div>
        </div>
      </div>
    </div>

    <RechargeDialog v-model="rechargeVisible" @paid="walletBar && walletBar.refresh()" />
    <PublishDialog v-if="result" v-model="publishVisible" :video="''" :images="result.images || []" />
  </div>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
.h-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center;
  justify-content: center; color: #fff; background: var(--color-category-image);  }
.h-title { font-size: var(--font-size-page-title); font-weight: 700; margin: 0; }
.h-sub { color: var(--color-text-tertiary); font-size: var(--font-size-body); margin: 2px 0 0; }
.body { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr); gap: 20px; }
@media (max-width: 900px) { .body { grid-template-columns: 1fr; } }
.card { border: 1px solid var(--color-border, #E5E7EB); border-radius: 12px; padding: 20px; background: var(--color-fill-white, #fff); }
.field { margin-bottom: 16px; }
.field > label { display: block; font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 6px; }
.hint { font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin-top: 6px; line-height: 1.6; }
.upload { display: flex; align-items: center; gap: 10px; }
.up-name { font-size: var(--font-size-meta); color: var(--color-text-tertiary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 200px; }
.preview { margin-top: 10px; }
.preview img { max-width: 100%; max-height: 180px; border-radius: 8px; border: 1px solid var(--color-border); }
.presets { display: flex; flex-wrap: wrap; gap: 8px; }
.preset { cursor: pointer; }
.preset:hover { color: var(--color-primary, #2563EB); border-color: var(--color-primary, #2563EB); }
.run { width: 100%; margin-top: 4px; }
.err { color: var(--color-error, #B53333); font-size: var(--font-size-meta); margin-top: 10px; }
.card-title { font-size: var(--font-size-card-title); font-weight: 600; margin-bottom: 14px; }
.result-card { min-height: 220px; }
.placeholder { display: flex; align-items: center; justify-content: center; gap: 8px; min-height: 160px; color: var(--color-text-secondary); }
.placeholder.muted { color: var(--color-text-tertiary); }
.res-images { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
.res-img img { width: 100%; border-radius: 8px; border: 1px solid var(--color-border); margin-bottom: 6px; }
.publish-btn { width: 100%; margin-top: 12px; }
.copy-card { margin-top: 16px; }
.copy-form { display: flex; flex-wrap: wrap; gap: 8px; }
.copy-sel { flex: 1 1 150px; min-width: 140px; }
.copy-out { margin-top: 12px; padding: 12px; border-radius: 8px; background: var(--color-fill-primary, #f7f8fa);
  font-size: var(--font-size-meta); line-height: 1.8; white-space: pre-wrap; max-height: 320px; overflow: auto; }
.selectable { user-select: text; }
.copy-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.hist-card { margin-top: 16px; }
.hist-row { display: flex; align-items: center; gap: 10px; padding: 8px 0; cursor: pointer;
  border-top: 1px solid var(--color-border-secondary, #f0f0f0); font-size: var(--font-size-meta); }
.hist-row:first-of-type { border-top: none; }
.hr-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--color-text-primary); }
.hr-time { color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-variant-numeric: tabular-nums; }
</style>
