<script setup>
import { computed } from 'vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  current: { type: Number, default: 0 },
  targets: { type: Object, required: true },
  canAdvanceParse: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'update:current', 'finish', 'skip'])
const previousButton = { children: '上一步', size: 'large' }
const nextButton = computed(() => ({
  children: props.current === 4 ? '完成' : '下一步',
  size: 'large',
  disabled: props.current === 0 && !props.canAdvanceParse,
}))
const scrollOptions = { block: 'center', behavior: 'auto' }

function changeCurrent(value) {
  if (props.current === 0 && value > 0 && !props.canAdvanceParse) return
  emit('update:current', value)
}

function finish() {
  emit('update:modelValue', false)
  emit('finish')
}

function skip() {
  emit('update:modelValue', false)
  emit('skip')
}
</script>

<template>
  <el-tour
    :model-value="modelValue"
    :current="current"
    :show-close="false"
    :close-on-press-escape="false"
    :target-area-clickable="false"
    :scroll-into-view-options="scrollOptions"
    @update:model-value="emit('update:modelValue', $event)"
    @update:current="changeCurrent"
    @finish="finish"
  >
    <el-tour-step
      :target="targets.parse"
      :title="$t(&quot;解析提示词&quot;)"
      :prev-button-props="previousButton"
      :next-button-props="nextButton"
    >
      <div id="dh-tour-step-parse" class="tour-copy">
        <p>{{ $t("先写下口播和动作，需要时再解析预览，引导不会自动解析。") }}</p>
        <button type="button" class="tour-skip" @click="skip">{{ $t("跳过引导") }}</button>
      </div>
    </el-tour-step>
    <el-tour-step
      :target="targets.voice"
      :title="$t(&quot;选择声音&quot;)"
      :prev-button-props="previousButton"
      :next-button-props="nextButton"
    >
      <div id="dh-tour-step-voice" class="tour-copy">
        <p>{{ $t("可使用默认配音，也可从声音面板选择现有音色或参考录音。") }}</p>
        <button type="button" class="tour-skip" @click="skip">{{ $t("跳过引导") }}</button>
      </div>
    </el-tour-step>
    <el-tour-step
      :target="targets.face"
      :title="$t(&quot;设置形象&quot;)"
      :prev-button-props="previousButton"
      :next-button-props="nextButton"
    >
      <div id="dh-tour-step-face" class="tour-copy">
        <p>{{ $t("可保持 AI 默认形象，或在形象面板中自行选择素材。") }}</p>
        <button type="button" class="tour-skip" @click="skip">{{ $t("跳过引导") }}</button>
      </div>
    </el-tour-step>
    <el-tour-step
      :target="targets.ratio"
      :title="$t(&quot;设置画幅&quot;)"
      :prev-button-props="previousButton"
      :next-button-props="nextButton"
    >
      <div id="dh-tour-step-ratio" class="tour-copy">
        <p>{{ $t("按发布场景选择画幅与清晰度，引导不会更改当前选项。") }}</p>
        <button type="button" class="tour-skip" @click="skip">{{ $t("跳过引导") }}</button>
      </div>
    </el-tour-step>
    <el-tour-step
      :target="targets.submit"
      :title="$t(&quot;确认并开始&quot;)"
      :prev-button-props="previousButton"
      :next-button-props="nextButton"
    >
      <div id="dh-tour-step-submit" class="tour-copy">
        <p>{{ $t("核对预估步骤和费用后，再由你亲自确认并开始合成。") }}</p>
        <button type="button" class="tour-skip" @click="skip">{{ $t("跳过引导") }}</button>
      </div>
    </el-tour-step>
  </el-tour>
</template>

<style scoped>
.tour-copy { color: #4B4D52; font-size: 16px; line-height: 1.6; }
.tour-copy p { margin: 0 0 12px; }
.tour-skip { min-height: 44px; padding: 0 6px; border: 0; background: transparent; color: #6941C6;
  font-size: 15px; font-weight: 600; cursor: pointer; }
.tour-skip:focus-visible { outline: 2px solid #2563EB; outline-offset: 3px; border-radius: 4px; }
</style>
