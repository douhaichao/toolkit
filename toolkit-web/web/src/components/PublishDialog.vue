<script setup>
// 一键发布（半自动）：选平台 → 一键复制文案并打开官方发布页 → 用户在官方页粘贴/上传/发布。
// 合规：不代发、不托管登录态；用户在平台官方页用自己账号发布。可复用于爆款文案 / AI 成片。
import { ref, computed, watch } from 'vue'
import { ElMessage } from '../i18n/messages.js'
import { Copy, ExternalLink, Download, Info, Sparkles, RotateCcw } from '../icons/index.js'
import { PUBLISH_TARGETS, TARGET_BY_ID } from '../publishTargets'
import { downloadUrl } from '../mediaIo'
import { chat, isInsufficient } from '../proxyClient'
import { confirmProxyCost } from '../proxyCost'
import { apiErr } from '../api'
import OssImage from '../shared/media/OssImage.vue'

const props = defineProps({
  modelValue: Boolean,
  title: { type: String, default: '' },
  body: { type: String, default: '' },
  tags: { type: Array, default: () => [] },
  images: { type: Array, default: () => [] },   // 配图直链（可选）
  video: { type: String, default: '' },          // 成片直链（可选）
})
const emit = defineEmits(['update:modelValue', 'recharge'])

const targetId = ref('xiaohongshu')
const target = computed(() => TARGET_BY_ID[targetId.value] || PUBLISH_TARGETS[0])
const hasMedia = computed(() => (props.images && props.images.length) || props.video)

// 文案本地态：改写会就地更新它（发布/复制都用本地态，props 保留为原稿）。
const locTitle = ref('')
const locBody = ref('')
const locTags = ref([])
const rewriting = ref(false)   // 改写进行中
const rewritten = ref(false)   // 已用 AI 去味改写过（显示「还原原稿」）
let snapshot = null            // 首次改写前的原稿快照

const hasText = computed(() => !!(locTitle.value || locBody.value || locTags.value.length))

// 拼接的「全文」：标题 + 正文 + #话题（一键粘贴用）。
const fullText = computed(() => {
  const parts = []
  if (locTitle.value) parts.push(locTitle.value)
  if (locBody.value) parts.push(locBody.value)
  if (locTags.value.length) parts.push(locTags.value.map((t) => '#' + t).join(' '))
  return parts.filter(Boolean).join('\n\n')
})

function resetState() {
  targetId.value = 'xiaohongshu'
  locTitle.value = props.title || ''
  locBody.value = props.body || ''
  locTags.value = [...(props.tags || [])]
  rewriting.value = false
  rewritten.value = false
  snapshot = null
}
watch(() => props.modelValue, (v) => { if (v) resetState() })

