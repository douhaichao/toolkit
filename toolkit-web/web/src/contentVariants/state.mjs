import {canonicalJson} from '../creation/generation-attempts.mjs'
const clone=value=>JSON.parse(JSON.stringify(value))
const ACTIONS=new Set(['create','save','sync','validate','delivery','archive'])
export function createVariantDraftStore({storage,scope,ownerId,projectId,currentOwner=()=>ownerId}){
 if(!scope||!ownerId||!projectId||!storage)throw Error('需要账号、API 来源和本机草稿存储')
 const key=`xiats.variants.v1.${encodeURIComponent(scope)}.${encodeURIComponent(ownerId)}.${projectId}`
 function guard(){if(String(currentOwner())!==String(ownerId))throw Error('账号已变化，请重新打开当前账号作品')}
 function read(){guard();let data;try{data=JSON.parse(storage.getItem(key)||'null')}catch{throw Error('本机草稿损坏，请先保留内容再重新载入')};return data||{drafts:{},pending:null}}
 function write(data){guard();storage.setItem(key,JSON.stringify(data));guard()}
 return {projectId,guard,read,
  saveDraft(variantId,value){const data=read();data.drafts[variantId]=clone(value);write(data)},
  clearDraft(variantId){const data=read();delete data.drafts[variantId];write(data)},
  pending(value){const data=read();data.pending=value?clone(value):null;write(data)},
 }
}
export function createVariantOperations(client,store){
 let busy=false
 async function dispatch(pending){
  if(busy)throw Error('正在保存当前操作');busy=true
  try{
   store.guard()
   const result=pending.action==='create'?await client.create(store.projectId,pending.body):await client[pending.action](store.projectId,pending.variantId,pending.body)
   store.guard();store.pending(null);return result
  }catch(error){
   store.guard()
   const status=error?.status??error?.response?.status
   if(status>=400&&status<500)store.pending(null)
   throw error
  }finally{busy=false}
 }
 return {
  async run(action,variantId,body){
   if(!ACTIONS.has(action))throw Error('不支持的变体操作')
   const existing=store.read().pending
   if(existing){
    const before={...existing.body};delete before.operationId
    if(existing.action!==action||existing.variantId!==variantId||canonicalJson(before)!==canonicalJson(body))throw Error('先核实待核实操作，避免覆盖未确认保存')
    return dispatch(existing)
   }
   const pending={action,variantId,body:{...clone(body),operationId:globalThis.crypto.randomUUID()}}
   store.pending(pending);return dispatch(pending)
  },
  async retry(){const pending=store.read().pending;if(!pending)throw Error('没有待核实操作');return dispatch(pending)},
 }
}
export function mergeChoices(rows,choices){
 if(rows.some(row=>row.conflict&&!['local','source'].includes(choices[row.field])))throw Error('每个冲突字段都需要明确选择')
 return Object.fromEntries(rows.map(row=>[row.field,choices[row.field]||row.defaultChoice]))
}
export function publicationCapability(capabilities,platform,kind){
 const value=capabilities?.[platform]
 return {ready:false,adapterAvailable:Boolean(value?.prepare&&value?.mediaKinds?.includes(kind)),
  reason:value?.reason||'制作与导出可独立使用；自动发布须在 Desktop 核验当前账号、媒体和适配能力'}
}
export function createVariantPreviewGuard(revoke=url=>URL.revokeObjectURL(url)){
 let revision=0,current=null
 function discard(value){if(value?.url?.startsWith('blob:'))revoke(value.url)}
 function clear(){revision++;discard(current);current=null}
 return {clear,discard,begin(){clear();return revision},accept(token,value){if(token!==revision){discard(value);return false}discard(current);current=value;return true}}
}
