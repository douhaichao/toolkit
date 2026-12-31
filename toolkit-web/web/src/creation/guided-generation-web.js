import api from '../api'
import { useUser } from '../store'
import { uploadAsset } from '../dhClient'
export function guidedWebAdapter(outputs) {
  const currentIdentity=()=>`${location.origin}|${useUser().me?.id||''}`
  return {
    projectPath:id=>`/console/projects/${id}`,
    identity:()=>({scope:location.origin,ownerId:useUser().me?.id,currentIdentity}),
    capabilities:context=>{
      const identity=currentIdentity(), assertOwner=()=>{if(currentIdentity()!==identity)throw Error('账号已变化，请回到原账号继续')}
      return ({
      async makeTask(row){assertOwner();const {data}=await api.post('/api/gen-history',{kind:'synth',title:'作品数字人合成',status:'running',inputs:JSON.stringify({operationId:row.operationId,projectId:context.projectId})});return {namespace:'gen_history',id:String(data.id),version:'1',storage_scope:'cloud'}},
      async checkpointTask(row,taskId){assertOwner();await api.patch(`/api/gen-history/${row.taskRef.id}`,{task_ref:taskId})},
      async query(step){assertOwner();return (await api.get(step.op==='retalk'?`/api/proxy/retalk/task/${encodeURIComponent(step.taskId)}`:`/api/proxy/gen/tasks/${encodeURIComponent(step.taskId)}`)).data},
      async saveOutput(row){
        assertOwner()
        const response=await fetch(row.result,{credentials:'omit'});if(!response.ok)throw Error('成片链接读取失败；请保留原任务，稍后重试保存')
        const blob=await response.blob();if(!blob.size)throw Error('成片内容为空')
        const audio=row.mediaKind==='audio', extension=audio?'wav':'mp4'
        assertOwner()
        const asset=await uploadAsset(new File([blob],`作品-${row.operationId}.${extension}`,{type:blob.type||(audio?'audio/wav':'video/mp4')}),audio?'audio':'reference')
        assertOwner()
        const verified=await outputs.verifyOutputAsset(context.projectId,{namespace:'dh_asset',id:String(asset.id),version:'1',storage_scope:'cloud'})
        assertOwner()
        await api.patch(`/api/gen-history/${row.taskRef.id}`,{status:row.state==='succeeded'?'success':'partial',outputs:JSON.stringify({asset_id:asset.id})})
        return {reference:verified.reference,fingerprint:verified.fingerprint,mediaKind:verified.mediaKind}
      },
    })},
  }
}
