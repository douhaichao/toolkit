<template>
  <section class="ct-editor">
    <p v-if="modelValue.schemaVersion !== 1" class="ct-error">{{ $t("未知版式版本，不能编辑或导出。") }}</p>
    <template v-else>
      <div class="ct-grid"><label>{{ $t("画布宽度") }}<input type="number" min="320" max="1920" :value="modelValue.width" :disabled="disabled" @input="changeRoot('width', Number($event.target.value))" /></label><label>{{ $t("画布高度") }}<input type="number" min="320" max="1920" :value="modelValue.height" :disabled="disabled" @input="changeRoot('height', Number($event.target.value))" /></label></div>
      <details><summary>{{ $t("局部样式覆盖（优先于品牌）") }}</summary><p class="ct-help">{{ $t("只有明确修改的字段才覆盖品牌；清除后恢复品牌或模板默认。有效样式会冻结到预览。") }}</p><div class="ct-grid">
        <label v-for="key in colorFields" :key="key">{{ $t(STYLE_LABELS[key]) }}<div class="ct-inline"><input type="color" :value="effective[key]" :disabled="disabled" @input="override(key, $event.target.value)" /><button type="button" :disabled="disabled || !(key in modelValue.overrides)" @click="clearOverride(key)">{{ $t("清除覆盖") }}</button></div><span class="ct-help">{{ $t(key in modelValue.overrides ? '已局部覆盖' : '跟随品牌／模板') }}</span></label>
        <label>{{ $t("字体") }}<select :value="effective.fontId" :disabled="disabled" @change="override('fontId', $event.target.value)"><option v-for="font in fonts" :key="font.id" :value="font.id" :disabled="!font.available">{{ $t(font.label) }}{{ $t(font.available ? '' : ' · 不可用') }}</option></select><button type="button" :disabled="disabled || !('fontId' in modelValue.overrides)" @click="clearOverride('fontId')">{{ $t("恢复品牌字体") }}</button></label>
        <label v-for="key in ['titleSize','bodySize']" :key="key">{{ $t(STYLE_LABELS[key]) }}<input type="number" :min="key === 'titleSize' ? 24 : 20" :max="key === 'titleSize' ? 120 : 64" :value="effective[key]" :disabled="disabled" @input="override(key, Number($event.target.value))" /><button type="button" :disabled="disabled || !(key in modelValue.overrides)" @click="clearOverride(key)">{{ $t("清除字号覆盖") }}</button></label>
        <div><TemplateAssetSelect :label="$t(&quot;频道 Logo&quot;)" empty-label="不显示 Logo" :model-value="effective.logoRef" :assets="assets" :client="client" :disabled="disabled" @update:model-value="override('logoRef', $event)" /><button type="button" :disabled="disabled || !('logoRef' in modelValue.overrides)" @click="clearOverride('logoRef')">{{ $t("恢复品牌 Logo") }}</button></div>
      </div></details>
      <article v-for="(page,index) in modelValue.pages" :key="page.id" class="ct-page-editor">
        <div class="ct-section-heading"><h4>{{ $t("第 ") }}{{ $t(index + 1) }}{{ $t(" 页") }}</h4><div class="ct-actions"><button type="button" :disabled="disabled || index === 0" @click="emit('update:modelValue', movePage(modelValue,index,-1))">{{ $t("上移") }}</button><button type="button" :disabled="disabled || index === modelValue.pages.length-1" @click="emit('update:modelValue',movePage(modelValue,index,1))">{{ $t("下移") }}</button><button type="button" :disabled="disabled || modelValue.pages.length === 1" @click="emit('update:modelValue',removePage(modelValue,index))">{{ $t("移除这一页") }}</button></div></div>
        <fieldset v-for="(element,elementIndex) in page.elements" :key="element.id" class="ct-element" :disabled="disabled"><legend>{{ $t(elementLabel(element)) }} · {{ $t(element.id) }}</legend>
          <template v-if="element.type === 'text'"><label>{{ $t(element.role === 'title' ? '标题' : element.role === 'body' ? '正文' : '标签') }}<textarea :data-test="`text-${index}-${element.role}`" :rows="element.role === 'body' ? 5 : 2" :value="element.text" maxlength="4000" @input="changeElement(index,elementIndex,'text',$event.target.value)" /></label><div class="ct-grid"><label>{{ $t("此元素字号（空为跟随样式）") }}<input type="number" min="16" max="120" :value="element.fontSize ?? ''" @input="changeElement(index,elementIndex,'fontSize',$event.target.value === '' ? null : Number($event.target.value))" /></label><label>{{ $t("对齐") }}<select :value="element.align || 'left'" @change="changeElement(index,elementIndex,'align',$event.target.value)"><option value="left">{{ $t("左对齐") }}</option><option value="center">{{ $t("居中") }}</option><option value="right">{{ $t("右对齐") }}</option></select></label></div></template>
          <template v-if="element.type === 'image'"><TemplateAssetSelect :label="$t(`第 ${index + 1} 页图片${element.required ? '（必选）' : '（可选）'}`)" :required="element.required" :model-value="element.reference" :assets="assets" :client="client" :disabled="disabled" @update:model-value="changeElement(index,elementIndex,'reference',$event)" /><div class="ct-grid"><label>{{ $t("图片适配") }}<select :value="element.crop.mode" @change="changeCrop(index,elementIndex,'mode',$event.target.value)"><option value="cover">{{ $t("填满并裁切") }}</option><option value="contain">{{ $t("完整包含") }}</option></select></label><label>{{ $t("横向焦点（0 左／1 右）") }}<input type="number" min="0" max="1" step="0.05" :value="element.crop.focusX" @input="changeCrop(index,elementIndex,'focusX',Number($event.target.value))" /></label><label>{{ $t("纵向焦点（0 上／1 下）") }}<input type="number" min="0" max="1" step="0.05" :value="element.crop.focusY" @input="changeCrop(index,elementIndex,'focusY',Number($event.target.value))" /></label></div><button v-if="modelValue.recipeId === 'text-cards'" type="button" @click="removeImage(index,elementIndex)">{{ $t("移除图片槽") }}</button></template>
          <p v-if="element.type === 'logo'" class="ct-help">{{ $t("使用有效品牌／局部 Logo，保持完整比例与透明背景。不修改软件自身品牌。") }}</p>
          <details><summary>{{ $t("位置与区域（像素）") }}</summary><div class="ct-geometry"><label v-for="field in ['x','y','width','height']" :key="field">{{ $t({x:'横坐标',y:'纵坐标',width:'区域宽',height:'区域高'}[field]) }}<input type="number" :min="['width','height'].includes(field) ? 16 : 0" :max="2400" :value="element[field]" @input="changeElement(index,elementIndex,field,Number($event.target.value))" /></label></div></details>
        </fieldset>
        <button v-if="modelValue.recipeId === 'text-cards' && !page.elements.some(e => e.type === 'image')" type="button" :disabled="disabled" @click="addImage(index)">{{ $t("添加图片槽") }}</button>
        <p v-if="imageMessages[page.id]" role="alert" class="ct-error">{{ $t(imageMessages[page.id]) }}</p>
      </article>
      <button v-if="modelValue.recipeId === 'text-cards'" type="button" :disabled="disabled || modelValue.pages.length >= 8" @click="emit('update:modelValue',addPage(modelValue))">{{ $t("添加一页（最多 8 页）") }}</button>
    </template>
  </section>
