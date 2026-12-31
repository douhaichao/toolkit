<script setup>
// 教程只演示界面操作；点击步骤后保持静态，不会触发真实任务。
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { t } from '../../i18n/index.js'
import { Film, Image as ImageIcon, Upload, Sparkles, FileText, Play, PauseCircle, Music2 } from '../../icons/index.js'

const props = defineProps({
  title: { type: String, required: true },
  steps: { type: Array, required: true },           // [{ title, desc }]，建议 3 步：输入 / 参数 / 生成
  input: { type: String, default: 'prompt' },        // prompt | image | video | audio
  example: { type: String, default: '' },           // 输入阶段逐字打出的示例
  output: { type: String, default: 'video' },        // video | image | text | audio
  actionLabel: { type: String, default: '开始处理' },
  progressLabel: { type: String, default: '处理中' },
  resultLabel: { type: String, default: '结果展示位置' },
})

const PHASES = [2600, 1600, 2200, 2600]              // 各阶段时长（毫秒）
const motionQuery = typeof window !== 'undefined' ? window.matchMedia?.('(prefers-reduced-motion: reduce)') : null
const reduceMotion = ref(!!motionQuery?.matches)
const phase = ref(reduceMotion.value ? 3 : 0)
const elapsed = ref(0)
const paused = ref(reduceMotion.value)
let timer = null

const activeStep = computed(() => Math.min(phase.value, props.steps.length - 1))
const exampleText = computed(() => t(props.example))
const typed = computed(() => {
  if (phase.value > 0 || paused.value || reduceMotion.value) return exampleText.value
  return exampleText.value.slice(0, Math.ceil(exampleText.value.length * Math.min(1, elapsed.value / (PHASES[0] * 0.8))))
})
const progress = computed(() => (phase.value === 2 ? Math.min(1, elapsed.value / PHASES[2]) : phase.value > 2 ? 1 : 0))
const OutIcon = computed(() => ({ image: ImageIcon, text: FileText, audio: Music2 }[props.output] || Film))
const InputIcon = computed(() => ({ video: Film, audio: Music2 }[props.input] || ImageIcon))
const inputCaption = computed(() => ({ video: '视频素材占位', image: '图片素材占位', audio: '音频素材占位' }[props.input] || '示例输入'))

function tick() {
  elapsed.value += 100
  if (elapsed.value >= PHASES[phase.value]) { elapsed.value = 0; phase.value = (phase.value + 1) % PHASES.length }
}
function stopTimer() { clearInterval(timer); timer = null }
function syncTimer() {
  stopTimer()
  if (!paused.value && !reduceMotion.value) timer = setInterval(tick, 100)
}
function togglePlayback() {
  paused.value = !paused.value
  if (!paused.value) elapsed.value = 0
  syncTimer()
}
function jump(i) {
  paused.value = true
  phase.value = i === props.steps.length - 1 && i > 0 ? 3 : Math.min(i, 2)
  elapsed.value = PHASES[phase.value]
  stopTimer()
}
function motionChanged(event) {
  reduceMotion.value = event.matches
  // 关闭系统减少动效后也保持静态，交由用户决定何时继续。
  if (event.matches) { paused.value = true; phase.value = 3 }
  syncTimer()
}
watch(() => [props.title, props.input, props.output, exampleText.value], () => {
  phase.value = reduceMotion.value ? 3 : 0
  elapsed.value = 0
  paused.value = reduceMotion.value
  syncTimer()
})
onMounted(() => { syncTimer(); motionQuery?.addEventListener?.('change', motionChanged) })
onBeforeUnmount(() => { stopTimer(); motionQuery?.removeEventListener?.('change', motionChanged) })
</script>

