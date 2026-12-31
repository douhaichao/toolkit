// Persist original write intents; never store bearer credentials.
const keyFor=(owner,project)=>`toolkit.templates.intents.v1:${encodeURIComponent(owner)}:${project}`
function scopedLegacyOwner(value){
  if(typeof value!=='string')return false
  const split=value.lastIndexOf('|')
  if(split<0||!/^\d+$/.test(value.slice(split+1)))return false
  try{const url=new URL(value.slice(0,split));return ['http:','https:'].includes(url.protocol)&&!url.username&&!url.password&&!url.search&&!url.hash}catch{return false}
}
export function createTemplateIntentStore(storage,ownerId,projectId,{legacyOwnerId}={}){
  const key=keyFor(ownerId,projectId)
  let entries={},warning='',legacyKey=null
  try{entries=JSON.parse(storage?.getItem(key)||'{}')}catch{warning='此浏览器无法读取待确认操作。请保留当前页面。'}
  function persist(){
    try{
      if(!storage)throw Error('storage unavailable')
      storage.setItem(key,JSON.stringify(entries))
      // Remove the old key only after every original request is durably copied.
      if(legacyKey){storage.removeItem(legacyKey);legacyKey=null}
      warning='';return true
    }catch{warning='浏览器无法持久保存原请求（可能超过存储额度）。本页仍可恢复，请勿关闭或切换账号，直到操作确认。';return false}
  }
  if(scopedLegacyOwner(legacyOwnerId)&&legacyOwnerId!==ownerId){
    try{
      const oldKey=keyFor(legacyOwnerId,projectId),raw=storage?.getItem(oldKey)
      if(raw){
        const old=JSON.parse(raw)
        for(const item of Object.values(old)){
          if(!item?.body?.operationId||typeof item.kind!=='string'||typeof item.serialized!=='string')throw Error('invalid legacy intent')
          if(Object.values(entries).some(current=>current.body.operationId===item.body.operationId&&current.serialized===item.serialized))continue
          // Both requests remain visible when old and new scopes have the same operation kind.
          entries[`migrated:${item.body.operationId}`]=item
        }
        legacyKey=oldKey;persist()
      }
    }catch{warning='旧版待确认操作无法完整迁移，请保留本机数据，不要新建重复请求。'}
  }
  return {
    begin(kind,payload){
      const serialized=JSON.stringify(payload),existing=Object.values(entries).filter(item=>item.kind===kind)
      if(existing.length){if(existing.length!==1||existing[0].serialized!==serialized)throw Error('上次操作结果尚未确认，请先恢复原请求；当前输入仍保留。');return structuredClone(existing[0].body)}
      const body={...JSON.parse(serialized),operationId:globalThis.crypto?.randomUUID?.()||`ct_${Date.now()}_${Math.random().toString(36).slice(2)}`}
      entries[kind]={kind,serialized,body};persist();return structuredClone(body)
    },
    complete(kind,operationId){
      const matches=Object.entries(entries).filter(([,item])=>item.kind===kind&&(!operationId||item.body.operationId===operationId))
      // Callers settling recovered requests identify the exact original operation.
      if(!operationId&&matches.length>1)throw Error('同类操作有多个待确认请求，请分别恢复原操作')
      for(const [entryKey]of matches)delete entries[entryKey]
      persist()
    },
    pending(){return structuredClone(Object.values(entries))},warning(){return warning},
  }
}
