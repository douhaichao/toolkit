<template>
  <section class="ct-card ct-preview" aria-labelledby="layout-preview-title"><h3 id="layout-preview-title">{{ $t("真实渲染预览") }}</h3><p v-if="!preview" class="ct-help">{{ $t("填好文字和图片后，点击上方预览或导出按钮。未保存的修改会自动保存后生成。") }}</p><template v-else><p class="ct-help">{{ $t("版式修订 ") }}{{ $t(preview.layoutRev) }} · {{ $t(preview.font.label) }}</p><p v-if="stale" class="ct-notice">{{ $t("当前内容已变化。点击“保存并预览”更新效果，或直接“保存并导出 PNG”。") }}</p><div class="ct-rendered-pages"><figure v-for="(page,index) in preview.pages" :key="page.assetId"><img :src="page.dataUrl" :alt="$t(`实际渲染第 ${index+1} 页`)" /><figcaption>{{ $t("第 ") }}{{ $t(index+1) }}{{ $t(" 页 · 实际 PNG") }}</figcaption></figure></div><ul class="ct-help"><li v-for="item in preview.application" :key="item.field">{{ $t(STYLE_LABELS[item.field] || item.field) }}：{{ $t({applied:'已应用',unsupported:'未应用',missing:'未设置'}[item.status]) }} {{ $t(item.reason || '') }}</li></ul></template><div v-if="files.length" class="ct-actions"><a v-for="file in files" :key="file.name" :href="`data:image/png;base64,${file.dataBase64}`" :download="file.name">{{ $t("保存 ") }}{{ file.name }}</a></div></section>
</template>
<script setup>
import {STYLE_LABELS} from '../../creationTemplates/brandResolver.mjs'
defineProps({preview:{type:Object,default:null},stale:Boolean,files:{type:Array,default:()=>[]}})
</script>
