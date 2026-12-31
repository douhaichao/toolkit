<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { creationError } from './client.mjs'
import { creationEnabled } from './features.mjs'
import { draftStore, textRanges, selectedText, previewBody, localReportFingerprint, localSelectionPayload, executeInsightPending } from './insight-client.mjs'
const props=defineProps({client:{type:Object,required:true},ownerId:[String,Number],projectId:[String,Number],reportId:[String,Number],reportVersion:[String,Number],scriptDocId:[String,Number],scriptVersionId:[String,Number],localReport:Object,deviceRef:String,verifyLocalReport:Function})
const source=ref(null), corrections=ref([]), saved=ref(null), candidate=ref(null), scripts=ref([]), doc=ref(null)
const busy=ref(false), error=ref(''), notice=ref(''), ready=ref(false)
const state=reactive({body:'',correctionId:null,markers:[],originalIndexes:[],ranges:[],goal:'',candidateBody:'',candidateId:null,chosen:[],docId:null,historical:false,disclosed:false,pending:null})
let epoch=0, store=null
const local=computed(()=>!!props.localReport)
const enabled=computed(()=>creationEnabled && !!props.ownerId && Number(props.projectId)>0 && !!props.reportId && (local.value || !!props.reportVersion))
const originalRows=computed(()=>textRanges(source.value?.originalText || ''))
const correctionRows=computed(()=>textRanges(saved.value?.body || ''))
const finalBody=computed(()=>doc.value && candidate.value ? previewBody(doc.value.currentVersion.body,candidate.value.paragraphs,[...state.chosen].sort((a,b)=>a-b)):'')
const frozen=computed(()=>busy.value || !ready.value || !!state.pending)
function persist(){if(!ready.value || !store)return false;try{store.save(JSON.parse(JSON.stringify(state)));return true}catch{error.value='本机草稿存储不可用，请复制当前编辑内容后再离开。';return false}}
watch(state,persist,{deep:true,flush:'sync'})
function reset(){Object.assign(state,{body:'',correctionId:null,markers:[],originalIndexes:[],ranges:[],goal:'',candidateBody:'',candidateId:null,chosen:[],docId:null,historical:false,disclosed:false,pending:null});source.value=null;saved.value=null;candidate.value=null;corrections.value=[];scripts.value=[];doc.value=null;error.value='';notice.value=''}
async function queryCorrections(){const r=source.value.reportRef;return props.client.corrections(props.projectId,{reportId:r.id,reportVersion:r.version,scope:r.storage_scope,deviceRef:r.device_ref || ''})}
async function initialize(){
 const turn=++epoch;ready.value=false;store=null;reset();busy.value=false
 if(!enabled.value)return
 busy.value=true
 try{
  let result
  if(local.value){
   const version=await localReportFingerprint(props.localReport)
   if(!props.deviceRef)throw Error('缺少本机设备标识，请在原设备重开报告')
   result={reportRef:{namespace:'local_insight',id:String(props.reportId),version,storage_scope:'local',device_ref:props.deviceRef},sourceFingerprint:version,originalText:props.localReport.transcript?.full_text || props.localReport.transcript?.text || '',segments:[],trust:'local_reported'}
  }else {
   try{result=await props.client.report(props.projectId,{reportId:props.reportId,reportVersion:String(props.reportVersion)})}
   catch(reportError){
    const history=await props.client.corrections(props.projectId,{reportId:props.reportId,reportVersion:String(props.reportVersion)})
    const old=history.rows[0];if(!old)throw reportError
    result={reportRef:old.reportRef,sourceFingerprint:old.sourceFingerprint,originalText:old.originalText,segments:old.originalTimes,trust:old.trust}
    if(turn===epoch)notice.value='当前报告不可作为此旧版本的证据；已载入保存的原文与校对，接力前需明确同意使用旧资料。'
   }
  }
  if(turn!==epoch)return
  source.value=result
  store=draftStore(localStorage,[props.ownerId,String(props.projectId),result.reportRef.id,result.reportRef.version,result.reportRef.device_ref || '',props.scriptDocId || '',props.scriptVersionId || ''])
  const restored=store.load()
  const [history,documents]=await Promise.all([queryCorrections(),props.client.scripts(props.projectId)])
  if(turn!==epoch)return
  corrections.value=history.rows;scripts.value=documents.rows
  saved.value=history.rows[0] || null
  if(restored){Object.assign(state,restored);if(state.correctionId)saved.value=history.rows.find(r=>r.correctionId===state.correctionId) || null}
  else if(saved.value){state.body=saved.value.body;state.markers=JSON.parse(JSON.stringify(saved.value.timeMarkers));state.correctionId=saved.value.correctionId}
  else if(!local.value){state.body=result.originalText;state.markers=JSON.parse(JSON.stringify(result.segments))}
  if(state.candidateId){const restoredCandidate=await props.client.getCandidate(props.projectId,state.candidateId);if(turn!==epoch)return;candidate.value=restoredCandidate}
  if(!restored && props.scriptDocId && scripts.value.some(d=>String(d.docId)===String(props.scriptDocId)))state.docId=Number(props.scriptDocId)
  if(state.docId){const restoredDoc=await readTarget(state.docId);if(turn!==epoch)return;doc.value=restoredDoc}
  ready.value=true
 }catch(e){if(turn===epoch)error.value=creationError(e)}finally{if(turn===epoch)busy.value=false}
}
watch(()=>[props.ownerId,props.projectId,props.reportId,props.reportVersion,props.scriptDocId,props.scriptVersionId,props.deviceRef,props.localReport?.updated_at],initialize,{immediate:true})
async function verifyLocal(){
 if(!local.value)return
 if(!props.verifyLocalReport)throw Error('只能在保存该报告的原设备核对后继续')
 const version=await props.verifyLocalReport(source.value.reportRef.id)
 if(version!==source.value.reportRef.version)throw Error('本机报告已换版或不可访问。请保留编辑，重新打开报告后核对。')
}
function selectOriginal(){state.body=selectedText(source.value.originalText,[...state.originalIndexes].sort((a,b)=>a-b).map(i=>originalRows.value[i]));state.markers=[]}
function prepareCandidate(){
 const ranges=[...state.ranges].sort((a,b)=>a-b).map(i=>correctionRows.value[i]);state.candidateBody=selectedText(saved.value.body,ranges)
 candidate.value=null;state.candidateId=null;state.chosen=[]
}
async function submit(type,payload,candidateId){
 if(!creationEnabled || busy.value || state.pending)return
 state.pending={type,payload:JSON.parse(JSON.stringify(payload)),candidateId,confirmedBody:type==='apply'?finalBody.value:null};persist();await retry()
}
async function retry(){
 if(!creationEnabled || !state.pending || busy.value)return
 const pending=JSON.parse(JSON.stringify(state.pending)), turn=epoch;busy.value=true;error.value=''
 try{
  const result=await executeInsightPending({pending,client:props.client,projectId:props.projectId,persist,verify:verifyLocal,isCurrent:()=>turn===epoch})
  if(turn!==epoch)return
  if(pending.type==='save'){saved.value=result;state.correctionId=result.correctionId;corrections.value=[result,...corrections.value.filter(r=>r.correctionId!==result.correctionId)];candidate.value=null;state.candidateId=null;state.ranges=[];notice.value='校对已保存；原始报告保持不变。'}
  if(pending.type==='candidate'){candidate.value=result;state.candidateId=result.candidateId;state.chosen=result.paragraphs.map((_,i)=>i);notice.value='人工候选已保存，请选择段落并预览完整脚本。'}
  if(pending.type==='apply'){notice.value=`已创建脚本版本 ${result.versionId || result.currentVersionId}，旧版本仍可查看。`;candidate.value=null;state.candidateId=null;state.chosen=[];doc.value=null;state.docId=null}
  state.pending=null;persist()
 }catch(e){if(turn===epoch){error.value=creationError(e);const status=e?.response?.status || e?.status;if(status && status>=400 && status<500){state.pending=null;persist()}}}finally{if(turn===epoch)busy.value=false}
}
function saveCorrection(){
 const s=source.value
 const payload={operationId:crypto.randomUUID(),reportRef:s.reportRef,sourceFingerprint:s.sourceFingerprint,expectedRevision:corrections.value[0]?.correctionRevision || 0,body:state.body,timeMarkers:state.markers}
 if(local.value)payload.localSelection=localSelectionPayload(s.originalText,[...state.originalIndexes].sort((a,b)=>a-b).map(i=>originalRows.value[i]))
 submit('save',payload)
}
function saveCandidate(){submit('candidate',{operationId:crypto.randomUUID(),correctionId:saved.value.correctionId,goal:state.goal,selectedRanges:[...state.ranges].sort((a,b)=>a-b).map(i=>{const r=correctionRows.value[i];return {start:r.start,end:r.end}}),paragraphs:state.candidateBody.split(/\n\s*\n/).filter(p=>p.trim()),allowHistorical:state.historical})}
async function readTarget(id){
 const result=await props.client.script(id)
 if(String(result.projectId)!==String(props.projectId))throw Error('目标脚本不属于当前作品')
 if(String(id)===String(props.scriptDocId) && props.scriptVersionId){
  const version=await props.client.scriptVersion(id,props.scriptVersionId)
  return {...result,currentVersionId:version.versionId,currentVersion:version}
 }
 return result
}
async function selectDoc(id){const turn=epoch;error.value='';doc.value=null;try{const result=await readTarget(id);if(turn===epoch && state.docId===id)doc.value=result}catch(e){if(turn===epoch)error.value=creationError(e)}}
function apply(){submit('apply',{operationId:crypto.randomUUID(),docId:doc.value.docId,expectedRev:doc.value.rev,parentVersionId:doc.value.currentVersionId,selectedParagraphs:[...state.chosen].sort((a,b)=>a-b),allowHistorical:state.historical,...(local.value?{localVersion:source.value.reportRef.version}:{})},candidate.value.candidateId)}
function useCorrection(id){const row=corrections.value.find(r=>r.correctionId===id);saved.value=row;state.correctionId=row.correctionId;state.body=row.body;state.markers=JSON.parse(JSON.stringify(row.timeMarkers));state.ranges=[];candidate.value=null;state.candidateId=null}
async function refreshRevisions(){const turn=epoch;try{const result=await queryCorrections();if(turn===epoch){corrections.value=result.rows;notice.value='已刷新版本信息，编辑正文仍保留。请对照历史版本后再保存。'}}catch(e){if(turn===epoch)error.value=creationError(e)}}
</script>
<template>
<section v-if="creationEnabled" class="insight-bridge" :aria-label="$t(&quot;校对与脚本接力&quot;)">
 <h3>{{ $t("校对与脚本接力") }}</h3>
 <p v-if="!enabled" class="hint">{{ $t("从作品中打开视频解析，即可保存校对并接力到该作品的脚本。当前仍可复制与下载结果。") }}</p>
 <template v-else>
  <p class="hint">{{ $t("原文保留。校对与人工候选不会调用模型或产生分析费用；应用前可预览完整脚本。") }}</p>
  <el-alert v-if="error" :title="$t(error)" type="error" :closable="false" />
  <el-alert v-if="notice" :title="$t(notice)" type="success" :closable="false" />
  <div v-if="state.pending" class="actions"><p>{{ $t("上次请求尚未确认，当前内容已保留。重试使用同一操作标识。") }}</p><el-button :loading="busy" @click="retry">{{ $t("核实并重试原请求") }}</el-button></div>
  <p v-if="busy && !source" role="status">{{ $t("正在读取报告与校对记录…") }}</p>
  <template v-if="source">
   <p v-if="local" class="boundary">{{ $t("本机来源：云端仅保存你选中的文字、校对内容及不含路径的报告版本引用，标记为“本机人工声明”。云端不验证供应商原报告。") }}</p>
   <details><summary>{{ $t("查看不可变原文与真实时间证据") }}</summary><pre>{{ $t(source.originalText) }}</pre><p v-if="!source.segments.length" class="hint">{{ $t("此处没有可验证的原始时间；可在下方明确添加人工时间。") }}</p><p v-for="(t,i) in source.segments" :key="i">{{ $t(t.startMs) }}–{{ $t(t.endMs) }}{{ $t(" 毫秒 · 原报告：") }}{{ t.text }}</p></details>
   <template v-if="local">
    <label>{{ $t("选择允许保存到作品的原文片段") }}</label>
    <el-checkbox-group v-model="state.originalIndexes" :disabled="frozen"><el-checkbox v-for="(r,i) in originalRows" :key="i" :value="i">{{ r.text }}</el-checkbox></el-checkbox-group>
    <el-button :disabled="frozen || !state.originalIndexes.length" @click="selectOriginal">{{ $t("用选段开始校对") }}</el-button>
    <el-checkbox v-model="state.disclosed" :disabled="frozen">{{ $t("同意将所选文字、校对与候选正文保存到当前账号的作品") }}</el-checkbox>
   </template>
   <div class="actions" v-if="corrections.length"><label>{{ $t("校对历史") }}</label><el-select :model-value="saved?.correctionId" :disabled="frozen" :aria-label="$t(&quot;校对历史版本&quot;)" @change="useCorrection"><el-option v-for="r in corrections" :key="r.correctionId" :value="r.correctionId" :label="$t(`校对 ${r.correctionRevision} · ${r.sourceStatus === 'current' ? '来源当前' : r.sourceStatus === 'local_reported' ? '本机声明' : '来源已变化或不可访问'}`)" /></el-select></div>
   <label for="insight-correction">{{ $t("校对正文") }}</label><el-input id="insight-correction" v-model="state.body" type="textarea" :rows="6" :disabled="frozen" />
   <details><summary>{{ $t("时间标记（毫秒；无依据时留空）") }}</summary>
    <div v-for="(t,i) in state.markers" :key="i" class="marker"><span>{{ $t(t.timeSource === 'source' ? '原报告时间' : '人工时间') }}</span><el-input-number v-model="t.startMs" :min="0" :disabled="frozen || t.timeSource==='source'" :aria-label="$t(&quot;开始毫秒&quot;)" /><el-input-number v-model="t.endMs" :min="1" :disabled="frozen || t.timeSource==='source'" :aria-label="$t(&quot;结束毫秒&quot;)" /><el-input v-model="t.text" :disabled="frozen || t.timeSource==='source'" :aria-label="$t(&quot;时间对应文字&quot;)" /><el-button :disabled="frozen" @click="state.markers.splice(i,1)">{{ $t("移除") }}</el-button></div>
    <el-button :disabled="frozen" @click="state.markers.push({startMs:0,endMs:1,text:'',timeSource:'manual'})">{{ $t("添加人工时间") }}</el-button>
   </details>
   <div class="actions"><el-button type="primary" :disabled="frozen || !state.body.trim() || (local && (!state.originalIndexes.length || !state.disclosed))" @click="saveCorrection">{{ $t("保存新校对版本") }}</el-button><el-button :disabled="frozen" @click="refreshRevisions">{{ $t("刷新版本信息，保留编辑") }}</el-button></div>
   <template v-if="saved">
    <h4>{{ $t("从已保存校对整理人工候选") }}</h4><p class="hint">{{ $t("仅选中的校对片段成为候选来源；候选正文可按新目的人工调整。保存候选不会改动脚本。") }}</p>
    <el-checkbox-group v-model="state.ranges" :disabled="frozen"><el-checkbox v-for="(r,i) in correctionRows" :key="i" :value="i">{{ r.text }}</el-checkbox></el-checkbox-group>
    <label>{{ $t("新创作目的") }}</label><el-input v-model="state.goal" :placeholder="$t(&quot;例如：向初学者解释这三个步骤&quot;)" :disabled="frozen" />
    <el-button :disabled="frozen || !state.ranges.length" @click="prepareCandidate">{{ $t("将所选片段放入候选编辑区") }}</el-button>
    <label>{{ $t("人工候选正文（空行分段）") }}</label><el-input v-model="state.candidateBody" type="textarea" :rows="5" :disabled="frozen" />
    <el-checkbox v-model="state.historical" :disabled="frozen">{{ $t("如来源已换版或不可访问，明确使用已保存的旧校对资料") }}</el-checkbox>
    <div class="actions"><el-button :disabled="frozen || !state.ranges.length || !state.goal.trim() || !state.candidateBody.trim()" @click="saveCandidate">{{ $t("保存并预览候选") }}</el-button><el-button :disabled="frozen" @click="candidate=null;state.candidateId=null;state.candidateBody='';state.chosen=[]">{{ $t("取消候选接力") }}</el-button></div>
   </template>
   <template v-if="candidate">
    <h4>{{ $t("明确选择段落并应用") }}</h4><p class="hint">{{ $t("应用会在所选脚本版本正文之后追加段落，并创建新版本。未选中的候选段落不会写入。") }}</p>
    <el-checkbox-group v-model="state.chosen" :disabled="frozen"><el-checkbox v-for="(p,i) in candidate.paragraphs" :key="i" :value="i">{{ p }}</el-checkbox></el-checkbox-group>
    <label>{{ $t("当前作品的目标脚本") }}</label><el-select v-model="state.docId" :disabled="frozen" :placeholder="$t(&quot;选择脚本&quot;)" :aria-label="$t(&quot;目标脚本&quot;)" @change="selectDoc"><el-option v-for="d in scripts" :key="d.docId" :value="d.docId" :label="d.title || `脚本 ${d.docId}`" /></el-select>
    <p v-if="!scripts.length" class="hint">{{ $t("当前作品还没有脚本，请先在作品页创建脚本，再重新打开此报告。") }}</p>
    <template v-if="doc"><h4>{{ $t("应用后的完整正文预览（基于版本 ") }}{{ $t(doc.currentVersionId) }}）</h4><pre>{{ state.pending?.confirmedBody || finalBody }}</pre><el-button type="primary" :disabled="frozen || !state.chosen.length" @click="apply">{{ $t("确认以上正文，创建脚本新版本") }}</el-button></template>
   </template>
  </template>
 </template>
