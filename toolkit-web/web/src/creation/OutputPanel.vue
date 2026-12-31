<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { creationError, PLATFORM_CHOICES } from './client.mjs'
import { newOperationId } from './drafts.mjs'
import { isDefinitiveOutputRejection } from './output-client.mjs'
const props=defineProps({client:Object,ownerId:[Number,String],project:Object})
const emit=defineEmits(['publish','continue-tool'])
const rows=ref([]), attempts=ref([]), packages=ref([]), selected=ref(null), platform=ref('xiaohongshu'), title=ref(''), body=ref(''), tags=ref('')
const subtitle=ref(null), subtitleName=ref('' )
const rules=ref(null), bundle=ref(null), preview=ref(null), checks=ref(null), pending=ref(null), busy=ref(false), error=ref(''), status=ref(''), draftDirty=ref(false)
let epoch=0
function clearPreview(){if(preview.value?.url?.startsWith('blob:'))URL.revokeObjectURL(preview.value.url);preview.value=null}
onBeforeUnmount(()=>{epoch++;clearPreview()})
const projectId=computed(()=>props.project?.id)
const ready=computed(()=>props.ownerId&&Number.isSafeInteger(Number(projectId.value))&&Number(projectId.value)>0&&!props.project?.archived_at)
const draftKey=computed(()=>`xiats.output-draft.v1.${encodeURIComponent(props.client?.scopeKey||globalThis.location?.origin||'local')}.${props.ownerId}.${projectId.value}`)
const mediaLabel={video:'视频',image:'图片',image_set:'多页图片',audio:'音频'}
const attemptLabel={prepared:'已保存输入，尚未提交',submitting:'提交结果待核实',unknown:'执行结果待核实',running:'执行中',succeeded:'已完成',partial:'部分完成',failed:'失败',cancelled:'提交前已取消'}
function draft(){return {platform:platform.value,title:title.value,body:body.value,tags:tags.value,outputId:selected.value?.outputRevisionId,subtitle:subtitle.value,subtitleName:subtitleName.value,pending:pending.value}}
function persist(){if(!ready.value)return;try{localStorage.setItem(draftKey.value,JSON.stringify(draft()))}catch{throw Error('本机交付草稿保存失败，请复制内容保留后再继续')}}
function edited(){draftDirty.value=true;status.value='尚未冻结为新交付版本';checks.value=null;try{persist()}catch(e){error.value=e.message}}
async function chooseOutput(output){const ticket=++epoch; selected.value=output;subtitle.value=null;subtitleName.value='';clearPreview();bundle.value=null;checks.value=null;packages.value=[];error.value='';pending.value=null;try{const value=await props.client.listDeliveryPackages(projectId.value,output.outputRevisionId);if(ticket===epoch)packages.value=value.rows||[]}catch(e){if(ticket===epoch)error.value=creationError(e)}}
async function reload(){const ticket=++epoch;rows.value=[];attempts.value=[];packages.value=[];selected.value=null;bundle.value=null;clearPreview();checks.value=null;pending.value=null;title.value='';body.value='';tags.value='';error.value='';status.value='';draftDirty.value=false;subtitle.value=null;subtitleName.value='';if(!ready.value)return;busy.value=true
 try{const [outputs,history]=await Promise.all([props.client.listOutputs(projectId.value),props.client.listAttempts(projectId.value)]);if(ticket!==epoch)return;rows.value=outputs.rows||[];attempts.value=history.rows||[]
  let saved;try{saved=JSON.parse(localStorage.getItem(draftKey.value)||'null')}catch{error.value='本机草稿损坏；服务端已冻结版本仍可读取。'}
  selected.value=rows.value.find(r=>r.outputRevisionId===saved?.outputId)||rows.value[0]||null
  if(saved&&saved.outputId===selected.value?.outputRevisionId){subtitle.value=saved.subtitle||null;subtitleName.value=saved.subtitleName||''}
  if(saved){platform.value=saved.platform||'xiaohongshu';title.value=saved.title||'';body.value=saved.body||'';tags.value=saved.tags||'';pending.value=saved.pending||null;draftDirty.value=true;status.value='已恢复本账号未冻结的交付草稿'}
  const currentRules=await props.client.getRules(platform.value);if(ticket!==epoch)return;rules.value=currentRules
  if(selected.value){const value=await props.client.listDeliveryPackages(projectId.value,selected.value.outputRevisionId);if(ticket===epoch)packages.value=value.rows||[]}
 }catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
watch(()=>[props.ownerId,projectId.value,props.client],reload,{immediate:true})
async function selectSubtitle(event){
 const ticket=epoch, outputId=selected.value?.outputRevisionId, file=event.target.files?.[0];event.target.value=''
 if(!file)return
 try{
  const format=file.name.split('.').pop().toLowerCase()
  if(!['srt','vtt'].includes(format)||file.size>256*1024)throw Error('请选择不超过 256 KiB 的 UTF-8 SRT 或 VTT 文件')
  const bytes=await file.arrayBuffer(),content=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes)
  if(ticket!==epoch||outputId!==selected.value?.outputRevisionId)return
  if(!content.includes('-->'))throw Error('所选文件没有字幕时间轴；请先在原工具导出字幕')
  subtitle.value={format,content};subtitleName.value=file.name;edited()
 }catch(e){if(ticket===epoch)error.value=e.message||'字幕文件读取失败'}
}
function removeSubtitle(){subtitle.value=null;subtitleName.value='';edited()}
async function changePlatform(){edited();const ticket=epoch;const target=platform.value;rules.value=null;try{const value=await props.client.getRules(target);if(ticket===epoch&&target===platform.value)rules.value=value}catch(e){if(ticket===epoch)error.value=creationError(e)}}
async function freeze(){if(!ready.value||!selected.value||busy.value)return;const ticket=epoch;busy.value=true;error.value=''
 try{if(!pending.value){if(!rules.value)throw Error('请先读取当前平台规则');pending.value={operationId:newOperationId(),outputRevisionId:selected.value.outputRevisionId,platform:platform.value,title:title.value,body:body.value,tags:tags.value.split(/[，,\n]/).map(t=>t.trim()).filter(Boolean),ruleVersion:rules.value.version,platformFields:{},...(subtitle.value?{subtitle:subtitle.value}:{})};persist()}
  const value=await props.client.createDeliveryPackage(projectId.value,pending.value);if(ticket!==epoch)return;bundle.value=value;pending.value=null;checks.value=null;persist();status.value='已冻结交付包；后续编辑将创建新版本。平台规则未知项仍需在发布前核实。';draftDirty.value=false
  const value2=await props.client.listDeliveryPackages(projectId.value,selected.value.outputRevisionId);if(ticket===epoch)packages.value=value2.rows||[]
 }catch(e){if(ticket===epoch){if(isDefinitiveOutputRejection(e)){pending.value=null;try{persist()}catch(storageError){error.value=storageError.message;return}try{const refreshed=await props.client.getRules(platform.value);if(ticket!==epoch)return;rules.value=refreshed}catch{}if(ticket!==epoch)return}error.value=creationError(e,'冻结结果未知，原操作已保留。请重试同一请求核实，不要重复新建。')}}finally{if(ticket===epoch)busy.value=false}}
