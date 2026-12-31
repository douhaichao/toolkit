<script setup>
// 「镜头 × 图片」对照表：扣费前让用户核对每镜放哪几张插入图、用什么版式。
// 分配规则只在服务端（app/tools/digital_human/shots.py）——这里只展示与手动微调，
// 改动后由页面把确认状态清掉，再次确认才可报价。
import { computed } from 'vue'
import OssImage from '../../shared/media/OssImage.vue'

const props = defineProps({
  shots: { type: Array, default: () => [] },
  unassigned: { type: Array, default: () => [] },
  hints: { type: Array, default: () => [] },
  attachments: { type: Array, default: () => [] },   // 本次附件，第 n 个就是「图n」
  constraints: { type: Array, default: () => [] },   // 服务端在报价里返回的「系统追加的画面约束」
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['update'])

const LAYOUTS = [
  { value: 'pip_top', label: '顶部卡片' },
  { value: 'split', label: '上半屏通栏' },
  { value: 'fullscreen', label: '全屏切入' },
]
const NOWHERE = 'none'
const indexOf = label => Number(String(label).replace(/^图/, ''))
const urlOf = label => props.attachments[indexOf(label) - 1]?.url || ''
const hasImages = computed(() => props.shots.some(s => s.images?.length) || props.unassigned.length)
const framed = computed(() => props.shots.some(s => s.images?.length && s.layout !== 'fullscreen'))
const timeText = s => (s.start != null && s.end != null ? `${s.start}–${s.end}s` : '')

function place(label, target) {
  const shots = props.shots.map(s => ({ ...s,
    images: (s.images || []).filter(x => x !== label), auto_images: (s.auto_images || []).filter(x => x !== label) }))
  let unassigned = props.unassigned.filter(x => x !== label)
  if (target === NOWHERE) unassigned = [...unassigned, label]
  else {
    const shot = shots.find(s => s.index === Number(target))
    shot.images = [...shot.images, label]
    shot.layout = shot.layout || 'pip_top'
  }
  for (const s of shots) if (!s.images.length) s.layout = null
  emit('update', { shots, unassigned })
}
function setLayout(index, layout) {
  emit('update', { shots: props.shots.map(s => (s.index === index ? { ...s, layout } : s)), unassigned: props.unassigned })
}
</script>

<template>
  <div class="st">
    <p class="st-title">{{ $t('镜头与图片') }}</p>
    <div v-for="s in shots" :key="s.index" class="st-row">
      <div class="st-head">
        <b>{{ $t('第{n}镜', { n: s.index }) }}</b>
        <span v-if="timeText(s)" class="st-time">{{ timeText(s) }}</span>
        <el-select v-if="s.images && s.images.length" :model-value="s.layout" size="small" class="st-layout"
          :disabled="disabled" :aria-label="$t('版式')" @update:model-value="v => setLayout(s.index, v)">
          <el-option v-for="l in LAYOUTS" :key="l.value" :value="l.value" :label="$t(l.label)" />
        </el-select>
      </div>
      <p v-if="s.line" class="st-text"><em>{{ $t('台词') }}</em>{{ s.line }}</p>
      <p v-if="s.action" class="st-text"><em>{{ $t('动作') }}</em>{{ s.action }}</p>
      <div v-if="s.images && s.images.length" class="st-imgs">
        <div v-for="label in s.images" :key="label" class="st-img">
          <OssImage v-if="urlOf(label)" :src="urlOf(label)" alt="" />
          <span class="st-badge">{{ $t('图{n}', { n: indexOf(label) }) }}<i v-if="(s.auto_images || []).includes(label)">{{ $t('自动') }}</i></span>
          <el-select :model-value="String(s.index)" size="small" :disabled="disabled" :aria-label="$t('移到')"
            @update:model-value="v => place(label, v)">
            <el-option v-for="t in shots" :key="t.index" :value="String(t.index)" :label="$t('第{n}镜', { n: t.index })" />
            <el-option :value="NOWHERE" :label="$t('不放进成片')" />
          </el-select>
        </div>
      </div>
    </div>

    <div v-if="unassigned.length" class="st-row st-un">
      <div class="st-head"><b>{{ $t('未分配') }}</b><span class="st-time">{{ $t('不会出现在成片中') }}</span></div>
      <div class="st-imgs">
        <div v-for="label in unassigned" :key="label" class="st-img">
          <OssImage v-if="urlOf(label)" :src="urlOf(label)" alt="" />
          <span class="st-badge">{{ $t('图{n}', { n: indexOf(label) }) }}</span>
          <el-select :model-value="NOWHERE" size="small" :disabled="disabled" :aria-label="$t('放到')"
            @update:model-value="v => place(label, v)">
            <el-option v-for="t in shots" :key="t.index" :value="String(t.index)" :label="$t('第{n}镜', { n: t.index })" />
            <el-option :value="NOWHERE" :label="$t('不放进成片')" />
          </el-select>
        </div>
      </div>
    </div>

    <p v-for="h in hints" :key="h" class="st-hint">{{ $t(h) }}</p>
    <template v-if="hasImages && framed">
      <p class="st-hint">{{ $t('有图片以顶部卡片或上半屏插入时，系统会要求人物站在画面下方、头顶留白：') }}</p>
      <p v-for="c in constraints" :key="c" class="st-cons">{{ c }}</p>
    </template>
  </div>
</template>

<style scoped>
.st { display: flex; flex-direction: column; gap: 8px; margin: 8px 0; }
.st-title { margin: 0; font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-primary); }
.st-row { padding: 8px 10px; border-radius: 8px; border: 1px solid var(--dark-border); }
.st-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.st-head b { font-size: var(--font-size-label); color: var(--color-text-primary); }
.st-time { font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.st-layout { width: 128px; margin-left: auto; }
.st-text { margin: 4px 0 0 !important; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.st-text em { font-style: normal; margin-right: 6px; color: var(--color-text-tertiary); }
.st-imgs { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
.st-img { width: 120px; display: flex; flex-direction: column; gap: 4px; }
.st-img img { width: 100%; height: 68px; object-fit: contain; border-radius: 6px; background: rgba(0, 0, 0, .04); }
.st-badge { font-size: var(--font-size-meta); color: var(--color-text-brand); }
.st-badge i { font-style: normal; margin-left: 4px; color: var(--color-text-tertiary); }
.st-un { border-style: dashed; }
.st-hint { margin: 0 !important; font-size: var(--font-size-meta); color: var(--color-warning-normal) !important; }
.st-cons { margin: 0 !important; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
</style>
