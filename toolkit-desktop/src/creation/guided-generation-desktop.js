import { invoke } from '@tauri-apps/api/core'
import { useUser } from '../store'
import { getBaseUrl } from '../config'
import { api, downloadAbsoluteToFile } from '../api'
import { cleanReference } from '../../../toolkit-web/web/src/creation/client.mjs'
import { createLocalAssetRegistry } from './local-assets.mjs'
export function guidedDesktopAdapter(outputs, queryByok) {
  const currentIdentity=()=>`${getBaseUrl()}|${useUser().me?.id||''}`
  const registry=()=>createLocalAssetRegistry(localStorage,useUser().me.id,undefined,getBaseUrl())
  return {
    projectPath:id=>`/projects/${id}`,
    async resolveProjectVideo(asset){
      const reference=cleanReference(asset.reference)
      if(asset.kind!=='video'||reference.storage_scope!=='local')throw Error('请在原设备选择已登记的本机视频')
      const file=await registry().verify(reference,path=>invoke('creation_inspect_file',{path}))
      return {file,reference}
    },
    identity:()=>({scope:getBaseUrl(),ownerId:useUser().me?.id,currentIdentity}),
    registry,
    capabilities:()=>{
      const identity=currentIdentity(), assertOwner=()=>{if(currentIdentity()!==identity)throw Error('账号或服务地址已变化，请回原账号继续')}
      return ({
      async makeTask(row){assertOwner();return {namespace:'local_generation',id:row.operationId,version:row.quoteSnapshot.inputFingerprint,storage_scope:'local',device_ref:registry().deviceRef()}},
      async query(step,row){
        assertOwner()
        if (step.op === 'compose') {
          const result = await api.get(`/api/dh/compose/${encodeURIComponent(step.taskId)}`)
          assertOwner()
          return { ...result, task_status: result.stage === 'done' ? 'SUCCEEDED' : (result.stage === 'failed' ? 'FAILED' : 'RUNNING'), video_url: result.final_url || '' }
        }
        if(row.input.parameters.mode==='byok'){if(!queryByok)throw Error('请在原设备原模式核实供应商任务');return queryByok(step,row)}
        return api.get(step.op==='retalk'?`/api/proxy/retalk/task/${encodeURIComponent(step.taskId)}`:`/api/proxy/gen/tasks/${encodeURIComponent(step.taskId)}`)
      },
      async saveOutput(row){
        assertOwner()
        const path=await downloadAbsoluteToFile(row.result,`作品-${row.operationId}.${row.mediaKind==='audio'?'wav':'mp4'}`,'output')
        if(!path)throw Error('未保存实际文件，请重试保存')
        const file=await invoke('creation_inspect_file',{path});assertOwner()
        const saved=registry().rememberOutput(file)
        return {reference:saved.reference,fingerprint:saved.fingerprint,mediaKind:saved.kind}
      },
    })},
  }
}