</template>
<script setup>
import {computed,ref,watch} from 'vue'
import {clone,movePage,removePage,addPage} from '../../creationTemplates/layoutSchema.mjs'
import {resolveBrand,STYLE_LABELS} from '../../creationTemplates/brandResolver.mjs'
import TemplateAssetSelect from './TemplateAssetSelect.vue'
const props=defineProps({modelValue:{type:Object,required:true},brand:{type:Object,default:()=>({})},fonts:{type:Array,default:()=>[]},assets:{type:Array,default:()=>[]},client:Object,disabled:Boolean})
const emit=defineEmits(['update:modelValue'])
const imageMessages=ref({})
watch(()=>props.modelValue,()=>{imageMessages.value={}})
const effective=computed(()=>resolveBrand(props.modelValue.defaults,props.brand,props.modelValue.overrides))
const colorFields=['background','titleColor','bodyColor','accentColor']
function changeRoot(key,value){const next=clone(props.modelValue);next[key]=value;emit('update:modelValue',next)}
function override(key,value){const next=clone(props.modelValue);next.overrides[key]=value;emit('update:modelValue',next)}
function clearOverride(key){const next=clone(props.modelValue);delete next.overrides[key];emit('update:modelValue',next)}
function changeElement(page,index,key,value){const next=clone(props.modelValue);next.pages[page].elements[index][key]=value;emit('update:modelValue',next)}
function changeCrop(page,index,key,value){const next=clone(props.modelValue);next.pages[page].elements[index].crop[key]=value;emit('update:modelValue',next)}
function elementLabel(e){return {text:'文字',image:'图片槽',logo:'Logo 槽'}[e.type]||'未知元素'}
function removeImage(page,index){const next=clone(props.modelValue);next.pages[page].elements.splice(index,1);emit('update:modelValue',next)}
function addImage(index){
 if(props.disabled||props.modelValue.recipeId!=='text-cards')return
 const next=clone(props.modelValue),page=next.pages[index]
 if(!page||page.elements.some(e=>e.type==='image'))return
 const body=page.elements.find(e=>e.type==='text'&&e.role==='body')
 const text=page.elements.filter(e=>e.type==='text'&&e.role!=='label')
 const gap=24,x=body?.x??72,width=Math.min(body?.width??next.width-144,next.width-x-gap)
 const y=Math.max(0,...text.map(e=>e.y+e.height))+gap
 let bottom=next.height-gap
 // Keep all existing text boxes intact, and reserve lower labels and the Logo.
 for(const element of page.elements){
  if(element.x<x+width&&element.x+element.width>x&&element.y+element.height>y)bottom=Math.min(bottom,element.y-gap)
 }
 const height=Math.min(452,bottom-y)
 if(x<0||width<120||height<120){
  imageMessages.value={...imageMessages.value,[page.id]:'当前正文与页脚之间的空间不足。请缩短正文，并在“位置与区域”中调小正文区域，或使用“添加一页”分页后安排图文；原文字和位置均已保留。'}
  return
 }
 imageMessages.value={...imageMessages.value,[page.id]:''}
 page.elements.push({type:'image',id:'image',x,y,width,height,reference:null,required:true,crop:{mode:'cover',focusX:.5,focusY:.5}})
 emit('update:modelValue',next)
}
</script>
