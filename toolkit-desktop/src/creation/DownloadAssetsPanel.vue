<script setup>
import { t as uiText } from '../i18n/index.js'

import {computed,ref,watch,onBeforeUnmount} from 'vue'
import {registerDownloadSelection,mediaLibraryRecords} from './download-handoff.mjs'
import {creationError} from '../../../toolkit-web/web/src/creation/client.mjs'
const props=defineProps({records:{type:Array,default:()=>[]},identity:String,client:Object,registry:Object,inspect:Function,listMedia:Function})
const emit=defineEmits(['attached'])
const sourceComparison=ref(null)
const opened=ref(false),busy=ref(false),error=ref(''),message=ref(''),projects=ref([]),total=ref(0),projectId=ref(''),project=ref(null),chosen=ref([]),edits=ref({}),library=ref([]),libraryKind=ref('source-video')
let epoch=0,projectRequest=0
const available=computed(()=>[...props.records,...library.value])
const selected=computed(()=>chosen.value.map(id=>available.value.find(row=>row.id===id)).filter(Boolean))
function check(ticket,owner){if(ticket!==epoch||owner!==props.identity||!opened.value)throw Error(uiText("账号或页面已变化，请重新选择下载结果"))}
function reset(){epoch++;projectRequest++;sourceComparison.value=null;opened.value=false;busy.value=false;error.value='';message.value='';projects.value=[];projectId.value='';project.value=null;chosen.value=[];edits.value={};library.value=[]}
watch(()=>props.identity,reset)
async function open(){reset();opened.value=true;await loadProjects()}
async function loadProjects(){const ticket=epoch,owner=props.identity;busy.value=true;try{const data=await props.client.listProjects({archived:false,limit:100,offset:projects.value.length});check(ticket,owner);projects.value.push(...data.rows);total.value=data.total}catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
function toggle(row,enabled){if(enabled){if(!chosen.value.includes(row.id))chosen.value.push(row.id);edits.value[row.id]||={purpose:'reference',usage_note:'',source_url:row.source_url||'',source_author:row.source_author||'',update_source:false,sourceApproval:null}}else chosen.value=chosen.value.filter(id=>id!==row.id)}
function move(index,delta){const to=index+delta;if(to<0||to>=chosen.value.length)return;const next=[...chosen.value];[next[index],next[to]]=[next[to],next[index]];chosen.value=next}
async function selectProject(){const ticket=epoch,owner=props.identity,request=++projectRequest,id=Number(projectId.value);project.value=null;if(!id)return;busy.value=true;try{const result=await props.client.getProject(id);check(ticket,owner);if(request===projectRequest)project.value=result}catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch&&request===projectRequest)busy.value=false}}
async function readLibrary(){const ticket=epoch,owner=props.identity;busy.value=true;error.value='';try{const rows=await props.listMedia(libraryKind.value);check(ticket,owner);chosen.value=chosen.value.filter(id=>!id.startsWith('library:'));library.value=mediaLibraryRecords(rows,libraryKind.value)}catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
async function attach(){if(busy.value||!project.value||!chosen.value.length)return;const ticket=epoch,owner=props.identity;busy.value=true;error.value='';message.value='';try{
 const selections=selected.value.map(record=>({record:{...record,source_url:edits.value[record.id].source_url,source_author:edits.value[record.id].source_author},purpose:edits.value[record.id].purpose,usage_note:edits.value[record.id].usage_note,update_source:edits.value[record.id].update_source,sourceApproval:edits.value[record.id].sourceApproval}))
 const result=await registerDownloadSelection({project:JSON.parse(JSON.stringify(project.value)),selections,registry:props.registry,inspect:props.inspect,client:props.client,assertCurrent:()=>check(ticket,owner)});check(ticket,owner);project.value=result;chosen.value=[];message.value='所选文件已关联作品，文件仍保存在本机。';emit('attached',result)
 }catch(e){if(ticket===epoch){error.value=creationError(e,uiText("关联未完成。已登记的目录记录仍保留；请核对作品版本后重试，不会重复下载。"));if(e.code==='source_conflict')sourceComparison.value=e.sourceConflict}}finally{if(ticket===epoch)busy.value=false}}
function confirmSource(){const compared=sourceComparison.value;if(!compared||!edits.value[compared.recordId])return;edits.value[compared.recordId].sourceApproval=JSON.parse(JSON.stringify(compared));sourceComparison.value=null;error.value='';message.value='已确认这条来源变更，请再次点击加入作品；目录版本再变化时仍会拒绝覆盖。'}
onBeforeUnmount(()=>{epoch++})
</script>
<template>
 <section class="download-assets" :aria-label="$t(&quot;下载结果加入作品&quot;)">
  <div class="heading"><div><h3>{{ $t("将本机文件加入作品") }}</h3><p>{{ $t("从已完成下载或指定媒体目录选择部分文件，保留顺序与来源说明。") }}</p></div><button data-test="open-download-assets" :disabled="busy || !identity" @click="open">{{ $t("选择文件与作品") }}</button></div>
  <p v-if="message" role="status">{{ $t(message) }}</p>
  <section v-if="opened">
   <p v-if="error" role="alert" class="error">{{ $t(error) }}</p>
   <div class="controls"><label>{{ $t("现有媒体库类别") }}<select v-model="libraryKind" :disabled="busy"><option value="source-video">{{ $t("源视频") }}</option><option value="voice">{{ $t("录音") }}</option><option value="talking-head">{{ $t("出镜视频") }}</option><option value="output">{{ $t("成片") }}</option></select></label><button :disabled="busy" @click="readLibrary">{{ $t("读取此目录文件") }}</button></div>
   <p v-if="!available.length">{{ $t("当前账号暂无已记录的本机下载。保存视频后再选择，或主动读取上方媒体目录。") }}</p>
   <div v-for="row in available" :key="row.id" class="record"><label class="pick"><input type="checkbox" :data-test="`select-download-${row.id}`" :checked="chosen.includes(row.id)" :disabled="busy" @change="toggle(row,$event.target.checked)" />{{ row.title || row.file.name }}</label><small>{{ row.file.name }} · {{ row.file.size }} {{ $t("字节 ·") }} {{ row.sourceKind==='media_library'?$t("现有本机媒体文件"):$t("实际下载记录") }}</small><small>{{ $t("作者：") }}{{ row.source_author || $t("未知") }} {{ $t("· 下载完成：") }}{{ row.downloadedAt || $t("未知") }} {{ $t("· 发布时间：") }}{{ row.publishedAt || $t("未知") }}</small><small>{{ $t("来源页面：") }}{{ row.source_url || $t("未知，可在选中后填写") }}</small></div>
   <h4 v-if="selected.length">{{ $t("所选顺序与用途") }}</h4>
   <div v-for="(row,index) in selected" :key="row.id" class="record selected">
    <div class="heading"><strong>{{ index+1 }}. {{ row.file.name }}</strong><div><button :data-test="`move-up-${row.id}`" :disabled="busy || index===0" @click="move(index,-1)">{{ $t("上移") }}</button><button :disabled="busy || index===selected.length-1" @click="move(index,1)">{{ $t("下移") }}</button></div></div>
    <label>{{ $t("用途") }}<select :data-test="`purpose-${row.id}`" v-model="edits[row.id].purpose" :disabled="busy"><option value="reference">{{ $t("参考资料") }}</option><option value="production">{{ $t("用于成片") }}</option></select></label>
    <label>{{ $t("公开来源页面") }}<input v-model="edits[row.id].source_url" :disabled="busy" maxlength="2048" :placeholder="$t(&quot;未知可留空；查询参数和片段不会登记&quot;)" /></label>
    <label>{{ $t("来源作者") }}<input v-model="edits[row.id].source_author" :disabled="busy" maxlength="200" :placeholder="$t(&quot;未知可留空&quot;)" /></label>
    <label class="pick"><input type="checkbox" :data-test="`update-source-${row.id}`" v-model="edits[row.id].update_source" :disabled="busy" />{{ $t("若目录已登记，明确补充空白来源；已有不同来源会先对照确认") }}</label>
    <label>{{ $t("使用说明") }}<textarea v-model="edits[row.id].usage_note" :disabled="busy" maxlength="2000" rows="2" :placeholder="$t(&quot;来源链接不代表获得授权，使用说明未填写将保留为空&quot;)" /></label>
   </div>
   <section v-if="sourceComparison" class="selected" data-test="source-comparison"><h4>{{ $t("来源说明变更对照") }}</h4><p>{{ $t("原页面：") }}{{ sourceComparison.previous.source_url || $t("未知") }} {{ $t("→ 新页面：") }}{{ sourceComparison.next.source_url || $t("未知") }}</p><p>{{ $t("原作者：") }}{{ sourceComparison.previous.source_author || $t("未知") }} {{ $t("→ 新作者：") }}{{ sourceComparison.next.source_author || $t("未知") }}</p><p>{{ $t("这是用户填写的来源说明，不代表授权或平台核验。修改会作用于这个共享目录记录。") }}</p><button data-test="confirm-source-change" :disabled="busy" @click="confirmSource">{{ $t("确认以上原值与新值") }}</button><button :disabled="busy" @click="edits[sourceComparison.recordId].update_source=false;sourceComparison=null">{{ $t("保留原来源") }}</button></section>
   <label>{{ $t("加入已有作品") }}<select data-test="download-project" v-model="projectId" :disabled="busy" @change="selectProject"><option value="">{{ $t("请选择作品") }}</option><option v-for="row in projects" :key="row.id" :value="String(row.id)">{{ row.title }}</option></select></label>
   <div class="controls"><button v-if="projects.length<total" :disabled="busy" @click="loadProjects">{{ $t("加载更多作品") }}</button><button v-if="projectId" :disabled="busy" @click="selectProject">{{ $t("重新读取所选作品版本") }}</button></div>
   <p class="help">{{ $t("只登记文件引用与来源元信息。文件路径只保存在本机，不上传媒体或下载凭据；再次使用前仍须核对原设备文件。已有目录记录的用途、顺序会同步更新；填写使用说明会更新目录，留空保留已有说明。若作品版本冲突，已登记的目录记录仍保留；请重新读取作品，再按当前选择关联。") }}</p>
   <div class="controls"><button data-test="cancel-download-assets" :disabled="busy" @click="reset">{{ $t("取消选择") }}</button><button data-test="attach-downloads" class="primary" :disabled="busy || !chosen.length || !project || !!project.archived_at" @click="attach">{{ busy?$t("正在核对…"):$t("加入作品（{p0} 项）", { p0: chosen.length }) }}</button></div>
  </section>
 </section>
</template>
<style scoped>
.download-assets{margin-top:24px;padding:24px;background:#fff;border:1px solid #E4E7EC;border-radius:16px;color:#0E1318}.heading,.controls{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.controls{justify-content:flex-start;margin:16px 0}h3{font-size:24px;margin:0;font-weight:700}h4{font-size:18px}p,.help,small{color:#686B70}.record{padding:16px 0;border-bottom:1px solid #E4E7EC}.selected{background:#F8F9FC;padding:16px;margin:12px 0;border-radius:12px}label{display:flex;flex-direction:column;gap:8px;font-size:15px;font-weight:600;margin:12px 0}.pick{flex-direction:row;align-items:center;font-size:16px}small{display:block;font-size:14px;overflow-wrap:anywhere}input:not([type=checkbox]),textarea,select{border:1px solid #E4E7EC;border-radius:8px;padding:10px;background:white;color:#0E1318;font-size:16px;max-width:100%;box-sizing:border-box}button{border:1px solid #E4E7EC;border-radius:8px;padding:10px 16px;min-height:44px;background:white;color:#6941C6;font-size:15px;font-weight:600;cursor:pointer}.primary{background:linear-gradient(135deg,#2563EB,#9333EA);color:white}button:disabled{opacity:.5;cursor:not-allowed}button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid #6941C6;outline-offset:2px}.error{color:#B53333}@media(max-width:720px){.download-assets{padding:16px}.heading{align-items:flex-start}}
</style>
