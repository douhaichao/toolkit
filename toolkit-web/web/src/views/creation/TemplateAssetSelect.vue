<template>
  <div class="ct-asset-select">
    <label>{{ $t(label) }}
      <select data-test="asset-choice" :value="modelValue?.id || ''" :disabled="disabled" :aria-invalid="required && !modelValue ? 'true' : undefined" @change="choose($event.target.value)">
        <option value="">{{ $t(emptyLabel) }}</option>
        <option v-for="asset in choices" :key="asset.id" :value="String(asset.id)">{{ asset.name }}{{ $t(asset.width ? ` · ${asset.width} × ${asset.height}` : '') }}{{ $t(asset.role === 'output' ? ' · 渲染图片' : '') }}</option>
      </select>
    </label>
    <p v-if="required && !modelValue" class="ct-error">{{ $t(label) }}{{ $t("还未选择，请从列表选择图片，或展开“查找更多图片”。") }}</p>
    <details v-if="client?.listAssets" @toggle="toggleBrowser">
      <summary>{{ $t("查找更多图片") }}</summary>
      <label>{{ $t("图片来源") }}<select v-model="source" data-test="asset-source" :disabled="disabled" @change="changeSource"><option value="input">{{ $t("本人上传") }}</option><option value="output">{{ $t("历史渲染图片") }}</option></select></label>
      <label>{{ $t("按图片名称查找") }}<div class="ct-inline"><input v-model="search" data-test="asset-search" type="search" maxlength="200" :disabled="disabled" @keydown.enter.prevent="load(false)" /><button type="button" data-test="asset-search-submit" :disabled="disabled || loading" @click="load(false)">{{ $t("查找") }}</button></div></label>
      <p v-if="source === 'output'" class="ct-help">{{ $t("包含历次预览与已导出的真实图片，可选回版式继续使用。") }}</p>
      <p v-if="loading" role="status" class="ct-help">{{ $t("正在读取本人图片…") }}</p>
      <p v-else-if="error" role="alert" class="ct-error">{{ $t(error) }}</p>
      <p v-else class="ct-help">{{ $t(rows.length ? `已载入 ${rows.length} 张图片，可在上方列表选择。` : '没有找到图片，请换个名称或来源。') }}</p>
      <button v-if="nextCursor !== null" type="button" data-test="asset-more" :disabled="disabled || loading" @click="load(true)">{{ $t("加载更多图片") }}</button>
    </details>
  </div>
</template>
<script setup>
import {computed,ref,watch,onBeforeUnmount} from 'vue'
import {templateError} from '../../creationTemplates/client.mjs'
const props=defineProps({modelValue:{type:Object,default:null},label:{type:String,default:'图片'},emptyLabel:{type:String,default:'请选择本人图片'},assets:{type:Array,default:()=>[]},client:Object,required:Boolean,disabled:Boolean})
const emit=defineEmits(['update:modelValue'])
const rows=ref([]),source=ref('input'),search=ref(''),nextCursor=ref(null),loading=ref(false),error=ref(''),selected=ref(null)
let pageRequest=0,selectionRequest=0,started=false,appliedSearch=''
const merge=(first,second)=>[...new Map([...first,...second].map(asset=>[String(asset.id),asset])).values()]
const choices=computed(()=>{
  const id=props.modelValue?.id
  if(!id||rows.value.some(asset=>String(asset.id)===String(id)))return rows.value
  const saved=selected.value&&String(selected.value.id)===String(id)?selected.value:props.assets.find(asset=>String(asset.id)===String(id))
  return [{...(saved||{id,name:'已保存的图片（名称暂不可用）'}),reference:props.modelValue},...rows.value]
})
watch(()=>props.assets,value=>{
  if(source.value==='input'&&!appliedSearch)rows.value=started?merge(value,rows.value):value
},{immediate:true})
watch([()=>props.modelValue?.id,()=>props.client],async()=>{
  const token=++selectionRequest,reference=props.modelValue
  selected.value=null
  if(!reference||reference.namespace!=='creation_template_asset')return
  const known=rows.value.find(asset=>String(asset.id)===String(reference.id))
  if(known){selected.value=known;return}
  if(!props.client?.getAsset)return
  try{const asset=await props.client.getAsset(reference.id);if(token===selectionRequest)selected.value=asset}catch{/* Preserve the saved reference even if its metadata is temporarily unavailable. */}
},{immediate:true})
async function load(more=false){
  if(props.disabled||!props.client?.listAssets)return
  const token=++pageRequest,query=more?appliedSearch:search.value.trim(),role=source.value
  if(!more){rows.value=[];nextCursor.value=null;appliedSearch=query}
  started=true;loading.value=true;error.value=''
  try{
    const result=await props.client.listAssets({role,limit:50,...(query?{q:query}:{}),...(more&&nextCursor.value!==null?{before:nextCursor.value}:{})})
    if(token!==pageRequest)return
    rows.value=more?merge(rows.value,result.rows||[]):result.rows||[]
    nextCursor.value=result.nextCursor??null
  }catch(cause){if(token===pageRequest)error.value=templateError(cause)}finally{if(token===pageRequest)loading.value=false}
}
function changeSource(){search.value='';load(false)}
function toggleBrowser(event){if(event.target.open&&!started)load(false)}
function choose(id){if(props.disabled)return;if(!id){emit('update:modelValue',null);return}const asset=choices.value.find(row=>String(row.id)===id);if(asset)emit('update:modelValue',asset.reference)}
onBeforeUnmount(()=>{pageRequest++;selectionRequest++})
</script>
