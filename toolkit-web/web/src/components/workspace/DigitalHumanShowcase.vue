<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Film, Play, RotateCcw, TriangleAlert } from '../../icons/index.js'

const props = defineProps({ samples: { type: Array, default: () => [] } })
const availableSamples = computed(() => props.samples.filter(sample => typeof sample.video === 'string' && sample.video))
const selectedKey = ref('')
const selected = computed(() => availableSamples.value.find(sample => sample.key === selectedKey.value) || availableSamples.value[0])
const player = ref(null)
const failed = ref(false)
const attempt = ref(0)
const posterErrors = ref({})
const state = ref('ready')

function pausePlayer() { player.value?.pause() }
function selectSample(sample) {
  if (sample.key === selected.value?.key) return
  pausePlayer()
  selectedKey.value = sample.key
}
function retrySample() {
  failed.value = false
  state.value = 'ready'
  attempt.value += 1
}
watch(() => selected.value?.key, () => { failed.value = false; state.value = 'ready'; attempt.value = 0 })
onBeforeUnmount(pausePlayer)
</script>

<template>
  <section class="dh-showcase" :aria-label="$t(&quot;数字人成片样片与使用教程&quot;)">
    <header class="showcase-heading">
      <span class="showcase-eyebrow">{{ $t("平台样片") }}</span>
      <h3>{{ $t("先看看合成效果") }}</h3>
      <p>{{ $t("选择一个已有样片，播放查看人物口型、声音与画面。") }}</p>
    </header>

    <template v-if="selected">
      <div class="sample-player">
        <video v-show="!failed" :key="`${selected.key}:${attempt}`" ref="player"
          :src="selected.video" :poster="posterErrors[selected.key] ? undefined : selected.poster"
          :aria-label="$t('平台样片：{name}', { name: $t(selected.title) })" controls playsinline preload="metadata"
          @error="failed = true" @waiting="state = 'loading'" @canplay="state = 'ready'"
          @play="state = 'playing'" @pause="state = 'ready'" @ended="state = 'ready'">{{ $t(" 当前浏览器无法播放此样片，请使用支持视频播放的浏览器。 ") }}</video>
        <div v-if="failed" class="sample-unavailable" role="alert">
          <TriangleAlert :size="28" aria-hidden="true" />
          <b>{{ $t("样片暂时无法播放") }}</b>
          <p>{{ $t("可以重新加载或切换其他样片，仍可按下方教程开始创作。") }}</p>
          <button type="button" data-retry-sample @click="retrySample"><RotateCcw :size="18" aria-hidden="true" />{{ $t("重新加载") }}</button>
        </div>
      </div>
      <div class="sample-caption">
        <div><strong>{{ $t(selected.title) }}</strong><span>{{ $t(selected.tag) }}</span></div>
        <span v-if="!failed" class="playback-state" role="status">{{ $t(state === 'loading' ? '正在缓冲…' : state === 'playing' ? '样片播放中' : '点击视频播放') }}</span>
      </div>
      <div class="sample-options" role="group" :aria-label="$t(&quot;选择平台样片&quot;)">
        <button v-for="sample in availableSamples" :key="sample.key" type="button" class="sample-option" data-sample-option
          :class="{ selected: selected.key === sample.key }" :aria-pressed="selected.key === sample.key" @click="selectSample(sample)">
          <span class="sample-thumb" aria-hidden="true">
            <img v-if="sample.poster && !posterErrors[sample.key]" :src="sample.poster" :style="{ objectPosition: sample.posterPosition || 'center 28%' }" alt="" loading="lazy" @error="posterErrors[sample.key] = true" />
            <Film v-else :size="24" />
            <Play class="sample-play" :size="16" />
          </span>
          <span class="sample-option-label"><b>{{ $t(sample.title) }}</b><span>{{ $t(sample.tag) }}</span></span>
        </button>
      </div>
      <p class="sample-note">{{ $t("以上为平台已有合成样片，仅供效果参考。你的成片会在合成完成后显示在这里。") }}</p>
    </template>
    <div v-else class="sample-placeholder">
      <Film :size="32" aria-hidden="true" />
      <b>{{ $t("样片展示位") }}</b>
      <p>{{ $t("暂无可用样片，可按下方教程准备你的第一条数字人口播。") }}</p>
    </div>

    <section class="quick-guide" :aria-label="$t(&quot;开始数字人创作的三个步骤&quot;)">
      <h4>{{ $t("从文案到成片") }}</h4>
      <ol>
        <li><span>1</span><div><b>{{ $t("写文案，确认解析") }}</b><p>{{ $t("在参数区填写台词和画面要求，点击解析并核对结果。") }}</p></div></li>
        <li><span>2</span><div><b>{{ $t("选声音、形象与画幅") }}</b><p>{{ $t("按需调整参数，也可以沿用当前默认设置。") }}</p></div></li>
        <li><span>3</span><div><b>{{ $t("确认报价，开始合成") }}</b><p>{{ $t("查看费用后提交，完成后在此预览和下载成片。") }}</p></div></li>
      </ol>
    </section>
  </section>
