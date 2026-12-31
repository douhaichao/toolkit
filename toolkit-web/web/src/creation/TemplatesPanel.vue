<template>
  <section class="ct-panel" :aria-label="$t(&quot;模板与频道品牌&quot;)">
    <header class="ct-section-heading"><div><h2>{{ $t("模板与频道品牌") }}</h2><p class="ct-help">{{ $t("为当前作品制作封面或手动图文卡片。预览与导出使用同一批真实 PNG。") }}</p></div><button data-test="refresh-templates" :disabled="locked" @click="refresh">{{ $t("刷新记录") }}</button></header>
    <p v-if="error" role="alert" class="ct-error">{{ $t(error) }}</p><p v-if="notice" role="status" class="ct-notice">{{ $t(notice) }}</p>
    <p v-if="persistenceWarning" role="alert" class="ct-notice">{{ $t(persistenceWarning) }}</p><p v-if="draftWarning" role="alert" class="ct-notice">{{ $t(draftWarning) }}</p>
    <section v-if="pending.length" class="ct-card"><h3>{{ $t("有待确认的操作") }}</h3><p>{{ $t("连接中断后的原始请求已保留，请先恢复结果；恢复不会覆盖当前编辑草稿。") }}</p><div v-for="item in pending" :key="item.body.operationId" class="ct-actions"><span>{{ $t(operationLabel(item.kind)) }}</span><button :disabled="locked" @click="recover(item)">{{ $t("查询／重试原操作") }}</button></div></section>
    <p v-if="loading" role="status">{{ $t("正在读取本人模板与版式…") }}</p>
    <template v-else>
      <TemplatePicker :recipes="catalog.recipes || []" :templates="templates" :samples="samples" :disabled="locked || archived || hasPendingSave" :unavailable-reason="catalog.unavailableReason" @choose="create" @archive="archiveTemplate" />
      <section class="ct-card"><h3>{{ $t("继续编辑") }}</h3><p v-if="!layouts.length" class="ct-help">{{ $t("当前作品还没有版式。选择上方模板开始。") }}</p><div class="ct-actions"><button v-for="row in layouts" :key="row.id" :data-test="`open-layout-${row.id}`" :aria-current="saved?.id===row.id?'true':undefined" :disabled="locked" @click="open(row.id)">#{{ $t(row.id) }} · {{ row.name }}{{ $t(" · 修订 ") }}{{ $t(row.revision) }}{{ $t(saved?.id===row.id?' · 当前编辑':'') }}</button></div><p v-if="dirty" class="ct-help">{{ $t("切换版式会保留当前本机草稿，回来后继续编辑。预览和导出会先保存当前修改。") }}</p></section>
      <section v-if="saved && draft" class="ct-card">
        <div class="ct-section-heading"><h3>{{ $t("编辑版式 · 修订 ") }}{{ $t(saved.revision) }}</h3><span class="ct-help">{{ $t(dirty ? '有未保存修改' : '当前修订已保存') }}</span></div>
        <label>{{ $t("版式名称") }}<input v-model="draft.name" data-test="layout-name" maxlength="200" :disabled="locked || archived" /></label>
        <TemplateEditor v-model="draft.layout" :brand="draftBrand" :fonts="catalog.fonts || []" :assets="assets" :client="client" :disabled="locked || archived" />
        <label class="ct-check"><input v-model="fontAcknowledged" type="checkbox" :disabled="locked || archived" />{{ $t("当原字体缺失时，我确认使用已选择的可用字体重新排版，并重新生成预览。") }}</label>
        <p v-if="saved.scriptSource" class="ct-help">{{ $t("此修订保留了用户明确选择的脚本片段依据；手动改字不修改脚本原版本。") }}</p>
        <ul v-if="issues.length" class="ct-error"><li v-for="issue in issues" :key="issue">{{ $t(issue) }}</li></ul>
        <div class="ct-actions"><button data-test="save-layout" class="ct-primary" :disabled="locked || archived || !dirty || !!issues.length" @click="save">{{ $t("保存版式") }}</button><button :disabled="locked" @click="layoutHistory">{{ $t("查看版式历史") }}</button><button data-test="discard-layout" :disabled="locked" @click="open(saved.id, true)">{{ $t("放弃草稿并重载") }}</button><button data-test="preview-layout" :disabled="locked || !!outputBlockReason" @click="previewCurrent">{{ $t(dirty?'保存并预览':'生成真实预览') }}</button><button data-test="export-layout" :disabled="locked || !!outputBlockReason" @click="exportCurrent">{{ $t(dirty?'保存并导出 PNG':!preview||stale?'生成并导出 PNG':'导出当前预览 PNG') }}</button></div>
        <p v-if="outputBlockReason" data-test="output-action-hint" class="ct-notice">{{ $t(outputBlockReason) }}</p>
        <p v-if="missingImagePages.length" data-test="preview-image-hint" class="ct-help">{{ $t("选好图片后，点击“保存并预览”或“保存并导出 PNG”即可；未完成的草稿也可以先保存。") }}</p>
        <p v-if="needsRebase" class="ct-notice">{{ $t("作品或版式版本已变化。你的编辑和原保存基线仍保留；先查看最新版本，确认后再保存。") }}</p>
        <button v-if="dirty || needsRebase" data-test="compare-layout" :disabled="locked || archived || hasPendingSave" @click="compareLatest">{{ $t("对照最新版本并保留编辑") }}</button>
        <p v-if="hasPendingSave" class="ct-help">{{ $t("原保存结果尚未确认，请先恢复该操作，再对照最新版本。") }}</p>
        <section v-if="comparison" data-test="layout-comparison" class="ct-notice">
          <h4>{{ $t("确认保留当前编辑") }}</h4><div class="ct-grid"><div><strong>{{ $t("服务端版式 · 修订 ") }}{{ $t(comparison.revision) }}</strong><ul><li v-for="(line,i) in comparisonLines(editable(comparison), comparison.brandSnapshot)" :key="i">{{ $t(line) }}</li></ul></div><div><strong>{{ $t("当前本机编辑") }}</strong><ul><li v-for="(line,i) in comparisonLines(draft, draftBrand)" :key="i">{{ $t(line) }}</li></ul></div></div>
          <p>{{ $t("下一次保存将用当前本机版式整体替换服务端版式，包括文字、图片与样式。确认仅更新保存基线，不会立即写入；若期间再次变化仍会阻止覆盖。") }}</p>
          <button data-test="rebase-layout" :disabled="locked || archived || hasPendingSave" @click="confirmRebase">{{ $t("我已对照，保留我的编辑并采用此基线") }}</button><button @click="comparison=null">{{ $t("返回编辑") }}</button>
        </section>
        <p class="ct-help">{{ $t("导出沿用现有会员下载权益，生成静态图片输出版本。封面不会自动替换视频文件。") }}</p>
        <details><summary>{{ $t("保存为私有模板") }}</summary><div class="ct-grid"><label>{{ $t("模板名称") }}<input v-model="templateName" maxlength="200" /></label><label>{{ $t("写入位置") }}<select v-model="templateTarget"><option value="">{{ $t("创建新的私有模板") }}</option><option v-for="row in templates.filter(r=>!r.archived)" :key="row.id" :value="String(row.id)">{{ row.name }}{{ $t(" · 新增修订") }}</option></select></label></div><p class="ct-help">{{ $t("保存文字结构、样式与本人图片引用；脚本片段来源只保留在当前版式，模板副本不携带脚本依据。") }}</p><button :disabled="locked || archived || !templateName.trim()" @click="saveTemplate">{{ $t("保存私有模板修订") }}</button></details>
        <details><summary>{{ $t("明确更换品牌／模板版本") }}</summary><p class="ct-help">{{ $t("先保存当前修改，查看变化后再应用到草稿；历史版式不会被重写。") }}</p><label class="ct-check"><input v-model="resetOverrides" type="checkbox" />{{ $t("更换时清除全部局部样式覆盖") }}</label><div class="ct-grid"><label>{{ $t("品牌版本") }}<select v-model="brandTarget"><option value="">{{ $t("不使用频道品牌") }}</option><option v-for="row in brands.filter(r=>!r.archived)" :key="row.id" :value="String(row.revisionId)">{{ row.name }}{{ $t(" · 修订 ") }}{{ $t(row.revision) }}</option></select></label><button :disabled="locked || archived || dirty" @click="proposeBrand">{{ $t("查看品牌变化") }}</button><label>{{ $t("私有模板版本") }}<select v-model="upgradeTarget"><option value="">{{ $t("请选择模板版本") }}</option><option v-for="row in templates.filter(r=>!r.archived)" :key="row.id" :value="String(row.revisionId)">{{ row.name }}{{ $t(" · 修订 ") }}{{ $t(row.revision) }}</option></select></label><button :disabled="locked || archived || dirty || !upgradeTarget" @click="proposeTemplate">{{ $t("查看模板变化") }}</button></div>
          <div v-if="proposal" class="ct-notice"><p>{{ $t(proposal.kind === 'brand' ? '品牌有效字段变化' : '新模板将替换画布和元素位置，并按页面及元素标识保留可对应的文字和图片。') }}</p><ul><li v-for="change in proposal.changes || []" :key="change.field">{{ $t(STYLE_LABELS[change.field] || change.field) }}：{{ $t(describe(change.before)) }} → {{ $t(describe(change.after)) }}</li><li v-for="warning in proposal.warnings || []" :key="warning">{{ $t(warning) }}</li></ul><p>{{ $t("将清除的覆盖：") }}{{ $t(proposal.replacedOverrides?.join('、') || '无') }}</p><button :disabled="locked || dirty" @click="applyProposal">{{ $t("确认应用到草稿") }}</button></div>
        </details>
        <details><summary>{{ $t("使用当前作品的脚本片段") }}</summary><p class="ct-help">{{ $t(scriptError || '只使用你明确选择的已保存脚本版本和字符范围，不自动把整篇脚本转换成卡片。') }}</p><div class="ct-grid"><label>{{ $t("脚本文档") }}<select data-test="script-doc" v-model="scriptDoc" @change="loadVersions"><option value="">{{ $t("请选择") }}</option><option v-for="doc in scripts" :key="doc.docId" :value="String(doc.docId)">{{ doc.title }}</option></select></label><label>{{ $t("脚本版本") }}<select data-test="script-version" v-model="scriptVersion"><option value="">{{ $t("请选择") }}</option><option v-for="version in versions" :key="version.versionId" :value="String(version.versionId)">{{ $t("版本 ") }}{{ $t(version.versionId) }}</option></select></label><label>{{ $t("起始字符（从 0 开始）") }}<input v-model.number="fragmentStart" type="number" min="0" /></label><label>{{ $t("结束字符（不含）") }}<input v-model.number="fragmentEnd" type="number" min="1" /></label><label>{{ $t("应用位置") }}<select data-test="fragment-target" v-model="fragmentTarget"><option value="">{{ $t("请选择文字区域") }}</option><option v-for="target in textTargets" :key="target.value" :value="target.value">{{ $t(target.label) }}</option></select></label></div><p v-if="selectedScriptBody" class="ct-script">{{ selectedScriptBody }}</p><button :disabled="locked || archived || dirty || !scriptVersion || !fragmentTarget" @click="applyFragment">{{ $t("将所选片段放入草稿") }}</button></details>
      </section>
      <LayoutPreview :preview="preview" :stale="stale" :files="files" />
      <details class="ct-card"><summary>{{ $t("上传本人图片与透明 Logo") }}</summary><form @submit.prevent="upload"><fieldset :disabled="locked || archived"><label>{{ $t("静态 PNG／JPEG／WebP（最多 6 MiB）") }}<input :key="uploadVersion" type="file" accept="image/png,image/jpeg,image/webp" @change="uploadFile=$event.target.files?.[0] || null" /></label><label>{{ $t("来源与许可说明") }}<textarea v-model="usageNote" rows="2" required maxlength="2000" :placeholder="$t(&quot;例如：本人摄影，授权本频道使用&quot;)" /></label><button :disabled="!uploadFile || !usageNote.trim()" type="submit">{{ $t("上传并登记图片素材") }}</button></fieldset></form><p class="ct-help">{{ $t("不读取任意网络链接或本机路径。这里的资源仅当前账户可见。") }}</p></details>
      <ChannelBrand :key="brandEditorVersion" :brands="brands" :assets="assets" :client="client" :fonts="catalog.fonts || []" :voices="voices" :voice-error="voiceError" :disabled="locked || archived" @save="saveBrand" />
      <details class="ct-card"><summary>{{ $t("查看私有模板／品牌历史") }}</summary><div class="ct-actions"><button v-for="row in [...templates,...brands]" :key="row.kind+row.id" :disabled="locked" @click="history(row)">{{ row.name }}{{ $t(" 历史") }}</button></div><pre v-if="historical">{{ JSON.stringify(historical,null,2) }}</pre></details>
    </template>
  </section>
