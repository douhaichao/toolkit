<script setup>
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import { ElMessageBox } from '../i18n/messages.js'
import {creationError} from './client.mjs'
import {createScriptDraftStore,createScriptOperations} from './script-drafts.mjs'
const props=defineProps({client:Object,ownerId:[Number,String],project:Object})
const emit=defineEmits(['continue'])
const docs=ref([]),selected=ref(null),versions=ref([]),text=ref(''),title=ref(''),baseRev=ref(null),parentVersion=ref(null)
const busy=ref(false),error=ref(''),saved=ref(''),pending=ref(null),conflict=ref(false),includeArchived=ref(false),compareVersion=ref(null)
const legacyKind=ref('video_rewrite'),legacyRows=ref([]),legacyPreview=ref(null),legacyNext=ref(null)
let epoch=0,context=0,store=null,operations=null,legacyEpoch=0
const scope=computed(()=>props.client?.scopeKey||props.client?.outputs?.scopeKey||globalThis.location?.origin||'local')
const ready=computed(()=>Boolean(props.ownerId&&Number.isSafeInteger(Number(props.project?.id))&&Number(props.project.id)>0))
const locked=computed(()=>busy.value||!!pending.value)
const editable=computed(()=>ready.value&&!props.project.archived_at&&!selected.value?.archivedAt)
const historical=computed(()=>versions.value.find(v=>v.versionId===Number(compareVersion.value)))
const changed=computed(()=>text.value!==(selected.value?.currentVersion?.body||''))
function persist(){if(!store)return;store.saveDraft(selected.value?.docId,{text:text.value,title:title.value,baseRev:baseRev.value,parentVersionId:parentVersion.value});saved.value='本机草稿已保留，尚未保存为版本'}
function edited(){try{persist()}catch(e){error.value=creationError(e)}}
function reset(){selected.value=null;versions.value=[];text.value='';title.value='';baseRev.value=null;parentVersion.value=null;compareVersion.value=null;legacyPreview.value=null;conflict.value=false}
async function select(id,{preserve=true}={}){
 if(preserve&&selected.value&&changed.value)persist()
 const ticket=++epoch;reset();error.value='';saved.value='';busy.value=true
 try{
  if(id){const [doc,history]=await Promise.all([props.client.getScript(id),props.client.listScriptVersions(id)]);if(ticket!==epoch)return;selected.value=doc;versions.value=history.rows||[];text.value=doc.currentVersion?.body||'';title.value=doc.title;baseRev.value=doc.rev;parentVersion.value=doc.currentVersionId;compareVersion.value=versions.value.find(v=>v.versionId!==doc.currentVersionId)?.versionId||doc.currentVersionId}
  const draft=store.draft(id);if(draft){text.value=draft.text||'';title.value=draft.title||'';baseRev.value=draft.baseRev??baseRev.value;parentVersion.value=draft.parentVersionId??parentVersion.value;saved.value='已恢复本账号未保存的草稿；可对照服务端正文'}
  pending.value=store.read().pending
 }catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}
}
async function list(){return (await props.client.listScripts(props.project.id,{includeArchived:includeArchived.value})).rows||[]}
async function reload(){const account=++context;const ticket=++epoch;legacyEpoch++;docs.value=[];legacyRows.value=[];legacyNext.value=null;reset();pending.value=null;error.value='';saved.value='';store=null;operations=null;if(!ready.value)return;busy.value=true
 try{
  const owner=props.ownerId,origin=scope.value,projectId=props.project.id
  store=createScriptDraftStore({storage:localStorage,scope:origin,ownerId:owner,projectId,currentOwner:()=>`${scope.value}|${props.ownerId}|${props.project.id}`===`${origin}|${owner}|${projectId}`?owner:null});operations=createScriptOperations(props.client,store)
  const rows=await list();if(ticket!==epoch)return;docs.value=rows
  const operation=store.read().pending;pending.value=operation
  await select(operation?.docId||rows[0]?.docId||null,{preserve:false})
 }catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(account===context)busy.value=false}
}
watch(()=>[props.ownerId,props.project?.id,scope.value],reload,{immediate:true})
onBeforeUnmount(()=>{context++;epoch++;legacyEpoch++})
async function refreshDocs(){const ticket=epoch;try{const rows=await list();if(ticket===epoch)docs.value=rows}catch(e){if(ticket===epoch)error.value=creationError(e)}}
async function completed(result,operation,account=context){
 if(account!==context)return
 if(['create','append'].includes(operation.kind))store.clearDraft(operation.docId)
 pending.value=null;conflict.value=false
 if(operation.kind==='archive'&&operation.body.archived)includeArchived.value=true
 const rows=await list();if(account!==context)return;docs.value=rows
 const nextEpoch=epoch+1;await select(result.docId||operation.docId,{preserve:false});if(account!==context||epoch!==nextEpoch)return
 saved.value=operation.kind==='import'?'已主动转入为新脚本，旧正文保持原样':operation.kind==='select'?'已选择历史版本；已有成片不变，本机未保存草稿仍保留':operation.kind==='archive'?'归档状态已保存，正文历史与原产物保留':'已保存为新版本'
}
async function run(operation){if(locked.value||!ready.value)return;const ticket=epoch,account=context;busy.value=true;error.value=''
 try{if(changed.value||!selected.value)persist();const result=await operations.run(operation);if(ticket!==epoch)return;await completed(result,operation,account)}catch(e){if(ticket===epoch){error.value=creationError(e);conflict.value=[409,422].includes(e.status??e.response?.status);saved.value='本机稿和原请求已保留，请核实保存结果'}}finally{if(account===context){busy.value=false;try{pending.value=store?.read().pending}catch{}}}
}
function save(){if(!text.value.trim()){error.value='请先输入正文';return}const operation=selected.value?{kind:'append',docId:selected.value.docId,body:{body:text.value,expectedRev:baseRev.value,parentVersionId:parentVersion.value,operation:'manual_save'}}:{kind:'create',body:{projectId:props.project.id,title:title.value.trim()||props.project.title,body:text.value}};run(operation)}
async function recover(){if(busy.value||!pending.value)return;const ticket=epoch,account=context,operation=pending.value;busy.value=true;error.value='';try{const result=await operations.recover();if(ticket===epoch)await completed(result,operation,account)}catch(e){if(ticket===epoch){error.value=creationError(e);conflict.value=[409,422].includes(e.status??e.response?.status)}}finally{if(account===context){busy.value=false;try{pending.value=store?.read().pending}catch{}}}}
async function recoverConflict(){if(!pending.value)return;const ticket=epoch,account=context;const operation=pending.value;busy.value=true;error.value=''
 try{const done=await operations.lookup();if(ticket!==epoch)return;if(done){await completed(done,operation,account);return}
  if(!operation.docId){store.pending(null);pending.value=null;conflict.value=false;legacyPreview.value=null;persist();saved.value='原请求尚未执行；已保留草稿，请调整内容或重新预览来源后保存';return}
  const [doc,history]=await Promise.all([props.client.getScript(operation.docId),props.client.listScriptVersions(operation.docId)]);if(ticket!==epoch)return
  selected.value=doc;versions.value=history.rows||[];baseRev.value=doc.rev;parentVersion.value=doc.currentVersionId;store.pending(null);pending.value=null;conflict.value=false;persist();saved.value='已读到最新版本，保留你的草稿。请对照后另存新版本；旧版本不会被覆盖。'
 }catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
async function chooseHistory(){if(!historical.value||!selected.value)return;const ticket=epoch
 try{await ElMessageBox.confirm('选择会改变本脚本的当前版本；未保存草稿仍在本机保留，已生成产物不变。','选择历史版本',{confirmButtonText:'选择这版',cancelButtonText:'继续对照'})}catch{return}
 if(ticket===epoch)run({kind:'select',docId:selected.value.docId,body:{versionId:historical.value.versionId,expectedRev:selected.value.rev}})
}
async function archive(){if(!selected.value)return;const ticket=epoch
 try{await ElMessageBox.confirm(selected.value.archivedAt?'恢复脚本编辑，历史版本保持原样。':'归档后停止编辑；不会删除正文、成片、账单或旧工具记录。本机草稿会保留。',selected.value.archivedAt?'恢复脚本':'归档脚本',{confirmButtonText:'确认',cancelButtonText:'取消'})}catch{return}
 if(ticket===epoch)run({kind:'archive',docId:selected.value.docId,body:{archived:!selected.value.archivedAt,expectedRev:selected.value.rev}})
}
async function discardDraft(){const ticket=epoch;try{await ElMessageBox.confirm('只放弃当前脚本的本机未保存修改，服务端历史不变。','采用服务端正文',{confirmButtonText:'放弃本机修改',cancelButtonText:'继续编辑'})}catch{return}if(ticket!==epoch)return;store.clearDraft(selected.value?.docId);await select(selected.value?.docId,{preserve:false})}
async function loadLegacy(more=false){const ticket=epoch;const stamp=++legacyEpoch;const kind=legacyKind.value;busy.value=true;error.value='';legacyPreview.value=null;if(!more)legacyRows.value=[]
 try{const result=await props.client.listLegacyScriptSources(kind,{limit:25,offset:more?legacyNext.value:0});if(ticket!==epoch||stamp!==legacyEpoch)return;legacyRows.value=more?[...legacyRows.value,...result.rows]:result.rows;legacyNext.value=result.nextOffset}catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
watch(legacyKind,()=>{legacyEpoch++;legacyRows.value=[];legacyPreview.value=null;legacyNext.value=null})
async function previewLegacy(row){const ticket=epoch,stamp=++legacyEpoch;busy.value=true;error.value='';try{const result=await props.client.previewLegacyScriptSource(row.source.namespace,row.source.id);if(ticket===epoch&&stamp===legacyEpoch)legacyPreview.value=result}catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
function importLegacy(){if(!legacyPreview.value)return;run({kind:'import',body:{projectId:props.project.id,source:legacyPreview.value.source,title:legacyPreview.value.title}})}
</script>
<template>
 <section class="script-panel creation-card">
  <header><div><h2>{{ $t("创作脚本") }}</h2><p>{{ $t("保留正文版本，逐版对照，再明确选择用于制作的稿件。") }}</p></div><button :disabled="locked||!ready||!!project.archived_at" @click="select(null)">{{ $t("新建脚本") }}</button></header>
  <p v-if="error" class="error" role="alert">{{ $t(error) }}</p><p v-if="saved" role="status">{{ $t(saved) }}</p>
  <div v-if="pending" class="notice"><p>{{ $t("上次") }}{{ $t({create:'创建',append:'保存',select:'版本选择',archive:'归档或恢复',import:'转入'}[pending.kind]) }}{{ $t("结果待核实，原请求已经保留。") }}</p><button data-test="recover-script" :disabled="busy" @click="recover">{{ $t("查询并重试原操作") }}</button><button v-if="conflict" data-test="resolve-conflict" :disabled="busy" @click="recoverConflict">{{ $t(pending.docId?'保留草稿，载入最新版本对照':'核实未执行后重新编辑') }}</button></div>
  <div class="toolbar"><label>{{ $t("脚本文档") }}<select :value="selected?.docId||''" :disabled="locked" @change="select(Number($event.target.value))"><option value="" disabled>{{ $t("请选择已保存脚本") }}</option><option v-for="doc in docs" :key="doc.docId" :value="doc.docId">{{ doc.title }}{{ $t(doc.archivedAt?' · 已归档':'') }}</option></select></label><label class="inline"><input v-model="includeArchived" data-test="include-archived" type="checkbox" :disabled="locked" @change="refreshDocs">{{ $t("显示已归档脚本") }}</label><button v-if="selected" data-test="archive-script" :disabled="locked||!!project.archived_at" @click="archive">{{ $t(selected.archivedAt?'恢复脚本':'归档脚本') }}</button></div>
  <p v-if="!docs.length&&!busy" class="muted">{{ $t("还没有已保存的脚本，可新建正文或主动转入旧工具记录。") }}</p>
  <label>{{ $t("脚本名称") }}<input v-model="title" :disabled="locked||!!selected||!editable" @input="edited"></label>
  <label>{{ $t("当前编辑正文") }}<textarea v-model="text" data-test="script-body" rows="10" :disabled="locked||!editable" @input="edited"/></label>
  <div class="toolbar"><button class="primary" data-test="save-script" :disabled="locked||!editable||!text.trim()" @click="save">{{ $t("保存为新版本") }}</button><button v-if="changed" :disabled="locked" @click="discardDraft">{{ $t("放弃本机修改，采用服务端正文") }}</button><button v-if="selected" :disabled="locked||!editable||changed" @click="emit('continue',{docId:selected.docId,scriptVersionId:selected.currentVersionId})">{{ $t("用当前已保存版本制作口播") }}</button></div>
  <section v-if="selected" class="history"><h3>{{ $t("正文对照") }}</h3><label>{{ $t("历史版本") }}<select v-model="compareVersion" data-test="compare-version" :disabled="locked"><option v-for="version in versions" :key="version.versionId" :value="version.versionId">{{ $t("版本 ") }}{{ $t(version.versionId) }} · {{ $t(version.versionId===selected.currentVersionId?'当前所选':version.createdAt||'历史正文') }}</option></select></label>
   <div class="comparison"><article><h4>{{ $t("所选历史版本 ") }}{{ $t(historical?.versionId) }}</h4><pre data-test="history-body">{{ historical?.body||$t("请选择历史版本") }}</pre></article><article><h4>{{ $t("服务端当前版本 ") }}{{ $t(selected.currentVersionId) }}</h4><pre data-test="server-body">{{ selected.currentVersion?.body }}</pre></article></div><p class="muted">{{ $t("上方编辑框可能含本机未保存内容。对照历史不会自动改稿或生成新内容。") }}</p><button data-test="select-history" :disabled="locked||!editable||!historical||historical.versionId===selected.currentVersionId" @click="chooseHistory">{{ $t("明确选择此历史版本") }}</button>
   <details v-if="historical?.sourceRefs?.length"><summary>{{ $t("所选版本来源") }}</summary><p v-for="(source,index) in historical.sourceRefs" :key="index">{{ $t(source.namespace) }} #{{ $t(source.id) }} · {{ $t(source.version??'正文指纹版本') }} · {{ $t(source.availability||'保存时引用') }}</p></details>
  </section>
  <section class="legacy"><h3>{{ $t("主动转入旧工具正文") }}</h3><p>{{ $t("只读取你选择的真实结果；确认后新增脚本，旧工程、原正文和账单保持原样。") }}</p><div class="toolbar"><label>{{ $t("旧工具来源") }}<select v-model="legacyKind" data-test="legacy-source" :disabled="locked"><option value="video_rewrite">{{ $t("视频二创改写正文") }}</option><option value="wb">{{ $t("内容工作台版本") }}</option><option value="hs">{{ $t("热点改写结果") }}</option><option value="ads">{{ $t("广告工程口播正文") }}</option></select></label><button data-test="load-legacy" :disabled="locked||!ready" @click="loadLegacy(false)">{{ $t("读取我的真实结果") }}</button></div>
   <p v-if="!legacyRows.length" class="muted">{{ $t("选择来源后读取记录，没有正文的记录不会列为可转入结果。") }}</p><ul><li v-for="row in legacyRows" :key="`${row.source.namespace}:${row.source.id}`"><div><strong>{{ row.title }}</strong><p>{{ row.excerpt }}</p><small>{{ $t(row.source.namespace) }} #{{ $t(row.source.id) }}{{ $t(" · 版本 ") }}{{ $t(row.source.version??'以正文指纹核验') }}</small></div><button :data-test="`preview-legacy-${row.source.id}`" :disabled="locked" @click="previewLegacy(row)">{{ $t("预览正文") }}</button></li></ul><button v-if="legacyNext!==null" :disabled="locked" @click="loadLegacy(true)">{{ $t("加载更多记录") }}</button>
   <div v-if="legacyPreview" class="notice"><h4>{{ legacyPreview.title }}</h4><pre data-test="legacy-body">{{ legacyPreview.body }}</pre><button data-test="import-legacy" :disabled="locked||!ready||!!project.archived_at" @click="importLegacy">{{ $t("确认转入为新脚本") }}</button></div>
  </section>
 </section>
</template>
<style scoped>
.script-panel{color:#0E1318;display:grid;gap:16px;font-size:16px;line-height:1.6}header,.toolbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header{justify-content:space-between}h2{font-size:24px;margin:0}h3{font-size:18px;margin:0 0 12px}h4{font-size:16px;margin:0 0 10px}p{margin:6px 0;color:#4B4D52}label{display:block;font-size:15px;font-weight:600}input,textarea,select{display:block;box-sizing:border-box;width:100%;padding:10px 12px;min-height:44px;border:1px solid #E4E7EC;border-radius:8px;font:inherit;color:#0E1318;background:#fff;margin-top:6px}textarea{resize:vertical}.toolbar>label{min-width:180px;flex:1}.inline{display:flex;align-items:center;gap:8px;font-weight:400}.inline input{width:20px;min-height:20px;margin:0}button{min-height:44px;padding:9px 14px;background:#fff;border:1px solid #E4E7EC;border-radius:8px;color:#0E1318;font-size:15px;font-weight:600;cursor:pointer}button:disabled{opacity:.5;cursor:not-allowed}.primary{background:linear-gradient(135deg,#2563EB,#9333EA);color:#fff;border:0}.muted,small{font-size:14px;color:#686B70}.error{color:#B53333;background:#FFF3F3;padding:12px;border-radius:8px}.notice{background:#FAF8FF;padding:16px;border-radius:10px}.history,.legacy{border-top:1px solid #E4E7EC;padding-top:20px}.comparison{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:12px}.comparison article{background:#F8F9FC;padding:16px;border-radius:10px;min-width:0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-family:inherit;font-size:16px;line-height:1.6;font-weight:400;max-height:360px;overflow:auto;margin:0}ul{padding:0;list-style:none}li{display:flex;gap:16px;align-items:center;justify-content:space-between;padding:12px 0;border-bottom:1px solid #E4E7EC}li>div{min-width:0;overflow-wrap:anywhere}button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid #6941C6;outline-offset:2px}@media(max-width:650px){.comparison{grid-template-columns:1fr}li{align-items:flex-start;flex-direction:column}.toolbar{align-items:stretch}}
</style>
