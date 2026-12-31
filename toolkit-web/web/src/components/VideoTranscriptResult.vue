<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useUser } from '../store'
import api from '../api'
import InsightBridge from '../creation/InsightBridge.vue'
import { creationEnabled } from '../creation/features.mjs'
import { createInsightClient } from '../creation/insight-client.mjs'
import { formatTimestamp } from './videoTranscriptText.js'

const props = defineProps({ result:{type:Object,default:()=>({})}, desktopUrl:{type:String,default:''}, reportId:[String,Number], reportVersion:[String,Number] })
defineEmits(['copy','download'])
const route=useRoute(), user=useUser()
const ownerKey=computed(()=>user.me?.id ? `${location.origin}|${user.me.id}` : '')
const bridgeClient=createInsightClient(async(method,url,data,params)=>(await api.request({method,url,data,params})).data)
const noSpeech = computed(() => props.result?.outcome === 'no_speech')
</script>

<template>
  <section class="transcript-result">
    <template v-if="noSpeech">
      <el-empty :description="$t(&quot;未识别到清晰对白，请尝试人声更清楚的视频&quot;)" />
    </template>
    <template v-else>
      <h3>{{ $t("对白全文") }}</h3>
      <div class="full-text">{{ result.full_text || $t("暂无对白内容") }}</div>
      <h3>{{ $t("对白时间轴") }}</h3>
      <div v-if="result.segments?.length" class="timeline">
        <article v-for="(row,index) in result.segments" :key="`${row.start_ms}-${index}`">
          <time>{{ $t(formatTimestamp(row.start_ms)) }}–{{ $t(formatTimestamp(row.end_ms)) }}</time>
          <p>{{ row.text }}</p>
        </article>
      </div>
      <el-empty v-else :description="$t(&quot;暂无分段时间轴&quot;)" :image-size="72" />
    </template>
    <div class="actions">
      <el-button :disabled="noSpeech" @click="$emit('copy', result.full_text || '')">{{ $t("复制全文") }}</el-button>
      <el-button @click="$emit('download')">{{ $t("下载 TXT") }}</el-button>
      <a v-if="desktopUrl" :href="desktopUrl" target="_blank" rel="noopener"><el-button type="primary">{{ $t("下载 Desktop 完整分析") }}</el-button></a>
    </div>
    <InsightBridge v-if="creationEnabled && !noSpeech" :client="bridgeClient" :owner-id="ownerKey" :project-id="route.query.creationProject" :script-doc-id="route.query.scriptDoc" :script-version-id="route.query.scriptVersion" :report-id="reportId" :report-version="reportVersion" />
    <el-alert :title="$t(&quot;需要更细致的分镜、表情动作、镜头分析和可编辑生成提示词？使用 Desktop 完整分析。支持本地视频处理，官方模式无需自行配置 Key。&quot;)" type="info" :closable="false" show-icon />
  </section>
</template>

<style scoped>
.transcript-result{display:grid;gap:16px}.transcript-result h3{margin:0}.full-text{font-size:var(--font-size-reading);white-space:pre-wrap;line-height:var(--line-height-reading);padding:18px;border-radius:12px;background:var(--color-fill-primary)}.timeline{display:grid;gap:10px}.timeline article{display:grid;grid-template-columns:170px minmax(0,1fr);gap:16px;padding:12px;border-bottom:1px solid var(--color-border-secondary)}.timeline time{color:var(--el-color-primary);font-variant-numeric:tabular-nums}.timeline p{margin:0;font-size:var(--font-size-reading);line-height:var(--line-height-reading)}.actions{display:flex;gap:10px;flex-wrap:wrap}.actions a{text-decoration:none}@media(max-width:640px){.timeline article{grid-template-columns:1fr;gap:4px}}
</style>