</template>
<script setup>
import {ref,computed,watch,onBeforeUnmount} from 'vue'
import TemplatePicker from '../views/creation/TemplatePicker.vue'
import TemplateEditor from '../views/creation/TemplateEditor.vue'
import ChannelBrand from '../views/creation/ChannelBrand.vue'
import LayoutPreview from '../components/creation/LayoutPreview.vue'
import {createTemplateIntentStore} from '../creationTemplates/intentStore.mjs'
import {createTemplateDraftStore} from '../creationTemplates/draftStore.mjs'
import {templateError} from '../creationTemplates/client.mjs'
import {clone,layoutIssues} from '../creationTemplates/layoutSchema.mjs'
import {STYLE_LABELS,resolveBrand} from '../creationTemplates/brandResolver.mjs'
import '../creationTemplates/templates.css'
const props=defineProps({client:{type:Object,required:true},ownerId:{type:[String,Number],required:true},project:{type:Object,required:true}})
const emit=defineEmits(['project-revision','output-created'])
const persistenceWarning=ref(''),draftWarning=ref(''),comparison=ref(null),conflicted=ref(false)
const storageScope=computed(()=>props.client.scopeKey || globalThis.location?.origin || 'local')
const loading=ref(true),busy=ref(false),error=ref(''),notice=ref(''),catalog=ref({}),templates=ref([]),brands=ref([]),assets=ref([]),layouts=ref([]),samples=ref({}),voices=ref([]),scripts=ref([]),voiceError=ref(''),scriptError=ref('')
const chainBusy=ref(false),locked=computed(()=>busy.value||chainBusy.value)
const saved=ref(null),draft=ref(null),draftBrand=ref({}),preview=ref(null),files=ref([]),projectRev=ref(0),draftProjectRev=ref(0),pending=ref([]),proposal=ref(null),historical=ref(null)
const templateName=ref(''),templateTarget=ref(''),brandTarget=ref(''),upgradeTarget=ref(''),resetOverrides=ref(false),fontAcknowledged=ref(false),brandAcknowledged=ref(false),templateAcknowledged=ref(false),brandEditorVersion=ref(0)
const uploadFile=ref(null),usageNote=ref(''),uploadVersion=ref(0),scriptDoc=ref(''),scriptVersion=ref(''),versions=ref([]),fragmentStart=ref(0),fragmentEnd=ref(1),fragmentTarget=ref('')
let epoch=0,intents,draftStore,restoring=false
const archived=computed(()=>!!(props.project.archivedAt||props.project.archived_at||props.project.status==='archived'))
const editable=row=>({name:row.name,layout:clone(row.layout),brandRevisionId:row.brandRevisionId??null,templateRevisionId:row.templateRevisionId??null})
const dirty=computed(()=>!!saved.value&&JSON.stringify(draft.value)!==JSON.stringify(editable(saved.value)))
const needsRebase=computed(()=>conflicted.value || !!saved.value && draftProjectRev.value!==projectRev.value)
const hasPendingSave=computed(()=>pending.value.some(item=>item.kind===`save:${saved.value?.id}`))
const issues=computed(()=>draft.value?layoutIssues(draft.value.layout):[])
const missingImagePages=computed(()=>draft.value?.layout.pages.flatMap((page,index)=>page.elements.some(element=>element.type==='image'&&element.required&&!element.reference?.id)?[`第 ${index+1} 页还需要选择图片`]:[])||[])
const outputBlockReason=computed(()=>archived.value?'作品已归档，恢复作品后可生成图片。':pending.value.some(item=>['save','preview','export'].some(kind=>item.kind===`${kind}:${saved.value?.id}`))?'原操作结果尚未确认，请先使用上方“查询／重试原操作”。':missingImagePages.value.length?`${missingImagePages.value.join('；')}。选好图片后即可预览或导出。`:issues.value.length?'请先修正上方元素的位置或区域问题，再生成图片。':'')
const stale=computed(()=>dirty.value||!!(preview.value&&saved.value&&preview.value.layoutRev!==saved.value.revision))
const textTargets=computed(()=>draft.value?.layout.pages.flatMap((p,i)=>p.elements.filter(e=>e.type==='text').map(e=>({value:p.id+'|'+e.id,label:`第 ${i+1} 页 · ${e.role==='title'?'标题':e.role==='body'?'正文':'标签'}`})))||[])
const selectedScriptBody=computed(()=>versions.value.find(v=>String(v.versionId)===scriptVersion.value)?.body||'')
watch(dirty,value=>{if(value){files.value=[];proposal.value=null}})
watch(()=>props.project.rev,value=>{projectRev.value=value||projectRev.value})
watch([draft,draftBrand,fontAcknowledged,brandAcknowledged,templateAcknowledged],persistDraft,{deep:true,flush:'sync'})
function describe(value){return value==null?'未设置':typeof value==='object'?'已选资源':String(value)}
function operationLabel(kind){return ({create:'创建版式',save:'保存版式',preview:'生成预览',export:'导出图片',brand:'保存品牌',template:'保存模板',upload:'上传图片'})[kind.split(':')[0]]||'保存操作'}
function persistDraft(){
 if(restoring||!saved.value||!draft.value||!draftStore)return
 if(dirty.value)draftStore.save(saved.value.id,{base:clone(saved.value),draft:clone(draft.value),brand:clone(draftBrand.value),projectRev:draftProjectRev.value,acknowledgements:{font:fontAcknowledged.value,brand:brandAcknowledged.value,template:templateAcknowledged.value}})
 else draftStore.clear(saved.value.id)
 draftWarning.value=draftStore.warning()
}
function adopt(row){restoring=true;try{saved.value=clone(row);draft.value=editable(row);draftBrand.value=clone(row.brandSnapshot||{});draftProjectRev.value=row.projectRev;projectRev.value=row.projectRev;preview.value=null;files.value=[];proposal.value=null;comparison.value=null;conflicted.value=false;fontAcknowledged.value=false;brandAcknowledged.value=false;templateAcknowledged.value=false}finally{restoring=false}persistDraft();emit('project-revision',{id:row.projectId,rev:row.projectRev})}
function restoreDraft(local,current){restoring=true;try{saved.value=clone(local.base);draft.value=clone(local.draft);draftBrand.value=clone(local.brand||{});draftProjectRev.value=local.projectRev;fontAcknowledged.value=!!local.acknowledgements?.font;brandAcknowledged.value=!!local.acknowledgements?.brand;templateAcknowledged.value=!!local.acknowledgements?.template;conflicted.value=current.revision!==local.base.revision||current.projectRev!==local.projectRev;notice.value='已恢复本机未保存编辑，保留原版本基线。'}finally{restoring=false}persistDraft()}
function comparisonLines(value,brand={}){
 if(!value)return []
 const l=value.layout,style=resolveBrand(l.defaults,brand||{},l.overrides)
 const assetLabel=reference=>reference?(assets.value.find(a=>JSON.stringify(a.reference)===JSON.stringify(reference))?.name||`图片 ${reference.id} · 版本 ${reference.version}`):'未选择'
 const styleLines=Object.entries(STYLE_LABELS).filter(([key])=>key in style).map(([key,label])=>`${label}：${key==='logoRef'?assetLabel(style[key]):key==='fontId'?(catalog.value.fonts||[]).find(f=>f.id===style[key])?.label||style[key]:style[key]}`)
 return [`名称：${value.name}`,`画布：${l.width} × ${l.height}，${l.pages.length} 页`,`品牌版本：${value.brandRevisionId??'无'}；模板版本：${value.templateRevisionId??'无'}`,...styleLines,...l.pages.flatMap((p,index)=>p.elements.map(e=>`第 ${index+1} 页 · ${e.type==='text'?e.text:e.type==='logo'?'频道 Logo':assetLabel(e.reference)}；位置 ${e.x}, ${e.y}；大小 ${e.width} × ${e.height}${e.type==='text'?`；字号 ${e.fontSize??'跟随样式'}，${{left:'左对齐',center:'居中',right:'右对齐'}[e.align||'left']}`:e.crop?`；${e.crop.mode==='cover'?'裁切填满':'完整显示'}，焦点 ${e.crop.focusX}, ${e.crop.focusY}`:''}`))]
}
async function compareLatest(){if(hasPendingSave.value)return;const id=saved.value.id,projectId=props.project.id;const result=await read(async()=>{const [row,p]=await Promise.all([props.client.getLayout(id),props.client.getProject(projectId)]);return {...row,projectRev:p.rev}});if(result){comparison.value=result;projectRev.value=result.projectRev}}
function confirmRebase(){
 if(!comparison.value||hasPendingSave.value)return
 const latest=comparison.value;restoring=true
 try{brandAcknowledged.value=brandAcknowledged.value||draft.value.brandRevisionId!==latest.brandRevisionId;templateAcknowledged.value=templateAcknowledged.value||draft.value.templateRevisionId!==latest.templateRevisionId;saved.value=clone(latest);draftProjectRev.value=latest.projectRev;projectRev.value=latest.projectRev;comparison.value=null;conflicted.value=false;preview.value=null;files.value=[];error.value='';notice.value='已保留当前编辑并更新保存基线，请点击保存版式。'}finally{restoring=false}
 persistDraft()
}
async function libraries(token=epoch){const c=props.client;const results=await Promise.all([c.listTemplates(),c.listBrands(),c.listAssets({role:'input',limit:50}),c.listLayouts(props.project.id)]);if(token!==epoch)return;[templates.value,brands.value,assets.value,layouts.value]=results.map(r=>r.rows||[])}
async function refresh(){const token=epoch;error.value='';try{await libraries(token);if(props.client.getProject){const p=await props.client.getProject(props.project.id);if(token===epoch){projectRev.value=p.rev;emit('project-revision',{id:p.id,rev:p.rev})}}}catch(e){if(token===epoch)error.value=templateError(e)}}
async function read(action){const token=epoch;busy.value=true;error.value='';try{const result=await action();return token===epoch?result:undefined}catch(e){if(token===epoch)error.value=templateError(e)}finally{if(token===epoch)busy.value=false}}
async function refreshAfterWrite(token){try{await libraries(token)}catch(e){if(token===epoch)notice.value='操作已完成，但记录列表暂未刷新。可稍后点击刷新记录。'}}
async function execute(kind,payload,send,success){
 if(busy.value)return {ok:false}
 const token=epoch,store=intents;let body;busy.value=true;error.value='';notice.value=''
 try{body=store.begin(kind,payload);pending.value=store.pending();persistenceWarning.value=store.warning();const result=await send(body);store.complete(kind,body.operationId);if(token!==epoch)return {ok:false};pending.value=store.pending();persistenceWarning.value=store.warning();await success?.(result);if(token!==epoch)return {ok:false};await refreshAfterWrite(token);return {ok:token===epoch,result}}
 catch(e){const status=e?.response?.status??e?.status;if(body&&status>=400&&status<500)store.complete(kind,body.operationId);if(token===epoch){pending.value=store.pending();persistenceWarning.value=store.warning();error.value=templateError(e);if(status===409&&kind.startsWith('save:'))conflicted.value=true;persistDraft()}return {ok:false}}
 finally{if(token===epoch)busy.value=false}
}
function preserveBeforeSwitch(){if(hasPendingSave.value){error.value='当前版式的保存结果尚未确认，请先查询／重试原操作，再切换。';return false}persistDraft();return !draftWarning.value}
async function create(choice){if(locked.value||!preserveBeforeSwitch())return;return execute('create',{expectedProjectRev:projectRev.value,...choice},body=>props.client.createLayout(props.project.id,body),adopt)}
async function open(id,discard=false){if(locked.value||!discard&&(saved.value?.id===id||!preserveBeforeSwitch()))return;const row=await read(()=>props.client.getLayout(id));if(row){const local=discard?null:draftStore.load(id);draftWarning.value=draftStore.warning();if(!discard&&draftWarning.value)return;adopt(row);if(local)restoreDraft(local,row)}}
async function save(){const id=saved.value.id;return execute(`save:${id}`,{...clone(draft.value),expectedRev:saved.value.revision,expectedProjectRev:draftProjectRev.value,acknowledgeBrandChange:brandAcknowledged.value,acknowledgeTemplateChange:templateAcknowledged.value,acknowledgeFontReplacement:fontAcknowledged.value},body=>props.client.saveLayout(id,body),adopt)}
async function outputFlow(exportRequested){
 if(locked.value||!saved.value||outputBlockReason.value)return
 const token=epoch,id=saved.value.id,c=props.client;const current=()=>token===epoch&&saved.value?.id===id
 chainBusy.value=true
 try{
   if(dirty.value){const result=await save();if(!result.ok||!current())return}
   if(!exportRequested||!preview.value||stale.value){const result=await execute(`preview:${id}`,{expectedRev:saved.value.revision},body=>c.previewLayout(id,body),value=>{preview.value=value;files.value=[]});if(!result.ok||!current())return}
   if(exportRequested&&current()&&preview.value&&!stale.value)await execute(`export:${id}`,{expectedRev:saved.value.revision,snapshotId:preview.value.snapshotId},body=>c.exportLayout(id,body),value=>{files.value=value.files;notice.value='图片已登记为可追溯输出，请使用下方链接保存各页 PNG。';emit('output-created',value.outputRevision)})
 }finally{if(token===epoch)chainBusy.value=false}
}
async function previewCurrent(){return outputFlow(false)}
async function exportCurrent(){return outputFlow(true)}
async function saveBrand(value){const {id,...body}=value;await execute(`brand:${id||'new'}`,body,request=>props.client.saveBrand(request,id),()=>{brandEditorVersion.value++;notice.value='品牌修订已保存；已有版式保留原品牌快照。'})}
async function saveTemplate(){const target=templates.value.find(t=>String(t.id)===templateTarget.value);const layout=clone(draft.value.layout);layout.scriptSelection=null;layout.defaults=resolveBrand(layout.defaults,draftBrand.value,layout.overrides);layout.overrides={};await execute(`template:${target?.id||'new'}`,{name:templateName.value,expectedRev:target?.revision||0,layout,archived:false},body=>props.client.saveTemplate(body,target?.id),()=>{notice.value='私有模板修订已保存。已有版式保留原模板版本。'})}
async function archiveTemplate(row){await execute(`template:${row.id}`,{name:row.name,expectedRev:row.revision,layout:clone(row.content),archived:!row.archived},body=>props.client.saveTemplate(body,row.id))}
async function proposeBrand(){const result=await read(()=>props.client.previewBrand(saved.value.id,{brandRevisionId:brandTarget.value?Number(brandTarget.value):null,resetOverrides:resetOverrides.value}));if(result)proposal.value={...result,kind:'brand'}}
async function proposeTemplate(){const result=await read(()=>props.client.previewTemplate(saved.value.id,{templateRevisionId:Number(upgradeTarget.value),resetOverrides:resetOverrides.value,preserveContent:true}));if(result)proposal.value={...result,kind:'template'}}
function applyProposal(){const p=proposal.value;draft.value.layout=clone(p.layout);if(p.kind==='brand'){draft.value.brandRevisionId=p.brandRevisionId;draftBrand.value=clone(brands.value.find(b=>b.revisionId===p.brandRevisionId)?.content||{});brandAcknowledged.value=true}else{draft.value.templateRevisionId=p.templateRevisionId;templateAcknowledged.value=true}proposal.value=null}
async function loadVersions(){versions.value=[];scriptVersion.value='';if(!scriptDoc.value)return;const id=scriptDoc.value,result=await read(()=>props.client.scriptVersions(Number(id)));if(result&&id===scriptDoc.value)versions.value=result}
async function applyFragment(){const [pageId,elementId]=fragmentTarget.value.split('|');const result=await read(()=>props.client.applyScriptFragment(saved.value.id,{docId:Number(scriptDoc.value),versionId:Number(scriptVersion.value),start:fragmentStart.value,end:fragmentEnd.value,pageId,elementId}));if(result)draft.value.layout=result.layout}
async function upload(){const file=uploadFile.value;if(!file)return;if(file.size>6*1024*1024){error.value='图片不能超过 6 MiB';return}const token=epoch;const data=await read(()=>new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result).split(',')[1]);r.onerror=()=>reject(new Error('图片读取失败'));r.readAsDataURL(file)}));if(!data||token!==epoch)return;await execute('upload',{name:file.name,dataBase64:data,usageNote:usageNote.value},body=>props.client.uploadAsset(body),()=>{uploadFile.value=null;usageNote.value='';uploadVersion.value++;notice.value='图片已登记，可在图片槽或品牌 Logo 中选择。'})}
async function layoutHistory(){const result=await read(()=>props.client.layoutHistory(saved.value.id));if(result)historical.value=result.rows}
async function history(row){const result=await read(()=>row.kind==='brand'?props.client.brandHistory(row.id):props.client.templateHistory(row.id));if(result)historical.value=result.rows}
function resend(item,c,projectId){const [kind,id]=item.kind.split(':');const b=item.body;return ({create:()=>c.createLayout(projectId,b),save:()=>c.saveLayout(Number(id),b),preview:()=>c.previewLayout(Number(id),b),export:()=>c.exportLayout(Number(id),b),brand:()=>c.saveBrand(b,id==='new'?null:Number(id)),template:()=>c.saveTemplate(b,id==='new'?null:Number(id)),upload:()=>c.uploadAsset(b)})[kind]()}
function knownSaveCasRejection(error){
 const status=error?.response?.status??error?.status,detail=error?.response?.data?.detail??error?.detail
 return status===409&&['作品上下文已变化，请保留版式草稿并重新载入作品','版式版本已变化，请保留草稿并重新载入或另存'].includes(detail)
}
async function recover(item){
 const token=epoch,store=intents,c=props.client,projectId=props.project.id
 const result=await read(async()=>{
   try{return await c.operation(item.body.operationId)}
   catch(queryError){
     if(token!==epoch||(queryError?.response?.status??queryError?.status)!==404)throw queryError
     try{return await resend(item,c,projectId)}
     catch(replayError){
       // A query failure alone proves nothing. Only an absent operation plus this
       // exact replay's known transactional CAS rejection releases its blocker.
       if(token===epoch&&item.kind.startsWith('save:')&&knownSaveCasRejection(replayError)){
         store.complete(item.kind,item.body.operationId);pending.value=store.pending();persistenceWarning.value=store.warning();conflicted.value=true;persistDraft()
       }
       throw replayError
     }
   }
 })
 if(result&&token===epoch){store.complete(item.kind,item.body.operationId);pending.value=store.pending();persistenceWarning.value=store.warning();await refreshAfterWrite(token);if(token===epoch)notice.value='原操作已确认。当前草稿仍保留；可放弃草稿并重载已保存版式。'}
}
watch([()=>props.ownerId,()=>props.project.id,()=>storageScope.value],async()=>{const token=++epoch;restoring=true;let storage;try{storage=globalThis.localStorage}catch{}draftStore=createTemplateDraftStore(storage,storageScope.value,props.ownerId,props.project.id);draftWarning.value='';comparison.value=null;conflicted.value=false;intents=createTemplateIntentStore(storage,JSON.stringify([storageScope.value,props.ownerId]),props.project.id,{legacyOwnerId:props.ownerId});pending.value=intents.pending();persistenceWarning.value=intents.warning();loading.value=true;busy.value=false;chainBusy.value=false;error.value='';notice.value='';catalog.value={};templates.value=[];brands.value=[];assets.value=[];layouts.value=[];samples.value={};saved.value=null;draft.value=null;draftBrand.value={};preview.value=null;files.value=[];proposal.value=null;historical.value=null;voices.value=[];scripts.value=[];versions.value=[];voiceError.value='';scriptError.value='';templateName.value='';templateTarget.value='';brandTarget.value='';upgradeTarget.value='';resetOverrides.value=false;uploadFile.value=null;usageNote.value='';scriptDoc.value='';scriptVersion.value='';fragmentTarget.value='';fragmentStart.value=0;fragmentEnd.value=1;fontAcknowledged.value=false;brandAcknowledged.value=false;templateAcknowledged.value=false;uploadVersion.value++;brandEditorVersion.value++;projectRev.value=props.project.rev||1;restoring=false;
 const c=props.client;try{const result=await c.catalog();if(token!==epoch)return;catalog.value=result;await libraries(token);if(token!==epoch)return;await Promise.allSettled((result.recipes||[]).map(async recipe=>{const s=await c.sample(recipe.id);if(token===epoch)samples.value={...samples.value,[recipe.id]:s.dataUrl}}));}catch(e){if(token===epoch)error.value=templateError(e)}finally{if(token===epoch)loading.value=false}
 if(token!==epoch)return;await Promise.allSettled([c.listVoices?.().then(rows=>{if(token===epoch)voices.value=rows}).catch(e=>{if(token===epoch)voiceError.value=templateError(e)}),c.listScripts?.(props.project.id).then(rows=>{if(token===epoch)scripts.value=rows}).catch(e=>{if(token===epoch)scriptError.value=templateError(e)})]);
},{immediate:true})
onBeforeUnmount(()=>{persistDraft();epoch++})
</script>
