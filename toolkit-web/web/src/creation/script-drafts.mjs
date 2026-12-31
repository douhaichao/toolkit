import {canonicalJson} from './generation-attempts.mjs'
import {newOperationId} from './drafts.mjs'
const clone=value=>JSON.parse(JSON.stringify(value))
export function createScriptDraftStore({storage,scope,ownerId,projectId,currentOwner=()=>ownerId}){
 if(!storage||!scope||!ownerId||!Number.isSafeInteger(Number(projectId))||Number(projectId)<1)throw Error('需要已保存作品和当前账号')
 const key=`xiats.script.draft.v2.${encodeURIComponent(scope)}.${encodeURIComponent(ownerId)}.${projectId}`
 const old=id=>`xiats.script.draft.v1.${ownerId}.${projectId}.${id||'new'}`
 function guard(){if(String(currentOwner())!==String(ownerId))throw Error('账号已变化，请重新载入当前账号脚本')}
 function read(){guard();try{return JSON.parse(storage.getItem(key)||'null')||{drafts:{},pending:null}}catch{throw Error('本机脚本草稿无法读取，请保留正文后重试')}}
 function write(value){guard();storage.setItem(key,JSON.stringify(value));guard()}
 return {guard,read,
  draft(id){const data=read();const current=data.drafts[id||'new'];if(current)return clone(current)
   // Prior root integration already used origin|user as ownerId; only that
   // scoped key is safe to migrate without importing another API's draft.
   if(String(ownerId).includes('|')){let previous;try{previous=JSON.parse(storage.getItem(old(id))||'null')}catch{throw Error('旧本机草稿损坏，请先复制保留')}
    if(previous){data.drafts[id||'new']=previous;if(previous.pending&&!data.pending)data.pending=previous.pending;write(data);return clone(previous)}}
   return null
  },
  saveDraft(id,value){const data=read();data.drafts[id||'new']=clone(value);write(data)},
  clearDraft(id){const data=read();delete data.drafts[id||'new'];write(data);if(String(ownerId).includes('|'))storage.removeItem(old(id))},
  pending(value){const data=read();data.pending=value?clone(value):null;write(data)},
 }
}
export function createScriptOperations(client,store){
 let busy=false
 const methods={create:'createScript',append:'saveScriptVersion',select:'selectScriptVersion',archive:'archiveScript',import:'importScript'}
 async function lookup(pending){store.guard();let result;try{result=(await client.getScriptOperation(pending.body.operationId)).result}catch(error){if((error.status??error.response?.status)!==404)throw error}store.guard();return result}
 async function execute(pending){if(busy)throw Error('正在保存');busy=true;try{
  let result=await lookup(pending)
  if(!result){store.guard();const method=methods[pending.kind];if(!method)throw Error('不支持的脚本操作');result=['create','import'].includes(pending.kind)?await client[method](pending.body):await client[method](pending.docId,pending.body)}
  store.guard();store.pending(null);return result
 }finally{busy=false}}
 return {
  async run(request){store.guard();const existing=store.read().pending
   if(existing){const original=clone(existing);delete original.body.operationId;if(canonicalJson(original)!==canonicalJson(request))throw Error('先核实待核实脚本操作，再保存不同内容');return execute(existing)}
   if(!methods[request.kind])throw Error('不支持的脚本操作')
   const pending={...clone(request),body:{...clone(request.body),operationId:newOperationId()}};store.pending(pending);return execute(pending)
  },
  recover(){const pending=store.read().pending;if(!pending)throw Error('没有待核实操作');return execute(pending)},
  lookup(){const pending=store.read().pending;if(!pending)return null;return lookup(pending)},
 }
}