</template>

<style scoped>
.dh-showcase { width: min(760px, 100%); margin: 0 auto; padding: 28px 24px; }
.showcase-heading { margin-bottom: 18px; }
.showcase-eyebrow { color: var(--color-text-brand); font-size: var(--font-size-meta); font-weight: 600; }
.showcase-heading h3 { margin: 8px 0; font-size: var(--font-size-section-title); font-weight: 700; color: var(--color-text-primary); }
.showcase-heading p, .sample-note, .sample-unavailable p, .sample-placeholder p { margin: 0; color: var(--color-text-secondary); font-size: var(--font-size-meta); line-height: 1.7; }
.sample-player { overflow: hidden; border-radius: var(--radius-hero); border: 1px solid var(--color-border-secondary); background: var(--color-page-bg); }
.sample-player video { display: block; width: 100%; height: clamp(240px, 36vh, 360px); object-fit: contain; }
.sample-unavailable, .sample-placeholder { min-height: 240px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; padding: 28px; text-align: center; color: var(--color-text-secondary); }
.sample-unavailable b, .sample-placeholder b { color: var(--color-text-primary); font-size: var(--font-size-card-title); }
.sample-unavailable button { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 44px; padding: 0 16px;
  border: 1px solid var(--color-border-secondary); border-radius: 999px; color: var(--color-text-primary); background: var(--color-fill-primary); cursor: pointer; }
.sample-caption { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin: 14px 0; }
.sample-caption > div { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.sample-caption strong { color: var(--color-text-primary); font-size: var(--font-size-label); font-weight: 600; }
.sample-caption span { color: var(--color-text-tertiary); font-size: var(--font-size-meta); }
.sample-options { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.sample-option { min-width: 0; overflow: hidden; display: flex; flex-direction: column; padding: 0; text-align: left; color: var(--color-text-secondary);
  border: 1px solid var(--color-border-secondary); border-radius: var(--radius-lg); background: var(--color-fill-white); cursor: pointer; }
.sample-option:hover, .sample-option.selected { border-color: var(--color-text-brand); }
.sample-option.selected { background: var(--color-selected-bg); }
.sample-thumb { position: relative; display: grid; place-items: center; width: 100%; height: 72px; overflow: hidden; background: var(--color-fill-primary); color: var(--color-text-tertiary); }
.sample-thumb img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.sample-play { position: absolute; bottom: 6px; right: 6px; box-sizing: content-box; padding: 4px; border-radius: 50%; background: var(--color-fill-white); color: var(--color-text-primary); }
.sample-option-label { display: grid; gap: 4px; padding: 10px; overflow-wrap: anywhere; }
.sample-option-label b { color: var(--color-text-primary); font-size: var(--font-size-meta); font-weight: 600; }
.sample-option-label span { color: var(--color-text-tertiary); font-size: var(--font-size-meta); font-weight: 400; }
.sample-note { margin-top: 12px; color: var(--color-text-tertiary); }
.sample-placeholder { border: 1px dashed var(--color-border-secondary); border-radius: var(--radius-hero); background: var(--color-fill-white); }
.quick-guide { margin-top: 22px; padding-top: 18px; border-top: 1px solid var(--color-border-secondary); }
.quick-guide h4 { margin: 0 0 14px; color: var(--color-text-primary); font-size: var(--font-size-label); font-weight: 600; }
.quick-guide ol { display: grid; gap: 12px; margin: 0; padding: 0; list-style: none; }
.quick-guide li { display: flex; align-items: flex-start; gap: 10px; }
.quick-guide li > span { display: grid; place-items: center; flex: none; width: 26px; height: 26px; border-radius: 50%; background: var(--color-selected-bg); color: var(--color-text-brand); font-size: var(--font-size-meta); font-weight: 600; }
.quick-guide b { color: var(--color-text-primary); font-size: var(--font-size-label); font-weight: 600; }
.quick-guide p { margin: 4px 0 0; color: var(--color-text-tertiary); font-size: var(--font-size-meta); line-height: 1.6; }
@media (max-width: 640px) { .dh-showcase { padding: 24px 16px; } .sample-options { grid-template-columns: repeat(2, minmax(0, 1fr)); } .sample-thumb { height: 84px; } }
</style>