<template>
  <section class="howto" :class="{ 'is-paused': paused || reduceMotion }" :aria-label="$t(title)">
    <header class="howto-header">
      <span class="howto-eyebrow">{{ $t("使用教程") }}</span>
      <h3 class="howto-title">{{ $t(title) }}</h3>
      <p class="howto-intro">{{ $t("跟着下方步骤填写参数，完成后在这里查看结果。") }}</p>
    </header>
    <div class="demo-toolbar">
      <span class="demo-label">{{ $t("界面示意 ") }}<span>{{ $t("· 示例占位") }}</span></span>
      <button v-if="!reduceMotion" type="button" class="demo-control" data-demo-toggle @click="togglePlayback">
        <component :is="paused ? Play : PauseCircle" :size="18" aria-hidden="true" />
        {{ $t(paused ? '继续演示' : '暂停演示') }}
      </button>
      <span v-else class="demo-static">{{ $t("静态教程 · 可点击步骤") }}</span>
    </div>
    <div class="demo" aria-hidden="true">
      <!-- 左：参数面板示意 -->
      <div class="d-panel">
        <div class="d-tabs"><i class="on" /><i /><i /></div>
        <div class="d-card" :class="{ hl: phase === 0 }">
          <div v-if="input !== 'prompt'" class="d-upload" :class="{ filled: phase > 0 || elapsed > 900 }">
            <Upload v-if="!(phase > 0 || elapsed > 900)" :size="18" />
            <component :is="InputIcon" v-else :size="18" />
          </div>
          <span class="d-caption">{{ $t(inputCaption) }}</span>
          <p class="d-text">{{ typed || (example ? '' : $t('在参数区准备你的素材')) }}<span v-if="phase === 0 && !paused && !reduceMotion" class="caret" /></p>
        </div>
        <div class="d-rows" :class="{ hl: phase === 1 }">
          <div class="d-row"><em /><b /></div>
          <div class="d-row"><em /><b class="short" /></div>
          <div class="d-row"><em /><b /></div>
        </div>
        <div class="d-btn" :class="{ hl: phase === 2 }"><Sparkles :size="14" /> {{ $t(actionLabel) }}</div>
      </div>
      <!-- 右：画布示意 -->
      <div class="d-canvas" :class="{ working: phase === 2, done: phase === 3 }">
        <div v-if="phase === 2" class="d-progress"><span>{{ $t(progressLabel) }}{{ $t(" · 演示") }}</span><i><b :style="{ transform: `scaleX(${progress})` }" /></i></div>
        <div v-else class="d-frame" :class="{ show: phase === 3 }">
          <component :is="OutIcon" :size="30" />
          <b>{{ $t(resultLabel) }}</b>
          <span>{{ $t("示例占位 · 非实际处理结果") }}</span>
        </div>
      </div>
    </div>
    <ol class="steps">
      <li v-for="(s, i) in steps" :key="s.title" :class="{ on: activeStep === i }">
        <button type="button" @click="jump(i)" :aria-current="activeStep === i ? 'step' : undefined">
          <span class="no">{{ $t(i + 1) }}</span>
          <span class="txt"><b>{{ $t(s.title) }}</b><em>{{ $t(s.desc) }}</em></span>
        </button>
      </li>
    </ol>
    <p class="howto-footnote">{{ $t("点击任一步骤可停留查看。以上仅说明操作流程，实际效果以你的处理结果为准。") }}</p>
  </section>
</template>

<style scoped>
.howto { width: min(760px, 100%); margin: 0 auto; padding: 32px 24px; display: flex; flex-direction: column; align-items: center; gap: 18px; }
.howto-header { display: grid; gap: 8px; text-align: center; }
.howto-eyebrow { color: var(--color-text-brand); font-size: var(--font-size-meta); font-weight: 600; }
.howto-title { margin: 0; font-size: var(--font-size-section-title); font-weight: 700; color: var(--color-text-primary); text-align: center; }
.howto-intro, .howto-footnote { margin: 0; color: var(--color-text-secondary); font-size: var(--font-size-meta); line-height: 1.7; }
.howto-footnote { width: 100%; color: var(--color-text-tertiary); }
.demo-toolbar { width: 100%; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin-bottom: -10px; }
.demo-label { font-size: var(--font-size-meta); font-weight: 600; color: var(--color-text-secondary); }
.demo-label span, .demo-static { font-weight: 400; font-size: var(--font-size-meta); color: var(--color-text-tertiary); }
.demo-control { min-height: 44px; display: inline-flex; align-items: center; gap: 6px; padding: 0 12px; border-radius: 999px;
  border: 1px solid var(--color-border-secondary); background: var(--color-fill-primary); color: var(--color-text-secondary); font-size: var(--font-size-meta); cursor: pointer; }
.demo-control:hover { color: var(--color-text-primary); border-color: var(--color-text-brand); }
.demo { width: 100%; display: grid; grid-template-columns: 1fr 1.25fr; gap: 12px; padding: 14px; border-radius: var(--radius-hero);
  border: 1px solid var(--color-border-secondary); background: var(--color-fill-white); box-shadow: var(--shadow-bottom); }