</section>
</template>
<style scoped>
.insight-bridge{display:grid;gap:14px;background:#fff;border:1px solid var(--color-border-secondary,#e4e7ed);border-radius:16px;padding:20px;color:#0e1318}.insight-bridge h3{font-size:18px;margin:0}.insight-bridge h4{font-size:16px;margin:12px 0 0}.hint{color:#686b70;margin:0;line-height:1.6}.boundary{background:#f0ebff;color:#4b4d52;padding:14px;border-radius:10px}.insight-bridge pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:420px;overflow:auto;background:#f8f9fc;padding:16px;border-radius:10px;font:inherit;line-height:1.7}.actions,.marker{display:flex;gap:10px;flex-wrap:wrap;align-items:center}.marker{margin:10px 0}.marker>.el-input{flex:1;min-width:180px}.el-checkbox-group{display:grid;gap:8px}.insight-bridge :deep(.el-checkbox){height:auto;min-height:44px;margin:0;align-items:flex-start}.insight-bridge :deep(.el-checkbox__label){white-space:pre-wrap;line-height:1.6;overflow-wrap:anywhere}.insight-bridge :deep(.el-checkbox__input){margin-top:5px}.insight-bridge :deep(.el-select){min-width:230px}summary{cursor:pointer;min-height:32px;color:#6941c6}label{font-weight:600}@media(max-width:640px){.insight-bridge{padding:14px}.actions{align-items:stretch}.insight-bridge :deep(.el-select){width:100%;min-width:0}}
</style>
