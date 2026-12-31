<script setup>
// 数字人图片附件区（add-dh-image-attachments）。
//
// - 本次附件 = modelValue 的顺序，第 1 张就是「图1」。排序、移出都会 emit('remap')，
//   由页面同步改写提示词里的 @图N（mentions.js）。
// - 新选的图先进「待上传」，可逐张编辑打码，点上传才离开本机——不先传后改，
//   因为素材是永久公开直链、没有删除接口。
// - 不限张数：图库分页拉取，上传 3 路并发。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from '../../i18n/messages.js'
import { ChevronLeft, ChevronRight, X, ImagePlus, Images, Pencil, Trash2, RotateCcw } from '../../icons/index.js'
import OssImage from '../../shared/media/OssImage.vue'
import ImageEditor from './ImageEditor.vue'
import { uploadAsset, deleteAsset, listImages, probeMedia, DH_ACCEPT } from '../../dhClient'
import { pickFiles } from '../../mediaIo'

const props = defineProps({
  modelValue: { type: Array, default: () => [] },   // [{ asset_id, role, note, url, name }]
  insertEnabled: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  assertExecution: { type: Function, default: () => {} },
})
const emit = defineEmits(['update:modelValue', 'remap', 'mention'])
// Capture the mounted session's guard: an old async operation must never adopt
// a replacement prop/session while its file picker or request is pending.
const sessionGuard = props.assertExecution
let disposed = false
function assertExecution() {
  if (disposed) throw Error('附件面板已关闭')
  sessionGuard()
}
function isCurrent() {
  try { assertExecution(); return true } catch (_) { return false }
}

const IMAGE_EXT = /\.(jpe?g|png|webp|bmp)$/i
const UPLOAD_WORKERS = 3
const defaultRole = () => (props.insertEnabled ? 'insert' : 'reference')
const errText = (e, fb) => e?.response?.data?.detail || e?.message || fb

// —— 本次附件 ——
function commit(list) {
  if (!isCurrent()) return
  const before = props.modelValue.map(a => a.asset_id), after = list.map(a => a.asset_id)
  if (before.join() !== after.join()) emit('remap', { before, after })
  emit('update:modelValue', list)
}
function patch(i, fields) { commit(props.modelValue.map((a, k) => (k === i ? { ...a, ...fields } : a))) }
function move(i, step) {
  const list = [...props.modelValue], j = i + step
  if (j < 0 || j >= list.length) return
  ;[list[i], list[j]] = [list[j], list[i]]
  commit(list)
}
function remove(i) { commit(props.modelValue.filter((_, k) => k !== i)) }
function attach(row) {
  if (props.modelValue.some(a => a.asset_id === row.id)) return
  commit([...props.modelValue, { asset_id: row.id, role: defaultRole(), note: '', url: row.url, name: row.name }])
}
// 合成能力没开时只能当参考，已有的「插入」一并改掉，免得报价时被服务端拒绝
watch(() => props.insertEnabled, (on) => {
  if (!on && props.modelValue.some(a => a.role === 'insert')) commit(props.modelValue.map(a => ({ ...a, role: 'reference' })))
})

let dragFrom = -1
function startDrag(i) { dragFrom = i }
function dropOn(i) {
  if (!isCurrent()) return
  if (dragFrom < 0 || dragFrom === i) return
  const list = [...props.modelValue]
  const [item] = list.splice(dragFrom, 1)
  list.splice(i, 0, item)
  dragFrom = -1
  commit(list)
}

// —— 待上传 ——
const staged = ref([])   // { key, file, url, status: staged|uploading|failed, error, edited }
const editing = ref(null)
let stageSeq = 0
const uploading = computed(() => staged.value.some(s => s.status === 'uploading'))

