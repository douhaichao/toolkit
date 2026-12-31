<script setup>
// 附件编辑器：裁剪 + 打码，全在浏览器里完成。原图只在内存里，关掉即释放；
// 上传的是导出后的图（见 imageOps.js 顶部说明）。
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from '../../i18n/messages.js'
import { normalizeRect, clampRect, planExport, paintMasks, renderEdited } from './imageOps.js'

const props = defineProps({ file: { default: null } })
const emit = defineEmits(['done', 'cancel'])

const canvasEl = ref(null)
const mode = ref('mosaic')        // crop | mosaic | solid —— 打开就是打码，这是最常见的用途
const crop = ref(null)
const masks = ref([])
const draft = ref(null)
const exporting = ref(false)
const natural = ref({ w: 0, h: 0 })
let image = null, objectUrl = '', start = null, scale = 1

const visible = computed(() => !!props.file)
const outputText = computed(() => {
  if (!natural.value.w) return ''
  const plan = planExport(natural.value.w, natural.value.h, crop.value, [])
  return `${plan.out.w} × ${plan.out.h}`
})

function release() {
  if (objectUrl) URL.revokeObjectURL(objectUrl)
  objectUrl = ''
  image = null
  natural.value = { w: 0, h: 0 }
}

watch(() => props.file, async (file) => {
  release()
  crop.value = null; masks.value = []; draft.value = null; mode.value = 'mosaic'
  if (!file) return
  objectUrl = URL.createObjectURL(file)
  const img = new Image()
  img.src = objectUrl
  try { await img.decode() } catch (_) { ElMessage.error('图片无法读取，请换一张'); emit('cancel'); return }
  if (props.file !== file) return
  image = img
  natural.value = { w: img.naturalWidth, h: img.naturalHeight }
  await nextTick()
  draw()
})

function draw() {
  const canvas = canvasEl.value
  if (!canvas || !image) return
  const boxW = Math.min(760, (window.innerWidth || 800) - 80), boxH = Math.min(480, (window.innerHeight || 700) * 0.55)
  scale = Math.min(1, boxW / natural.value.w, boxH / natural.value.h)
  canvas.width = Math.max(1, Math.round(natural.value.w * scale))
  canvas.height = Math.max(1, Math.round(natural.value.h * scale))
  const ctx = canvas.getContext('2d')
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height)
  // 预览用与导出同一套打码函数，所见即所得
  const view = [...masks.value, ...(draft.value && mode.value !== 'crop' ? [{ ...draft.value, type: mode.value }] : [])]
  paintMasks(ctx, view.map(m => ({ type: m.type, x: m.x * scale, y: m.y * scale, w: Math.max(1, m.w * scale), h: Math.max(1, m.h * scale) })),
    (w, h) => Object.assign(document.createElement('canvas'), { width: w, height: h }))
  const area = mode.value === 'crop' && draft.value ? draft.value : crop.value
  if (area) {
    const [x, y, w, h] = [area.x * scale, area.y * scale, area.w * scale, area.h * scale]
    ctx.fillStyle = 'rgba(0,0,0,.55)'
    ctx.fillRect(0, 0, canvas.width, y)
    ctx.fillRect(0, y + h, canvas.width, canvas.height - y - h)
    ctx.fillRect(0, y, x, h)
    ctx.fillRect(x + w, y, canvas.width - x - w, h)
    ctx.setLineDash([6, 4]); ctx.strokeStyle = '#c7d2fe'; ctx.lineWidth = 2
    ctx.strokeRect(x, y, w, h)
    ctx.setLineDash([])
  }
}

function point(event) {
  const rect = canvasEl.value.getBoundingClientRect()
  const ratio = canvasEl.value.width / rect.width
  return { x: (event.clientX - rect.left) * ratio / scale, y: (event.clientY - rect.top) * ratio / scale }
}

function down(event) {
  if (!image) return
  canvasEl.value.setPointerCapture?.(event.pointerId)
  start = point(event)
  draft.value = { ...start, w: 0, h: 0 }
}
function move(event) {
  if (!start) return
  draft.value = clampRect(normalizeRect(start, point(event)), natural.value.w, natural.value.h)
  draw()
}
function up() {
  if (!start) return
  const area = draft.value
  start = null; draft.value = null
  if (area && area.w >= 4 && area.h >= 4) {
    if (mode.value === 'crop') crop.value = area
    else masks.value = [...masks.value, { ...area, type: mode.value }]
  }
  draw()
}

function undo() { masks.value = masks.value.slice(0, -1); draw() }
function reset() { crop.value = null; masks.value = []; draw() }
watch(mode, () => draw())

async function confirm() {
  if (!image || exporting.value) return
  exporting.value = true
  try {
    emit('done', await renderEdited(image, { crop: crop.value, masks: masks.value }))
    release()
  } catch (e) { ElMessage.error(e.message || '图片导出失败') }
  finally { exporting.value = false }
}

function close() { release(); emit('cancel') }
onBeforeUnmount(release)
</script>

<template>
  <el-dialog :model-value="visible" :title="$t('编辑图片')" width="min(820px, 96vw)" append-to-body
    :close-on-click-modal="false" @update:model-value="v => { if (!v) close() }">
    <p class="ie-tip">{{ $t('截图里如有密钥、手机号、账号信息，请框选打码；上传后的直链无法撤回。') }}</p>
    <div class="ie-tools">
      <el-radio-group v-model="mode" size="small">
        <el-radio-button value="mosaic">{{ $t('马赛克') }}</el-radio-button>
        <el-radio-button value="solid">{{ $t('色块') }}</el-radio-button>
        <el-radio-button value="crop">{{ $t('裁剪') }}</el-radio-button>
      </el-radio-group>
      <el-button size="small" :disabled="!masks.length" @click="undo">{{ $t('撤销打码') }}</el-button>
      <el-button size="small" :disabled="!masks.length && !crop" @click="reset">{{ $t('重置') }}</el-button>
      <span class="ie-size">{{ $t('导出尺寸') }} {{ outputText }}</span>
    </div>
    <p class="ie-how">{{ $t(mode === 'crop' ? '在图上拖出要保留的区域' : '在图上拖出要遮住的区域，可以框多处') }}</p>
    <div class="ie-stage">
      <canvas ref="canvasEl" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up" />
    </div>
    <template #footer>
      <el-button @click="close">{{ $t('取消') }}</el-button>
      <el-button type="primary" :loading="exporting" @click="confirm">{{ $t('完成编辑') }}</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.ie-tip { margin: 0 0 10px; font-size: var(--font-size-meta); color: var(--color-warning-normal); }
.ie-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ie-size { margin-left: auto; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.ie-how { margin: 8px 0; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.ie-stage { display: flex; justify-content: center; padding: 8px; border-radius: 8px; background: var(--color-bg-soft); overflow: hidden; }
.ie-stage canvas { max-width: 100%; cursor: crosshair; touch-action: none; }
</style>
