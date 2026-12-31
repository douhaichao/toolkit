// Shared by Web and Desktop; the caller supplies its existing authenticated transport.
export function createInsightClient(request) {
 async function call(method,path,body,query) {
  const result=await request(method,path,body,query)
  if(result?.code!==0) throw new Error(result?.message || '无法读取接力记录')
  return result.data
 }
 const base=id=>`/api/v1/creation/projects/${encodeURIComponent(id)}/analysis`
 return {
  input:(id,body)=>call('POST',`${base(id)}/input`,body),
  linkReport:(id,body)=>call('POST',`${base(id)}/reports`,body),
  project:id=>call('GET',`/api/v1/creation/projects/${encodeURIComponent(id)}`),
  report:(id,query)=>call('GET',`${base(id)}/report`,undefined,query),
  corrections:(id,query)=>call('GET',`${base(id)}/corrections`,undefined,query),
  save:(id,body)=>call('POST',`${base(id)}/corrections`,body),
  candidate:(id,body)=>call('POST',`${base(id)}/candidates`,body),
  getCandidate:(id,candidateId)=>call('GET',`${base(id)}/candidates/${candidateId}`),
  apply:(id,candidateId,body)=>call('POST',`${base(id)}/candidates/${candidateId}/apply`,body),
  scripts:id=>call('GET','/api/v1/script/docs',undefined,{projectId:id,limit:100}),
  script:id=>call('GET',`/api/v1/script/docs/${id}`),
  operation:id=>call('GET',`/api/v1/script/operations/${encodeURIComponent(id)}`),
  scriptVersion:(id,version)=>call('GET',`/api/v1/script/docs/${id}/versions/${version}`),
 }
}
// Offsets use Unicode code points, as Python does, rather than UTF-16 code units.
export function textRanges(text) {
 const rows=[]; let cursor=0
 for(const line of String(text || '').split('\n')) {const count=[...line].length;if(line.trim())rows.push({start:cursor,end:cursor+count,text:line});cursor+=count+1}
 return rows
}
export function selectedText(text,ranges) { const chars=[...text];return ranges.map(r=>chars.slice(r.start,r.end).join('')).join('\n\n') }
export function previewBody(parent,paragraphs,indexes) {return parent+'\n\n'+indexes.map(i=>paragraphs[i]).join('\n\n')}
export function localSelectionPayload(text,ranges) {return {text:selectedText(text,ranges),timeMarkers:[]}}
function canonical(value) {
 if(Array.isArray(value))return value.map(canonical)
 if(value && typeof value==='object')return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])]))
 return value
}
export async function localReportFingerprint(report,cryptoApi=globalThis.crypto) {
 if(!report?.id || !report?.transcript)throw new Error('原设备报告不存在或没有对白')
 // Includes the actual original transcript, never credentials or local source paths.
 const bytes=new TextEncoder().encode(JSON.stringify(canonical({id:String(report.id),attempt:report.attempt_no ?? report.attempts?.length ?? 0,transcript:report.transcript})))
 const hash=await cryptoApi.subtle.digest('SHA-256',bytes)
 return 'sha256:'+Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('')
}
export function insightDeviceRef(storage,ownerKey) {
 const key=`xiats.insight.device.v1.${ownerKey}`;let value=storage.getItem(key)
 if(!value){value=globalThis.crypto.randomUUID();storage.setItem(key,value)}return value
}
export function draftStore(storage,context) {
 const key='xiats.insight.draft.v1.'+JSON.stringify(context)
 return {load(){try{return JSON.parse(storage.getItem(key)||'null')}catch{return null}},save(value){storage.setItem(key,JSON.stringify(value))},clear(){storage.removeItem(key)}}
}
// A durable, frozen operation can be retried after a lost response without changing its id.
export async function executeInsightPending({pending,client,projectId,persist,verify,isCurrent}) {
 if(!persist())throw Error('无法保存重试记录，请复制编辑内容并修复本机存储后再继续')
 if(!isCurrent())throw Error('账号或报告已切换')
 if(pending.type==='apply' && client.operation){
  let recovered
  try{recovered=await client.operation(pending.payload.operationId)}
  catch(error){if((error?.status ?? error?.response?.status)!==404)throw error}
  if(!isCurrent())throw Error('账号或报告已切换')
  if(recovered){
   if(recovered.action!=='append' || recovered.result?.docId!==pending.payload.docId)throw Error('原操作与目标脚本不匹配，请核对历史版本')
   return recovered.result
  }
 }
 await verify()
 if(!isCurrent())throw Error('账号或报告已切换')
 const result=pending.type==='apply'
  ? await client.apply(projectId,pending.candidateId,pending.payload)
  : await client[pending.type](projectId,pending.payload)
 if(!isCurrent())throw Error('账号或报告已切换')
 return result
}
