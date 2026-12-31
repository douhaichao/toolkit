import { getBaseUrl, getToken } from '../config'
import { publishCommand } from '../publish/client'
import { api } from './api/client.js'

let staged=null
const identity=()=>JSON.stringify([getBaseUrl(),getToken()])
export async function stageEngagementContext({receiptId,projectId}) {
 const owner=identity();const history=await publishCommand('publish_history')
 const receipt=history.receipts.find(row=>row.receiptId===receiptId)
 if(!receipt || identity()!==owner)throw Error('当前Toolkit账号没有此发布回执，请刷新发布记录')
 staged={owner,value:{receiptId, ...(projectId ? {projectId:Number(projectId)} : {}),operationId:crypto.randomUUID()}}
 return {receiptId,canonicalUrl:receipt.canonicalUrl}
}
export function stageExistingEngagementContext(contextId){staged={owner:identity(),value:{contextId}}}
export function consumeEngagementContext(){const pending=staged;staged=null;return pending?.owner===identity()?pending.value:null}
export async function listEngagementContexts(projectId){const {ensureEngagement}=await import('./session.js');await ensureEngagement();return api.get(`/api/engagement-contexts?projectId=${encodeURIComponent(projectId)}`)}
export function targetSnapshot(target){return {platform:target.platform,contentId:target.contentId,contentType:target.contentType,canonicalUrl:target.normalizedUrl,authorPlatformUid:target.authorId}}
export function freezeContextPayload(context,target,payload,submissionId=crypto.randomUUID()) {
 if(!context.executable)throw Error(context.blockingReason || '作品尚未核实，不能执行')
 const actual=targetSnapshot(target)
 if(Object.keys(actual).some(key=>actual[key]!==context.targetSnapshot?.[key]))throw Error('目标或作者已变化，请重新核对')
 return {...payload,engagementContext:{contextId:context.contextId,contextRevision:context.contextRevision,targetSnapshot:actual,submissionId}}
}
export function contextSubmission(contextId,storage=localStorage){
 const key=`xiats.engagement.submit.v1.${contextId}`
 return {load(){try{return JSON.parse(storage.getItem(key)||'null')}catch{return null}},save(value){storage.setItem(key,JSON.stringify(value))},clear(){storage.removeItem(key)}}
}
// Recovery only reads metadata and original tasks, never calls confirm/execute.
export async function recoverContextSubmission(contextId,pending,client=api){
 const context=await client.get(`/api/engagement-contexts/${contextId}`)
 const link=context.batches.find(row=>row.submissionId===pending.payload.engagementContext.submissionId)
 return link ? client.get(`/api/interaction-batches/${link.batchId}`) : null
}