// —— AI 去味改写：把文案改写得更像真人随手写，去 AI 腔（复用 /api/proxy/chat）——
function parseRewrite(text) {
  if (!text) return null
  let s = String(text).trim()
  const fence = s.match(/```(?:json)?\s*([\s\S]*?)```/i)   // 去掉可能的 ```json 包裹
  if (fence) s = fence[1].trim()
  const a = s.indexOf('{'); const b = s.lastIndexOf('}')
  if (a >= 0 && b > a) s = s.slice(a, b + 1)
  try {
    const o = JSON.parse(s)
    return {
      title: typeof o.title === 'string' ? o.title : '',
      body: typeof o.body === 'string' ? o.body : '',
      tags: Array.isArray(o.tags) ? o.tags.map((t) => String(t).replace(/^#/, '').trim()).filter(Boolean) : [],
    }
  } catch (_) { return null }
}

const REWRITE_SYSTEM =
  '你是资深小红书 / 短视频博主。把用户给的这条待发布文案，改写得像真人随手写的：口语、自然、有个人语气和真实感；' +
  '去掉 AI 腔——不要「首先 / 其次 / 总而言之 / 在这个快节奏的时代 / 让我们一起」这类套话，不堆砌排比和空洞形容词，可以有轻微口头语和不完美的停顿。' +
  '保持原意、卖点与信息量，长度与原文接近；标题真实克制、不浮夸标题党。' +
  '严格只输出 JSON：{"title":"...","body":"...","tags":["..."]}，tags 不带 # 号，原文没有的字段返回空字符串或空数组，不要输出任何多余解释。'

async function humanize() {
  if (!hasText.value || rewriting.value) return
  try {
    await confirmProxyCost({ kind: 'chat', model: 'qwen-plus' }, { onRecharge: () => emit('recharge') })
  } catch (e) {
    if (e === 'cancel' || e === 'recharge') return
    ElMessage.error((e && e.message) || 'AI 能力暂不可用'); return
  }
  rewriting.value = true
  try {
    const r = await chat({
      model: 'qwen-plus', temperature: 0.9, system: REWRITE_SYSTEM,
      user: JSON.stringify({ title: locTitle.value, body: locBody.value, tags: locTags.value }),
      note: '一键发布·文案去 AI 味',
    })
    const p = parseRewrite(r && r.content)
    if (!p || !(p.title || p.body || p.tags.length)) { ElMessage.error('改写结果解析失败，请重试'); return }
    if (!rewritten.value) snapshot = { title: locTitle.value, body: locBody.value, tags: [...locTags.value] }
    if (props.title) locTitle.value = p.title || locTitle.value
    if (props.body) locBody.value = p.body || locBody.value
    if (props.tags && props.tags.length && p.tags.length) locTags.value = p.tags
    rewritten.value = true
    ElMessage.success('已改写得更像真人')
  } catch (e) {
    if (isInsufficient(e)) emit('recharge')
    else ElMessage.error(apiErr(e, '改写失败'))
  } finally { rewriting.value = false }
}

function revert() {
  if (snapshot) { locTitle.value = snapshot.title; locBody.value = snapshot.body; locTags.value = [...snapshot.tags] }
  rewritten.value = false
}

async function copy(text, label) {
  try { await navigator.clipboard.writeText(text); ElMessage.success('已复制' + (label || '')) }
  catch (_) { ElMessage.warning('复制失败，请手动选择文本') }
}

// 核心一键：有文案则复制全文 → 打开官方发布页（新标签）。
async function goPublish() {
  if (hasText.value) await copy(fullText.value, '文案')
  window.open(target.value.url, '_blank', 'noopener')
  const acts = [hasText.value && '粘贴文案', hasMedia.value && '上传素材'].filter(Boolean).join('、')
  ElMessage.success(`已打开${target.value.name}发布页${acts ? '，' + acts + '后即可发布' : ''}`)
}

function dlAll() {
  (props.images || []).forEach((u, i) => downloadUrl(u, `配图${i + 1}.png`))
  if (props.video) downloadUrl(props.video, '成片.mp4')
}
function close() { emit('update:modelValue', false) }
</script>

<template>
  <el-dialog :model-value="modelValue" :title="$t(&quot;一键发布&quot;)" width="560px" @update:model-value="close">
    <!-- 平台选择 -->
    <div class="label">{{ $t("选择平台") }}</div>
    <el-radio-group v-model="targetId" class="plats">
      <el-radio-button v-for="t in PUBLISH_TARGETS" :key="t.id" :value="t.id">{{ $t(t.name) }}</el-radio-button>
    </el-radio-group>
    <div class="hint"><Info :size="13" /> {{ $t(target.hint) }}</div>

    <!-- 文案预览 + AI 去味改写 + 分项复制（有文案才显示） -->
    <div v-if="hasText" class="block">
      <div class="blk-head"><span>{{ $t("发布文案") }}</span>
        <div class="blk-ops">
          <el-button size="small" text :loading="rewriting" @click="humanize">
            <Sparkles v-if="!rewriting" :size="13" />{{ $t(" AI 改写·去 AI 味 ") }}</el-button>
          <el-button v-if="rewritten" size="small" text @click="revert"><RotateCcw :size="13" />{{ $t(" 还原原稿") }}</el-button>
          <el-button size="small" text @click="copy(fullText, '全文')"><Copy :size="13" />{{ $t(" 复制全文") }}</el-button>
        </div>
      </div>
      <div v-if="rewritten" class="ai-tip"><Sparkles :size="12" />{{ $t(" 已改写为更自然的真人口吻，可再次改写或还原原稿") }}</div>
      <div class="preview">
        <div v-if="locTitle" class="pv-title">{{ locTitle }}</div>
        <div v-if="locBody" class="pv-body">{{ locBody }}</div>
        <div v-if="locTags.length" class="pv-tags">
          <span v-for="t in locTags" :key="t" class="tag">#{{ t }}</span>
        </div>
      </div>
    </div>

    <!-- 素材（有才显示） -->
    <div v-if="hasMedia" class="block">
      <div class="blk-head"><span>{{ $t("素材") }}</span>
        <el-button size="small" text @click="dlAll"><Download :size="13" />{{ $t(" 全部下载") }}</el-button>
      </div>
      <div class="medias">
        <OssImage v-for="(u, i) in images" :key="i" :src="u" class="thumb" loading="lazy" />
        <video v-if="video" :src="video" class="thumb" />
      </div>
    </div>

    <!-- 步骤引导 -->
    <div class="steps">
      <span class="step"><b>1</b>{{ $t(" 点下方按钮，") }}{{ $t(hasText ? '自动复制文案并' : '') }}{{ $t("打开") }}{{ $t(target.name) }}{{ $t("发布页") }}</span>
      <span class="step"><b>2</b> {{ $t(hasMedia ? '上传素材（可先点上方「全部下载」）' : '上传你的图片 / 视频') }}</span>
      <span class="step"><b>3</b> {{ $t(hasText ? '粘贴文案' : '填写文案') }}{{ $t("，按平台要求加「AI 生成」标识，点发布") }}</span>
    </div>
    <el-alert type="info" :closable="false" show-icon class="note"
      :title="$t(&quot;内容由你在平台官方页面用自己的账号发布，平台账号与登录由你掌握，我们不代发、不保存你的平台密码。&quot;)" />

    <template #footer>
      <el-button @click="close">{{ $t("关闭") }}</el-button>
      <el-button type="primary" @click="goPublish">
        <ExternalLink :size="15" style="margin-right:6px" />{{ $t("复制文案并打开") }}{{ $t(target.name) }}{{ $t("发布页 ") }}</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.label { font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 8px; }
.plats { flex-wrap: wrap; }
.hint { display: flex; align-items: center; gap: 5px; font-size: var(--font-size-meta); color: var(--color-text-tertiary); margin: 8px 0 4px; }
.block { border: 1px solid var(--color-border, #E5E7EB); border-radius: 10px; padding: 12px; margin-top: 12px; }
.blk-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: var(--font-size-label); font-weight: 600;
  color: var(--color-text-secondary); margin-bottom: 8px; }
.blk-ops { display: flex; align-items: center; gap: 2px; flex-wrap: wrap; }
.ai-tip { display: flex; align-items: center; gap: 5px; font-size: var(--font-size-meta); color: #5645A1;
  background: #F0EDFA; border-radius: 6px; padding: 4px 8px; margin-bottom: 8px; }
.preview { font-size: var(--font-size-body); line-height: 1.7; max-height: 220px; overflow: auto; }
.pv-title { font-weight: 600; margin-bottom: 6px; }
.pv-body { white-space: pre-wrap; color: var(--color-text-primary); }
.pv-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.tag { font-size: var(--font-size-meta); color: #2C84DB; background: #EEF5FC; border-radius: 999px; padding: 1px 8px; }
.medias { display: flex; flex-wrap: wrap; gap: 8px; }
.thumb { width: 72px; height: 72px; object-fit: cover; border-radius: 8px; border: 1px solid var(--color-border); }
.steps { display: flex; flex-direction: column; gap: 6px; margin: 14px 0 10px; }
.step { font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.step b { display: inline-flex; width: 18px; height: 18px; margin-right: 6px; border-radius: 50%;
  background: var(--grad-primary); color: #fff; font-size: var(--font-size-meta); align-items: center; justify-content: center;
  vertical-align: middle; }
.note { margin-top: 4px; }
</style>
