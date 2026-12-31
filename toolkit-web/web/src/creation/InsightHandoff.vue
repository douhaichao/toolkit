<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { creationEnabled } from './features.mjs'
import { parseInsightAsset, loadInsightAsset, createReportLinkStore, reportReference } from './insight-handoff.mjs'
const props=defineProps({client:Object,ownerId:String,projectId:[String,Number],assetQuery:[String,Array],report:Object,localReport:Boolean,deviceRef:String,importAsset:Function,enabled:Boolean,busy:Boolean})
const working=ref(false),error=ref(''),notice=ref(''),pending=ref(null),conflict=ref(false),latest=ref(null)
let epoch=0,alive=true
onBeforeUnmount(()=>{alive=false;epoch++})
const scope=computed(()=>JSON.stringify([props.ownerId,String(props.projectId)]))
const store=()=>createReportLinkStore(localStorage,props.ownerId,props.projectId)
const identity=()=>creationEnabled&&alive&&props.ownerId&&props.projectId ? `${scope.value}|${epoch}` : ''
watch([scope,()=>props.assetQuery],()=>{epoch++;error.value='';notice.value='';working.value=false;conflict.value=false;latest.value=null;try{pending.value=identity()?store().pending():null}catch(e){error.value=e.message}},{immediate:true})
async function load(){
 if(!identity())return
 const owner=identity();working.value=true;error.value=''
 try {const assetRef=parseInsightAsset(props.assetQuery);if(!assetRef)throw Error('未选择作品素材，请回作品明确选择');await loadInsightAsset({client:props.client,projectId:props.projectId,assetRef,identity,importAsset:props.importAsset});if(identity()===owner)notice.value='所选版本已载入；请核对解析选项并确认费用后开始。'}
 catch(e){if(identity()===owner)error.value=e.message}
 finally{if(identity()===owner)working.value=false}
}
async function send(body,owner){
 await props.client.linkReport(props.projectId,body)
 if(identity()!==owner)return
 store().complete(body.operationId);pending.value=store().pending();notice.value='原报告已关联到作品动态。原报告内容保持只读。'
}
async function link(){
 if(!identity()||working.value)return
 const owner=identity();working.value=true;error.value=''
 try{
  let body=store().pending()
  if(!body){const reportRef=await reportReference(props.report,{local:props.localReport,deviceRef:props.deviceRef});if(identity()!==owner)return;const p=await props.client.project(props.projectId);if(identity()!==owner)return;body=store().prepare(reportRef,p.rev)}
  pending.value=body;await send(body,owner)
 }catch(e){if(identity()===owner){error.value=e?.response?.data?.detail||e.message||'关联失败，原请求已保留';conflict.value=(e?.status??e?.response?.status)===409 && String(error.value).includes('作品上下文已变化')}}
 finally{if(identity()===owner)working.value=false}
}
async function inspectLatest(){const owner=identity();if(!owner)return;try{const p=await props.client.project(props.projectId);if(identity()===owner)latest.value=p}catch(e){if(identity()===owner)error.value=e.message}}
async function rebase(){
 if(!identity())return
 const owner=identity();working.value=true;error.value=''
 try{if(!latest.value)throw Error('请先核对最新作品');pending.value=store().rebase(latest.value.rev);latest.value=null;await send(pending.value,owner);conflict.value=false}
 catch(e){if(identity()===owner)error.value=e?.response?.data?.detail||e.message}
 finally{if(identity()===owner)working.value=false}
}
function track(id,local=false){if(identity())store().track(id,local)}
function captureTracker(){const originOwner=props.ownerId,originProject=props.projectId;if(!creationEnabled||!originOwner||!originProject)return null;const original=createReportLinkStore(localStorage,originOwner,originProject);return (id,local=false)=>original.track(id,local)}
watch(()=>props.report,async report=>{if(!identity()||!report||working.value||pending.value)return;try{const tracked=store().tracked();if(tracked?.id===String(report.id)&&tracked.local===props.localReport&&(!props.localReport||['success','partial_success','failed'].includes(report.status)))await link()}catch(e){error.value=e.message}},{deep:true})
defineExpose({track,link,captureTracker})
</script>
<template>
 <section v-if="creationEnabled && projectId && ownerId" class="insight-handoff" :aria-label="$t(&quot;作品解析接力&quot;)">
  <h2>{{ $t("作品解析接力") }}</h2>
  <p v-if="assetQuery">{{ $t("载入明确选中的视频版本。云素材在点击后读取，Web 将使用原上传入口；Desktop 将让你选择本机保存位置。解析仍需单独确认费用。") }}</p>
  <p v-else>{{ $t("当前没有选定作品素材。可在原工具选择输入，或回作品选择确切素材版本。") }}</p>
  <div class="handoff-actions">
   <button v-if="assetQuery" :disabled="!enabled || busy || working" @click="load">{{ $t("载入所选素材") }}</button>
   <button v-if="report || pending" :disabled="busy || working" @click="link">{{ $t(pending ? '恢复原报告关联请求' : '将这份原报告关联到作品') }}</button>
   <button v-if="pending && conflict" :disabled="busy || working" @click="inspectLatest">{{ $t("核对最新作品") }}</button>
   <button v-if="latest" :disabled="busy || working" @click="rebase">{{ $t("确认保留最新引用，追加此报告") }}</button>
  </div>
  <p v-if="latest">{{ $t("最新作品：") }}{{ latest.title }}{{ $t(" · 版本 ") }}{{ $t(latest.rev) }}{{ $t(" · 已有 ") }}{{ $t(latest.references?.length || 0) }}{{ $t(" 个引用。本次只追加所选原报告。") }}</p>
  <p v-if="error" role="alert">{{ $t(error) }}</p><p v-if="notice" role="status">{{ $t(notice) }}</p>
 </section>
</template>
<style scoped>
.insight-handoff{padding:20px;margin:16px 0;border:1px solid #ddd6ee;border-radius:12px;background:#fff;color:#4B4D52}.insight-handoff h2{font-size:18px;color:#0E1318;margin:0 0 12px}.insight-handoff p{line-height:1.6;overflow-wrap:anywhere}.handoff-actions{display:flex;gap:12px;flex-wrap:wrap}.handoff-actions button{min-height:44px;padding:10px 16px;border:1px solid #6941C6;border-radius:8px;background:#F0EBFF;color:#6941C6;font-size:15px;font-weight:600;cursor:pointer}.handoff-actions button:disabled{opacity:.5;cursor:default}.handoff-actions button:focus-visible{outline:3px solid #2563EB;outline-offset:2px}
</style>
