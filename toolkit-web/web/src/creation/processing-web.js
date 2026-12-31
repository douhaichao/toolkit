import api from '../api'
import {guidedWebAdapter} from './guided-generation-web.js'
import {uploadAsset} from '../dhClient'
import {extensionFromMime} from './file-access.mjs'
export function processingWebAdapter(outputs){
 const base=guidedWebAdapter(outputs)
 return {...base,capabilities:context=>{
  const original=base.capabilities(context),identity=base.identity(),owner=`${identity.scope}|${identity.ownerId}`
  const guard=()=>{if(identity.currentIdentity()!==owner)throw Error('账号已变化，请回原账号核实')}
  return {...original,
   async makeTask(row){guard();const {data}=await api.post('/api/gen-history',{kind:row.execution.tool==='media-tools'?'media-process':'imgproc',title:'作品媒体处理',status:'running',inputs:JSON.stringify({operationId:row.operationId,projectId:context.projectId,sourceOutput:row.execution.sourceOutput})});guard();return {namespace:'gen_history',id:String(data.id),version:'1',storage_scope:'cloud'}},
   async checkpointTask(row,id){guard();await api.patch(`/api/gen-history/${row.taskRef.id}`,{task_ref:row.execution.tool==='media-tools'?`watermark:${id}`:id})},
   async query(step){guard();return (await api.get(step.op==='media'?`/api/video-watermark/jobs/${encodeURIComponent(step.taskId)}`:`/api/proxy/gen/tasks/${encodeURIComponent(step.taskId)}`)).data},
   async saveOutput(row){guard();const response=await fetch(row.result,{credentials:'omit'});if(!response.ok)throw Error('原处理结果暂不可读取');const blob=await response.blob();guard();if(!blob.size)throw Error('处理结果为空');const extension=extensionFromMime(blob.type);if(extension==='bin')throw Error('处理结果格式不受当前素材工具支持，请到原工具核实');const kind=row.mediaKind==='image'?'product':row.mediaKind==='audio'?'audio':'reference';const asset=await uploadAsset(new File([blob],`处理-${row.operationId}.${extension}`,{type:blob.type}),kind);guard();const verified=await outputs.verifyOutputAsset(context.projectId,{namespace:'dh_asset',id:String(asset.id),version:'1',storage_scope:'cloud'});guard();if(verified.mediaKind!==row.mediaKind)throw Error('实际结果类型与任务返回不符');await api.patch(`/api/gen-history/${row.taskRef.id}`,{status:'success',outputs:JSON.stringify({asset_id:asset.id})});return {reference:verified.reference,fingerprint:verified.fingerprint,mediaKind:verified.mediaKind}}
  }
 }}
}