function isImage(file) { return file && (/^image\//.test(file.type) || IMAGE_EXT.test(file.name || '')) }
function addFiles(files, { edit = false } = {}) {
  if (!isCurrent()) return
  const list = [...(files || [])].filter(isImage)
  if (!list.length) { ElMessage.warning('只能添加 JPG、PNG、WEBP、BMP 图片'); return }
  const items = list.map(file => ({ key: ++stageSeq, file, url: URL.createObjectURL(file), status: 'staged', error: '', edited: false }))
  staged.value = [...staged.value, ...items]
  if (edit && items.length === 1) editing.value = items[0]
}
async function chooseFiles() {
  if (!isCurrent()) return
  const files = await pickFiles(DH_ACCEPT.image)
  if (isCurrent() && files.length) addFiles(files)
}
function onDrop(event) { if (!props.disabled) addFiles(event.dataTransfer?.files) }
function onPaste(event) {
  const files = [...(event.clipboardData?.files || [])].filter(isImage)
  if (!files.length) return
  event.preventDefault()
  addFiles(files, { edit: true })
}
function unstage(item) {
  if (!isCurrent()) return
  URL.revokeObjectURL(item.url)
  staged.value = staged.value.filter(s => s !== item)
}
function onEdited({ blob, ext }) {
  if (!isCurrent()) return
  const item = editing.value
  editing.value = null
  if (!item || !staged.value.includes(item)) return
  const base = (item.file.name || 'image').replace(/\.[^.]+$/, '')
  URL.revokeObjectURL(item.url)
  item.file = new File([blob], `${base}${ext}`, { type: blob.type })
  item.url = URL.createObjectURL(item.file)
  item.edited = true
  staged.value = [...staged.value]
}

async function uploadOne(item) {
  if (!isCurrent()) return
  item.status = 'uploading'; item.error = ''
  staged.value = [...staged.value]
  try {
    const meta = await probeMedia(item.file, 'image')
    assertExecution()
    const row = await uploadAsset(item.file, 'image', { name: (item.file.name || '').replace(/\.[^.]+$/, ''), meta, assertExecution })
    assertExecution()
    item.row = row
    item.status = 'done'
  } catch (e) {
    if (!isCurrent()) return
    item.status = 'failed'; item.error = errText(e, '上传失败')
  }
}
async function uploadAll() {
  if (!isCurrent()) return
  const queue = staged.value.filter(s => s.status === 'staged' || s.status === 'failed')
  let cursor = 0
  const worker = async () => { while (cursor < queue.length && isCurrent()) await uploadOne(queue[cursor++]) }
  await Promise.all(Array.from({ length: Math.min(UPLOAD_WORKERS, queue.length) }, worker))
  if (!isCurrent()) return
  // 按选图顺序编号，而不是按谁先传完
  const done = queue.filter(s => s.status === 'done')
  if (done.length) {
    const fresh = done.filter(s => !props.modelValue.some(a => a.asset_id === s.row.id))
    commit([...props.modelValue, ...fresh.map(s => ({ asset_id: s.row.id, role: defaultRole(), note: '', url: s.row.url, name: s.row.name }))])
    library.value.rows = [...done.map(s => s.row), ...library.value.rows]
    done.forEach(s => URL.revokeObjectURL(s.url))
    staged.value = staged.value.filter(s => s.status !== 'done')
  }
  const failed = queue.filter(s => s.status === 'failed')
  if (failed.length) ElMessage.error(failed[0].error)
}

// —— 图库（以前上传过的图片，分页）——
const library = ref({ open: false, rows: [], next: 0, loading: false, loaded: false })
async function loadLibrary(more = false) {
  if (!isCurrent()) return
  const lib = library.value
  if (lib.loading) return
  lib.loading = true
  try {
    const data = await listImages(more ? lib.next : 0, 40, { assertExecution })
    assertExecution()
    lib.rows = more ? [...lib.rows, ...(data.rows || [])] : (data.rows || [])
    lib.next = data.next_before_id || 0
    lib.loaded = true
  } catch (e) { if (isCurrent()) ElMessage.error(errText(e, '图库加载失败')) }
  finally { if (isCurrent()) lib.loading = false }
}
function toggleLibrary() {
  if (!isCurrent()) return
  library.value.open = !library.value.open
  if (library.value.open && !library.value.loaded) loadLibrary()
}
async function removeFromLibrary(row) {
  if (!isCurrent()) return
  try {
    await ElMessageBox.confirm(`删除「${row.name}」？`, '确认删除', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
  } catch (_) { return }
  try {
    assertExecution()
    await deleteAsset(row.id, { assertExecution })
    assertExecution()
    library.value.rows = library.value.rows.filter(r => r.id !== row.id)
    if (props.modelValue.some(a => a.asset_id === row.id)) commit(props.modelValue.filter(a => a.asset_id !== row.id))
  } catch (e) { if (isCurrent()) ElMessage.error(errText(e, '删除失败')) }
}
const inUse = id => props.modelValue.some(a => a.asset_id === id)

onBeforeUnmount(() => { disposed = true; staged.value.forEach(s => URL.revokeObjectURL(s.url)) })
defineExpose({ addFiles })
</script>

<template>
  <div class="at" tabindex="-1" @paste="onPaste" @dragover.prevent @drop.prevent="onDrop">
    <p class="at-tip">{{ $t('截图里如有密钥、手机号、账号信息，请先点「编辑」打码；上传后的直链无法撤回。') }}</p>
    <p v-if="!insertEnabled" class="at-note-line">{{ $t('当前附件只能作为参考图交给模型；画面插入上线后可把截图原样合成进成片。') }}</p>

    <div class="at-row">
      <div v-for="(a, i) in modelValue" :key="a.asset_id" class="at-item" draggable="true"
        @dragstart="startDrag(i)" @dragover.prevent @drop.prevent.stop="dropOn(i)">
        <div class="at-thumb">
          <OssImage :src="a.url" alt="" loading="lazy" />
          <span class="at-badge">{{ $t('图{n}', { n: i + 1 }) }}</span>
        </div>
        <div v-if="insertEnabled" class="at-role" role="group" :aria-label="$t('用途')">
          <button type="button" :class="{ on: a.role === 'insert' }" :disabled="disabled" @click="patch(i, { role: 'insert' })">{{ $t('画面插入') }}</button>
          <button type="button" :class="{ on: a.role === 'reference' }" :disabled="disabled" @click="patch(i, { role: 'reference' })">{{ $t('参考生成') }}</button>
        </div>
        <span v-else class="at-role-fixed">{{ $t('参考生成') }}</span>
        <input class="at-note" :value="a.note" maxlength="80" :disabled="disabled" :placeholder="$t('备注（可空）')"
          @change="patch(i, { note: $event.target.value })" />
        <div class="at-acts">
          <button type="button" :title="$t('在提示词里插入 @图{n}', { n: i + 1 })" :disabled="disabled" @click="emit('mention', i + 1)">@</button>
          <button type="button" :title="$t('前移')" :disabled="disabled || i === 0" @click="move(i, -1)"><ChevronLeft :size="13" /></button>
          <button type="button" :title="$t('后移')" :disabled="disabled || i === modelValue.length - 1" @click="move(i, 1)"><ChevronRight :size="13" /></button>
          <button type="button" :title="$t('移出本次')" :disabled="disabled" @click="remove(i)"><X :size="13" /></button>
        </div>
      </div>
      <button type="button" class="at-add" :disabled="disabled" @click="chooseFiles">
        <ImagePlus :size="18" /><span>{{ $t('添加图片') }}</span><small>{{ $t('可多选、拖入或粘贴') }}</small>
      </button>
      <button type="button" class="at-add" :class="{ on: library.open }" :disabled="disabled" @click="toggleLibrary">
        <Images :size="18" /><span>{{ $t('从图库选') }}</span>
      </button>
    </div>

    <div v-if="staged.length" class="at-block">
      <p class="at-sub">{{ $t('待上传 {n} 张，上传前可以编辑、打码', { n: staged.length }) }}</p>
      <div class="at-row">
        <div v-for="s in staged" :key="s.key" class="at-item staged" :class="s.status">
          <div class="at-thumb"><img :src="s.url" alt="" /><span v-if="s.edited" class="at-badge">{{ $t('已编辑') }}</span></div>
          <span class="at-state">{{ $t({ staged: '待上传', uploading: '上传中…', failed: '上传失败' }[s.status] || '') }}</span>
          <div class="at-acts">
            <button type="button" :title="$t('编辑')" :disabled="s.status === 'uploading'" @click="editing = s"><Pencil :size="13" /></button>
            <button v-if="s.status === 'failed'" type="button" :title="$t('重试')" @click="uploadAll"><RotateCcw :size="13" /></button>
            <button type="button" :title="$t('不上传')" :disabled="s.status === 'uploading'" @click="unstage(s)"><X :size="13" /></button>
          </div>
        </div>
      </div>
      <el-button size="small" type="primary" :loading="uploading" :disabled="disabled" @click="uploadAll">
        {{ $t('上传 {n} 张', { n: staged.length }) }}
      </el-button>
    </div>

    <div v-if="library.open" class="at-block">
      <p class="at-sub">{{ $t('图库 · 点一下加入本次') }}</p>
      <p v-if="library.loaded && !library.rows.length" class="at-empty">{{ $t('还没有上传过图片') }}</p>
      <div class="at-grid">
        <div v-for="row in library.rows" :key="row.id" class="at-lib" :class="{ on: inUse(row.id) }" @click="attach(row)">
          <OssImage :src="row.url" alt="" loading="lazy" />
          <span class="at-lib-n">{{ row.name }}</span>
          <button type="button" class="at-lib-del" :title="$t('删除')" @click.stop="removeFromLibrary(row)"><Trash2 :size="12" /></button>
        </div>
      </div>
      <el-button v-if="library.next" size="small" :loading="library.loading" @click="loadLibrary(true)">{{ $t('加载更多') }}</el-button>
    </div>

    <ImageEditor :file="editing?.file || null" @done="onEdited" @cancel="editing = null" />
  </div>
</template>

<style scoped>
.at { outline: none; }
.at-tip { margin: 0 0 6px; font-size: var(--font-size-meta); color: var(--color-warning-normal); }
.at-note-line, .at-empty { margin: 0 0 8px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.at-row { display: flex; gap: 10px; overflow-x: auto; padding-bottom: 6px; }
.at-item { flex: 0 0 auto; width: 156px; display: flex; flex-direction: column; gap: 6px; padding: 6px;
  border-radius: 10px; border: 1px solid var(--dark-border); background: var(--dark-surface); cursor: grab; }
.at-item.staged { cursor: default; }
.at-item.failed { border-color: var(--color-error-normal); }
.at-thumb { position: relative; height: 84px; border-radius: 7px; overflow: hidden; background: rgba(0, 0, 0, .04); }
.at-thumb img { width: 100%; height: 100%; object-fit: contain; display: block; }
.at-badge { position: absolute; top: 4px; left: 4px; padding: 0 6px; border-radius: 999px; font-size: var(--font-size-meta);
  line-height: 18px; background: var(--color-text-brand); color: #fff; }
.at-role { display: flex; border: 1px solid var(--dark-border); border-radius: 7px; overflow: hidden; }
.at-role button { flex: 1; min-height: 26px; padding: 0 4px; border: 0; background: transparent; font-size: var(--font-size-meta); white-space: nowrap;
  color: var(--color-text-secondary); cursor: pointer; }
.at-role button.on { background: rgba(199, 210, 254, .35); color: var(--color-text-brand); font-weight: 600; }
.at-role-fixed, .at-state { font-size: var(--font-size-meta); color: var(--color-text-tertiary); text-align: center; }
.at-note { width: 100%; box-sizing: border-box; min-height: 26px; padding: 0 6px; border-radius: 6px;
  border: 1px solid var(--dark-border); background: transparent; font-size: var(--font-size-meta); color: var(--color-text-primary); }
.at-acts { display: flex; justify-content: space-between; }
.at-acts button { width: 26px; height: 26px; display: inline-flex; align-items: center; justify-content: center;
  border: 1px solid var(--dark-border); border-radius: 6px; background: transparent; color: var(--color-text-secondary);
  font-size: var(--font-size-meta); cursor: pointer; }
.at-acts button:disabled, .at-role button:disabled { opacity: .45; cursor: not-allowed; }
.at-add { flex: 0 0 auto; width: 156px; min-height: 120px; padding: 0 8px; display: flex; flex-direction: column; align-items: center;
  justify-content: center; gap: 4px; border: 1.5px dashed var(--dark-border); border-radius: 10px; background: transparent;
  color: var(--color-text-secondary); font-size: var(--font-size-meta); cursor: pointer; }
.at-add small { color: var(--color-text-tertiary); text-align: center; line-height: 1.4; }
.at-add.on, .at-add:hover:not(:disabled) { border-color: rgba(199, 210, 254, .8); color: var(--color-text-brand); }
.at-block { margin-top: 10px; padding-top: 10px; border-top: 1px dashed var(--dark-border); }
.at-sub { margin: 0 0 8px; font-size: var(--font-size-label); color: var(--color-text-primary); }
.at-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px; margin-bottom: 8px; }
.at-lib { position: relative; height: 92px; border-radius: 8px; overflow: hidden; border: 2px solid var(--dark-border); cursor: pointer; }
.at-lib.on { border-color: var(--color-text-brand); }
.at-lib img { width: 100%; height: 100%; object-fit: cover; display: block; }
.at-lib-n { position: absolute; left: 0; right: 0; bottom: 0; padding: 1px 4px; font-size: var(--font-size-meta); color: #fff;
  background: rgba(0, 0, 0, .5); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.at-lib-del { position: absolute; top: 3px; right: 3px; width: 20px; height: 20px; border: 0; border-radius: 5px;
  background: rgba(0, 0, 0, .45); color: #fff; cursor: pointer; display: flex; align-items: center; justify-content: center; }
</style>