.d-panel { display: flex; flex-direction: column; gap: 10px; }
.d-tabs { display: flex; gap: 4px; padding: 4px; border-radius: 10px; background: var(--color-fill-primary); }
.d-tabs i { flex: 1; height: 18px; border-radius: 7px; }
.d-tabs i.on { background: var(--color-selected-bg); }
.d-card, .d-rows, .d-btn { border-radius: 12px; transition: box-shadow .2s, background-color .2s; }
.d-card { min-height: 112px; padding: 12px; background: var(--color-fill-primary); display: flex; flex-direction: column; gap: 8px; }
.d-caption { color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.d-upload { width: 52px; height: 52px; display: grid; place-items: center; border-radius: 10px; border: 1px dashed var(--dark-border-strong);
  color: var(--color-text-tertiary); transition: background-color .3s; }
.d-upload.filled { border-style: solid; background: var(--color-selected-bg); color: var(--color-text-brand); }
.d-text { margin: 0; min-height: 40px; font-size: var(--font-size-meta); line-height: 1.6; overflow-wrap: anywhere; color: var(--color-text-secondary); }
.caret { display: inline-block; width: 2px; height: 14px; margin-left: 2px; vertical-align: -2px; background: var(--color-text-brand); animation: blink 1s steps(1) infinite; }
@keyframes blink { 50% { opacity: 0; } }
.d-rows { padding: 10px 12px; background: var(--color-fill-primary); display: grid; gap: 8px; }
.d-row { display: flex; align-items: center; justify-content: space-between; }
.d-row em { width: 30%; height: 8px; border-radius: 4px; background: var(--color-text-quaternary); }
.d-row b { width: 44%; height: 18px; border-radius: 6px; background: var(--color-selected-bg); }
.d-row b.short { width: 30%; }
.d-btn { display: flex; align-items: center; justify-content: center; gap: 6px; min-height: 34px; background: var(--color-selected-bg);
  color: var(--color-text-primary); font-size: var(--font-size-meta); font-weight: 600; }
.hl { box-shadow: 0 0 0 2px var(--color-cta-bg); }
.d-btn.hl { background: var(--color-cta-bg); color: var(--color-cta-text); }
.d-canvas { position: relative; min-height: 240px; border-radius: 14px; background: var(--color-page-bg); border: 1px solid var(--color-border-secondary);
  display: grid; place-items: center; overflow: hidden; }
.d-canvas.working { background: var(--glow-brand), var(--color-page-bg); }
.d-progress { position: absolute; left: 16px; right: 16px; bottom: 16px; display: grid; gap: 8px; font-size: var(--font-size-meta); color: var(--color-text-secondary); }
.d-progress i { display: block; height: 4px; border-radius: 2px; background: var(--color-selected-bg); overflow: hidden; }
.d-progress b { display: block; height: 100%; background: var(--color-cta-bg); transform-origin: left; transition: transform .1s linear; }
.d-frame { position: absolute; inset: 14px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px;
  padding: 16px; text-align: center; border-radius: 10px; border: 1px dashed var(--color-border-secondary); color: var(--color-text-brand); font-size: var(--font-size-meta);
  background: var(--color-fill-white); transition: border-color .2s, background-color .2s; }
.d-frame.show { border-color: var(--color-text-brand); background: var(--color-selected-bg); }
.d-frame span { color: var(--color-text-secondary); }
.steps { list-style: none; margin: 0; padding: 0; width: 100%; display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; }
.steps button { width: 100%; min-height: 72px; height: 100%; display: flex; align-items: flex-start; gap: 10px; padding: 12px 14px; border-radius: var(--radius-lg);
  border: 1px solid var(--dark-border); background: transparent; color: inherit; font: inherit; text-align: left; cursor: pointer; transition: border-color .2s, background-color .2s; }
.steps .on button { border-color: var(--color-text-brand); background: var(--color-selected-bg); }
.no { display: inline-flex; align-items: center; justify-content: center; flex: none; width: 24px; height: 24px; border-radius: 50%;
  background: var(--color-fill-primary); color: var(--color-text-secondary); font-size: var(--font-size-meta); font-weight: 700; }
.steps .on .no { background: var(--color-cta-bg); color: var(--color-cta-text); }
.txt { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.txt b { font-size: var(--font-size-label); font-weight: 600; color: var(--color-text-primary); }
.txt em { font-style: normal; font-size: var(--font-size-meta); line-height: 1.5; color: var(--color-text-tertiary); }
.is-paused .caret { animation-play-state: paused; }
@media (prefers-reduced-motion: reduce) { .caret { animation: none; } .d-frame, .d-upload, .d-card, .d-rows, .d-btn, .d-progress b, .steps button { transition: none; } }
@media (max-width: 640px) { .howto { padding: 24px 16px; } .demo { grid-template-columns: 1fr; } .d-canvas { min-height: 180px; } .steps { grid-template-columns: 1fr; } }
</style>
