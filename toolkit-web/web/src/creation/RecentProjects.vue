<script setup>
import {ref,watch,onBeforeUnmount} from 'vue'
import {creationEnabled} from './features.mjs'
import {creationError} from './client.mjs'
const props=defineProps({client:Object,ownerId:[Number,String],scopeKey:String,enabled:{type:Boolean,default:creationEnabled}})
const emit=defineEmits(['open'])
const rows=ref([]),busy=ref(false),error=ref('')
let epoch=0
async function load(){const ticket=++epoch;rows.value=[];error.value='';busy.value=false;if(!props.enabled||!props.ownerId)return;busy.value=true
 try{const result=await props.client.listProjects({archived:false,limit:5});if(ticket===epoch)rows.value=(result.rows||[]).filter(row=>Number.isSafeInteger(row.id)&&row.id>0&&!row.archived_at)}catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}}
watch(()=>[props.enabled,props.ownerId,props.scopeKey,props.client],load,{immediate:true})
onBeforeUnmount(()=>{epoch++})
function time(value){if(!value)return '更新时间未提供';const date=new Date(/(?:Z|[+-]\d\d:\d\d)$/.test(value)?value:value+'Z');return Number.isNaN(date.getTime())?'更新时间未提供':date.toLocaleString()}
</script>
<template>
 <section v-if="enabled" class="recent-projects" :aria-label="$t(&quot;最近作品&quot;)">
  <header><div><h2>{{ $t("继续最近的作品") }}</h2><p>{{ $t("恢复当前账号已保存的素材、脚本与制作记录。") }}</p></div><button v-if="ownerId" @click="emit('open',null)">{{ $t("查看全部作品") }}</button></header>
  <p v-if="!ownerId">{{ $t("登录后查看你已保存的作品。") }}</p><p v-else-if="busy" role="status">{{ $t("正在读取最近作品…") }}</p>
  <div v-else-if="error" class="error" role="alert"><p>{{ $t(error) }}</p><button @click="load">{{ $t("重新读取") }}</button></div>
  <div v-else-if="!rows.length" class="empty"><p>{{ $t("还没有已保存作品。从一份新作品开始，逐步加入素材和脚本。") }}</p><button @click="emit('open',null)">{{ $t("创建第一份作品") }}</button></div>
  <div v-else class="recent-grid"><button v-for="row in rows" :key="row.id" :data-test="`recent-project-${row.id}`" class="recent-card" @click="emit('open',row.id)"><strong>{{ row.title }}</strong><span>{{ row.goal||$t("继续整理素材与正文") }}</span><small>{{ $t("已保存 · 修订 ") }}{{ $t(row.rev) }} · {{ $t(time(row.updated_at)) }}</small><span class="continue">{{ $t("继续这份作品") }}</span></button></div>
 </section>
</template>
<style scoped>
.recent-projects{margin:32px 0;color:#0E1318;font-size:16px;line-height:1.6}header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:16px;margin-bottom:18px}h2{font-size:24px;margin:0;font-weight:700}p{margin:6px 0;color:#4B4D52}button{min-height:44px;border:1px solid #E4E7EC;border-radius:10px;background:#fff;padding:10px 14px;font:inherit;font-size:15px;font-weight:600;color:#0E1318;cursor:pointer}button:focus-visible{outline:3px solid #6941C6;outline-offset:2px}.recent-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:16px}.recent-card{text-align:left;display:flex;flex-direction:column;align-items:flex-start;gap:10px;padding:22px;overflow-wrap:anywhere;min-width:0}.recent-card:hover{background:#FAF8FF;border-color:#C5B4EC}.recent-card strong{font-size:18px}.recent-card>span{font-size:16px;font-weight:400;color:#4B4D52}.recent-card small{font-size:14px;color:#686B70;font-weight:400}.recent-card .continue{font-size:15px;font-weight:600;color:#6941C6;margin-top:auto}.empty{padding:24px;background:#F8F9FC;border-radius:12px}.empty button{margin-top:12px}.error{color:#B53333;background:#FFF3F3;padding:16px;border-radius:10px}
</style>
