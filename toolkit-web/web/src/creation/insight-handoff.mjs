import { cleanReference } from './client.mjs'
export function parseInsightAsset(value) {
 if(value==null || value==='')return null
 const ref=cleanReference(JSON.parse(String(value)))
 if(!ref?.namespace || !ref.id || !ref.version || !['cloud','local'].includes(ref.storage_scope))throw Error('作品素材引用无效，请回作品重新选择')
 return ref
}
export async function loadInsightAsset({client,projectId,assetRef,identity,importAsset}) {
 const owner=identity();if(!owner)throw Error('请先登录')
 const value=await client.input(projectId,{assetRef})
 const assertCurrent=()=>{if(identity()!==owner)throw Error('账号已切换，请重新载入素材')}
 assertCurrent();const result=await importAsset(value,assertCurrent);assertCurrent();return result
}
export function createReportLinkStore(storage,owner,projectId,uuid=()=>crypto.randomUUID()) {
 const key='xiats.insight.links.v1.'+JSON.stringify([owner,String(projectId)])
 const read=()=>JSON.parse(storage.getItem(key)||'{}')
 const write=value=>storage.setItem(key,JSON.stringify(value))
 return {
  pending(){return read().pending||null},tracked(){return read().tracked||null},
  track(id,local){write({...read(),tracked:{id:String(id),local:!!local}})},
  prepare(reportRef,expectedProjectRev){const state=read();if(state.pending){if(JSON.stringify(state.pending.reportRef)!==JSON.stringify(reportRef))throw Error('还有待恢复的报告关联请求');return state.pending}const pending={operationId:uuid(),expectedProjectRev,reportRef};write({...state,pending});return pending},
  rebase(rev){const state=read();if(!state.pending)throw Error('没有待恢复请求');state.pending={...state.pending,operationId:uuid(),expectedProjectRev:rev};write(state);return state.pending},
  complete(operationId){const state=read();if(state.pending?.operationId===operationId)write({})},
 }
}
export async function reportReference(report,{local=false,deviceRef='',cryptoApi=globalThis.crypto}={}) {
 if(!report?.id)throw Error('请先打开原报告')
 if(!local){if(!Number.isInteger(Number(report.attempt_no)) || Number(report.attempt_no)<1)throw Error('原报告版本尚未读到');return {namespace:'video_insight',id:String(report.id),version:String(report.attempt_no),storage_scope:'cloud',device_ref:''}}
 if(!['success','partial_success','failed'].includes(report.status))throw Error('本机报告仍在执行，请完成后关联')
 let version
 if(report.transcript){const {localReportFingerprint}=await import('./insight-client.mjs');version=await localReportFingerprint(report,cryptoApi)}
 else {const bytes=new TextEncoder().encode(JSON.stringify({id:report.id,attempt:report.attempt_no??report.attempts?.length??0,visual:report.visual_evidence,ocr:report.ocr,analysis:report.analysis}));version='sha256:'+Array.from(new Uint8Array(await cryptoApi.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('')}
 return {namespace:'local_insight',id:String(report.id),version,storage_scope:'local',device_ref:deviceRef}
}
export async function openExactInsightReport(reference,{readCloud,readLocal,deviceRef,assertCurrent}) {
 let report
 if(reference.namespace==='video_insight'&&reference.storage_scope==='cloud')report=await readCloud(reference.id)
 else if(reference.namespace==='local_insight'&&reference.storage_scope==='local'){
  if(reference.device_ref!==deviceRef)throw Error('此报告只在原设备，请在原设备继续')
  report=await readLocal(reference.id)
 }else throw Error('此入口只接受原视频解析报告')
 assertCurrent()
 const actual=await reportReference(report,{local:reference.storage_scope==='local',deviceRef})
 assertCurrent()
 if(actual.id!==reference.id||actual.version!==reference.version)throw Error('原报告版本已变化，未打开最新版本；请回作品核对')
 return report
}
