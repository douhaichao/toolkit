<script setup>
import { computed } from 'vue'
import { Copy, Download } from '../icons/index.js'
import { visibleCloudResultOutputs } from './videoCloudInsightText.js'
const props = defineProps({ job:{type:Object,required:true}, desktopUrl:{type:String,default:''} })
const emit = defineEmits(['copy','download'])
const outputs = computed(() => visibleCloudResultOutputs(props.job))
const limitations = computed(() => Array.isArray(props.job.analysis?.limitations) ? props.job.analysis.limitations.filter(Boolean) : [])
const statusText = value => ({success:'已完成',failed:'未完成',blocked:'依赖未完成',pending:'等待处理',not_requested:'未选择'})[value] || value
</script>

<template>
  <section class="cloud-results">
    <article v-for="output in outputs" :key="output.id" class="result-block">
      <div class="result-title"><h3>{{ $t(output.label) }}</h3><span>{{ $t(statusText(output.status)) }}</span></div>
      <div v-if="output.status === 'success' && output.text" class="result-text">{{ output.text }}</div>
      <p v-else class="result-error">{{ $t(statusText(output.status)) }}{{ $t("，可重新报价后重试。") }}</p>
      <button v-if="output.status === 'success' && output.text" type="button" class="text-action" @click="emit('copy',output.text,output.label)"><Copy :size="16" />{{ $t("复制") }}</button>
    </article>
    <article v-if="limitations.length" class="limitations"><h3>{{ $t("参考限制") }}</h3><ul><li v-for="item in limitations" :key="item">{{ item }}</li></ul></article>
    <button v-if="outputs.length" type="button" class="text-action" @click="emit('download')"><Download :size="16" />{{ $t("下载结果 TXT") }}</button>
    <aside class="desktop-guide">
      <strong>{{ $t("需要更细致的分镜、表情动作、镜头分析和可编辑生成提示词？") }}</strong>
      <p>{{ $t("使用 Desktop 完整分析。支持本地视频处理，官方模式无需自行配置 Key。") }}</p>
      <a v-if="desktopUrl" :href="desktopUrl" target="_blank" rel="noopener">{{ $t("下载 Windows Desktop") }}</a>
    </aside>
  </section>
</template>

<style scoped>
.cloud-results{display:grid;gap:16px}.result-block,.limitations,.desktop-guide{padding:18px;border:1px solid var(--color-border-secondary);border-radius:12px;background:var(--color-fill-white)}.result-title{display:flex;align-items:center;justify-content:space-between;gap:12px}.result-title h3,.limitations h3{margin:0;font-size: var(--font-size-card-title)}.result-title span{font-size: var(--font-size-meta);color:var(--color-text-secondary)}.result-text{font-size:var(--font-size-reading);margin:14px 0;white-space:pre-wrap;line-height:1.8}.result-error{color:var(--color-error-normal)}.text-action{display:inline-flex;align-items:center;gap:6px;border:0;background:transparent;color:var(--el-color-primary);cursor:pointer;padding:6px 0}.limitations ul{margin:10px 0 0;padding-left:20px;color:var(--color-text-secondary)}.desktop-guide{background:var(--grad-page)}.desktop-guide p{margin:6px 0}.desktop-guide a{color:var(--el-color-primary)}
</style>
