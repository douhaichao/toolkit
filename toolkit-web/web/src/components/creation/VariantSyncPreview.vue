<script setup>
import {ref,watch} from 'vue'
import { t } from '../../i18n/index.js'
import {mergeChoices} from '../../contentVariants/state.mjs'
const props=defineProps({preview:Object,busy:Boolean})
const emit=defineEmits(['apply','cancel'])
const choices=ref({}),error=ref('')
const labels={title:'标题',body:'正文',tags:'话题',cover:'封面',media:'实际产物与图页顺序'}
watch(()=>props.preview,()=>{choices.value={};error.value=''})
function display(value){if(value===null)return t('无');if(typeof value==='string')return value||t('空');return JSON.stringify(value,null,2)}
function apply(){try{emit('apply',mergeChoices(props.preview.fields,choices.value));error.value=''}catch(e){error.value=e.message}}
</script>
<template>
 <section v-if="preview" class="sync-preview" :aria-label="$t(&quot;来源三方同步预览&quot;)">
  <h3>{{ $t("选择要同步的字段") }}</h3><p>{{ $t("未改字段可采用新来源；已改字段默认保留。冲突必须逐项选择，历史交付包保持原样。") }}</p>
  <article v-for="row in preview.fields" :key="row.field" :class="{conflict:row.conflict}">
   <h4>{{ $t(labels[row.field]) }} · {{ $t(row.conflict?'双方都已修改，需选择':row.localChanged?'平台稿已修改':row.sourceChanged?'来源已更新':'没有变化') }}</h4>
   <div class="three"><div><strong>{{ $t("原基线") }}</strong><pre>{{ display(row.baseline) }}</pre></div><div><strong>{{ $t("当前平台稿") }}</strong><pre>{{ display(row.local) }}</pre></div><div><strong>{{ $t("选定新来源") }}</strong><pre>{{ display(row.incoming) }}</pre></div></div>
   <label :for="'sync-'+row.field">{{ $t("处理方式") }}</label><select :id="'sync-'+row.field" v-model="choices[row.field]" :disabled="busy"><option :value="undefined">{{ $t(row.conflict?'请明确选择':row.defaultChoice==='source'?'默认采用新来源':'默认保留平台稿') }}</option><option value="local">{{ $t("保留平台稿") }}</option><option value="source">{{ $t("采用新来源") }}</option></select>
  </article>
  <p v-if="error" role="alert">{{ $t(error) }}</p><div class="actions"><button :disabled="busy" @click="emit('cancel')">{{ $t("保留旧版并关闭") }}</button><button class="primary" :disabled="busy" @click="apply">{{ $t("应用选定同步") }}</button></div>
 </section>
</template>
<style scoped>
.sync-preview{padding:24px;border: 1px solid var(--color-border-secondary);border-radius:16px;background: var(--color-fill-white);color:#0E1318}.sync-preview h3{font-size:24px;margin:0 0 12px}.sync-preview p{color:#4B4D52}.sync-preview article{padding:16px 0;border-top: 1px solid var(--color-border-secondary)}.sync-preview h4{font-size:18px;margin:0 0 12px}.three{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.three>div{min-width:0;padding:12px;background:#F8F9FC;border-radius:8px}.three strong{font-size:14px;color:#686B70}.three pre{font-family:inherit;font-size:14px;line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere;max-height:220px;overflow:auto}.conflict h4{color:#8A6108}label{display:block;font-size:15px;font-weight:600;margin:12px 0 6px}select,button{font-family:inherit;font-size:15px;line-height:1.5;font-weight:600;min-height:44px;border: 1px solid var(--color-border-secondary);border-radius:8px;background: var(--color-fill-white);padding:8px 12px;color:#0E1318}select{max-width:100%}.actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:16px}.primary{background:linear-gradient(135deg,#2563EB,#9333EA);color:#fff;border:0}button:disabled,select:disabled{opacity:.55}button:focus-visible,select:focus-visible{outline:3px solid #6941C6;outline-offset:2px}[role=alert]{color:#B53333}@media(max-width:700px){.three{grid-template-columns:1fr}.sync-preview{padding:16px}}
</style>