async function openPackage(id){const ticket=epoch;busy.value=true;error.value='';try{const value=await props.client.getDeliveryPackage(projectId.value,id);if(ticket===epoch){bundle.value=value;checks.value=null;draftDirty.value=false;status.value='已明确选择历史冻结包，未保存草稿仍保留。'}}catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
async function recheck(){const ticket=epoch;if(!bundle.value)return;busy.value=true;try{const value=await props.client.recheckDeliveryPackage(projectId.value,bundle.value.deliveryPackage.packageRevisionId);if(ticket===epoch){checks.value=value;status.value=value.ruleCheck.status==='stale'?'规则版本已变化，请检查后创建新包。':'元数据已复核；实际文件和平台规则仍需原工具预检。'}}catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
async function showPreview(asset){
 const ticket=epoch;if(!props.client.previewAsset)return;error.value='';let value
 try{
  value=await props.client.previewAsset(asset,selected.value)
  if(ticket!==epoch){if(value?.url?.startsWith('blob:'))URL.revokeObjectURL(value.url);return}
  if(!value?.url||!/^blob:|^https:\/\//.test(value.url))throw Error('原工具未返回可预览的实际产物')
  if(value.fingerprint!==asset.fingerprint)throw Error('预览文件与冻结指纹不同，请重新定位')
  clearPreview();preview.value={...value,mediaKind:asset.mediaKind}
 }catch(e){if(value?.url?.startsWith('blob:'))URL.revokeObjectURL(value.url);if(ticket===epoch)error.value=creationError(e)}
}
async function exportFiles(){const ticket=epoch;busy.value=true;try{const value=await props.client.exportFiles(projectId.value,bundle.value.deliveryPackage.packageRevisionId);if(ticket===epoch)status.value=value.filesExported?`已核实并导出 ${value.fileCount} 个文件；平台规则仍按检查结果处理。`:'仅生成清单，尚未导出文件。'}catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
async function exportManifest(){const ticket=epoch;try{const value=await props.client.getExportManifest(projectId.value,bundle.value.deliveryPackage.packageRevisionId);if(ticket!==epoch)return;const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=`delivery-${bundle.value.deliveryPackage.packageRevisionId}-manifest.json`;a.click();URL.revokeObjectURL(url);status.value='已下载清单，尚未导出媒体文件。'}catch(e){if(ticket===epoch)error.value=creationError(e)}}
async function publish(){const ticket=epoch;try{const fresh=await props.client.getDeliveryPackage(projectId.value,bundle.value.deliveryPackage.packageRevisionId);if(ticket!==epoch)return;if(fresh.currentRuleVersion!==fresh.deliveryPackage.ruleVersion)throw Error('规则已更新，请重新冻结交付版本');if(draftDirty.value)throw Error('当前文案有未冻结改动，请先冻结或明确选择历史交付包');emit('publish',fresh)}catch(e){if(ticket===epoch)error.value=creationError(e)}}
</script>

<template>
 <section class="output-panel" aria-labelledby="output-heading">
  <header><div><h2 id="output-heading">{{ $t("成片与交付") }}</h2><p>{{ $t("保留真实输出和使用的版本，为每个平台保存独立交付包。") }}</p></div><button type="button" :disabled="busy||!ready" @click="reload">{{ $t("刷新") }}</button></header>
  <p v-if="!ready" role="status">{{ $t("请先登录并保存为规范作品；归档作品需恢复后继续。") }}</p>
  <template v-else>
   <p v-if="error" class="error" role="alert">{{ $t(error) }}</p><p v-if="status" class="notice" role="status">{{ $t(status) }}</p><p v-if="busy" role="status">{{ $t("正在读取或保存确切版本…") }}</p>
   <div v-if="attempts.length" class="card"><h3>{{ $t("原执行记录") }}</h3><ul><li v-for="attempt in attempts" :key="attempt.attemptId"><strong>{{ $t(attemptLabel[attempt.state]||'状态待核实') }}</strong>{{ $t(" · 尝试 ") }}{{ $t(attempt.attemptId) }} · {{ $t(attempt.input.parameters.mode) }}<span>{{ $t("费用：") }}{{ $t(attempt.observations?.feeStatus||'待核实') }}</span><button @click="emit('continue-tool',{projectId,attempt})">{{ $t("回原工具查询") }}</button></li></ul><p class="muted">{{ $t("查询原任务不会在此重新提交生成；新执行需明确确认费用。") }}</p></div>
   <div v-if="!rows.length&&!busy" class="card empty"><h3>{{ $t("还没有已登记的实际产物") }}</h3><p>{{ $t("在原数字人或口播工具完成生成并核对文件后，再把该输出版本关联到作品。") }}</p><button class="primary" @click="emit('continue-tool',{projectId})">{{ $t("继续创作") }}</button></div>
   <template v-if="rows.length">
    <label class="field">{{ $t("实际产物版本") }}<select :value="selected?.outputRevisionId" :disabled="busy||!!pending" @change="chooseOutput(rows.find(r=>r.outputRevisionId===Number($event.target.value)))"><option v-for="row in rows" :key="row.outputRevisionId" :value="row.outputRevisionId">{{ $t("版本 ") }}{{ $t(row.outputRevisionId) }} · {{ $t(mediaLabel[row.mediaKind]) }} · {{ $t(row.completion==='complete'?'完整输出':'部分输出') }}</option></select></label>
    <div v-if="selected" class="card"><h3>{{ $t(mediaLabel[selected.mediaKind]) }}{{ $t(" · 版本 ") }}{{ $t(selected.outputRevisionId) }}</h3><p>{{ $t("脚本：") }}{{ $t(selected.scriptVersion?`文档 ${selected.scriptVersion.docId} / 版本 ${selected.scriptVersion.versionId}`:'不适用') }}{{ $t("；任务：") }}{{ $t(selected.taskRef?selected.taskRef.id:'静态排版，无供应商任务') }}</p><p v-if="selected.dependencies?.newScriptVersionAvailable" class="notice">{{ $t("脚本已有新版本；这个产物仍使用原脚本，未重新生成。") }}</p><ol><li v-for="asset in selected.assets" :key="JSON.stringify(asset.reference)"><div>{{ $t(asset.mediaKind) }} · {{ $t(asset.reference.id) }} · {{ $t(asset.trust==='local_reported'?'本机提供，需原设备核实':'原工具已核验字节') }}<small>{{ $t(asset.fingerprint) }}</small></div><button v-if="client.previewAsset" @click="showPreview(asset)">{{ $t("预览该文件") }}</button></li></ol><p v-if="!client.previewAsset" class="muted">{{ $t("当前界面未接入原工具预览，请在原工具查看该确切版本。") }}</p><img v-if="preview?.mediaKind==='image'" :src="preview.url" :alt="$t(&quot;当前确切输出文件预览&quot;)"><video v-else-if="preview?.mediaKind==='video'" :src="preview.url" controls/><audio v-else-if="preview?.mediaKind==='audio'" :src="preview.url" controls/></div>
    <form class="card form" @submit.prevent="freeze"><h3>{{ $t("冻结平台交付包") }}</h3><label class="field">{{ $t("目标平台") }}<select v-model="platform" :disabled="busy||!!pending" @change="changePlatform"><option v-for="choice in PLATFORM_CHOICES" :key="choice.id" :value="choice.id">{{ $t(choice.label) }}</option></select></label><label class="field">{{ $t("标题") }}<input v-model="title" :disabled="busy||!!pending" maxlength="2000" @input="edited"></label><label class="field">{{ $t("正文") }}<textarea v-model="body" :disabled="busy||!!pending" rows="6" maxlength="50000" @input="edited"/></label><label class="field">{{ $t("标签（逗号或换行分隔）") }}<textarea v-model="tags" :disabled="busy||!!pending" rows="2" @input="edited"/></label><section v-if="['video','audio'].includes(selected?.mediaKind)"><label class="field">{{ $t("已有字幕（可选）") }}<input type="file" accept=".srt,.vtt" :disabled="busy||!!pending" @change="selectSubtitle"></label><p class="muted">{{ $t("仅接收 UTF-8 字幕文件，不生成时间轴。请先核对字幕与当前产物版本的对应关系；附件随包导出，自动发布工具暂不上传外挂字幕。") }}</p><p v-if="subtitle">{{ $t("已选择：") }}{{ subtitleName }} <button type="button" :disabled="busy||!!pending" @click="removeSubtitle">{{ $t("移除附件") }}</button></p></section><p class="muted">{{ $t("需要独立封面、图序或分别编辑多个平台文案时，请使用“平台版本”。") }}</p><p class="notice">{{ $t(rules?'规则记录 '+rules.version+'：数值限制尚待平台复核，不表示已通过。':'正在读取平台规则依据…') }}</p><button class="primary" type="submit" :disabled="busy||selected?.completion!=='complete'||!rules">{{ $t(pending?'核实原冻结请求':'保存新的交付版本') }}</button></form>
    <div v-if="packages.length" class="card"><h3>{{ $t("已冻结交付版本") }}</h3><ul><li v-for="pack in packages" :key="pack.packageRevisionId"><span>{{ $t(pack.platform) }}{{ $t(" · 包 ") }}{{ $t(pack.packageRevisionId) }} · {{ pack.title||$t("未填写标题") }}</span><button @click="openPackage(pack.packageRevisionId)">{{ $t("查看版本") }}</button></li></ul></div>
    <div v-if="bundle" class="card"><h3>{{ $t("交付包 ") }}{{ $t(bundle.deliveryPackage.packageRevisionId) }}</h3><p>{{ bundle.deliveryPackage.title }}</p><p class="frozen-body">{{ bundle.deliveryPackage.body }}</p><p>{{ $t("输出版本 ") }}{{ $t(bundle.deliveryPackage.outputRevisionId) }} · {{ $t(bundle.ruleCheck.status==='stale'?'规则已变化':'规则存在未知项，发布前须核实') }}</p><p v-if="checks&&!checks.canResolveFiles" class="error">{{ $t("必需资源缺失，请回原工具核验。") }}</p><div class="actions"><button :disabled="busy" @click="recheck">{{ $t("重新检查") }}</button><button :disabled="busy" @click="exportManifest">{{ $t("下载清单") }}</button><button v-if="client.canExportFiles" :disabled="busy" @click="exportFiles">{{ $t("核验并导出文件") }}</button><button :disabled="busy||draftDirty" @click="publish">{{ $t("交给发布工具预检") }}</button></div><p v-if="!client.canExportFiles" class="muted">{{ $t("当前未连接实际文件导出能力。下载清单不代表媒体已导出。") }}</p></div>
   </template>
  </template>
 </section>
</template>

<style scoped>
.output-panel{display:grid;gap:20px;color:#0E1318;font-size:16px;line-height:1.6}.output-panel header,.actions{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}h2{font-size:24px;font-weight:700;margin:0}h3{font-size:18px;font-weight:600;margin:0 0 12px}p{margin:8px 0;color:#4B4D52}.card{background:#fff;border:1px solid #E4E7EC;border-radius:16px;padding:24px}.field{display:grid;gap:8px;font-size:15px;font-weight:600}.form{display:grid;gap:16px}button,input,select,textarea{font:inherit;border:1px solid #E4E7EC;border-radius:10px;padding:10px 14px;background:#fff;color:inherit;min-height:44px}button{font-size:15px;font-weight:600;cursor:pointer}button:disabled{opacity:.5;cursor:not-allowed}.primary{background:linear-gradient(135deg,#2563EB,#9333EA);color:white;border:0}.notice{color:#8A6108;background:#FFF8E7;padding:12px;border-radius:10px}.error{color:#B53333}.muted,small{font-size:14px;color:#686B70}small{display:block;overflow-wrap:anywhere}li{margin:12px 0;display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}li>div,li>span{min-width:0}ul,ol{padding-left:20px}img,video{display:block;max-width:100%;max-height:480px;margin-top:16px}.frozen-body{white-space:pre-wrap}button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid #6941C6;outline-offset:2px}.empty{text-align:center}@media(max-width:600px){.card{padding:16px}.actions{align-items:stretch}.actions button{flex:1 1 45%}}
</style>
