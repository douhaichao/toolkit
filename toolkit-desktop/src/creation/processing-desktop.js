import {invoke} from '@tauri-apps/api/core'
import {api} from '../api'
import {fetch as nativeFetch} from '@tauri-apps/plugin-http'
import {extensionFromMime} from '../../../toolkit-web/web/src/creation/file-access.mjs'
import {guidedDesktopAdapter} from './guided-generation-desktop.js'
import {saveBytes} from '../mediaLibrary'
export async function processingLocalSource(file,source){
 const extension=file.extension||({image:'png',video:'mp4',audio:'wav'}[source.asset.mediaKind])
 const name=`作品输入-${source.output.outputRevisionId}-${source.index}-${crypto.randomUUID()}.${extension}`
 const path=await saveBytes('source-video',name,file.bytes)
 const actual=await invoke('creation_inspect_file',{path})
 if(actual.fingerprint!==source.asset.fingerprint)throw Error('本机输入副本与确切来源不一致，已停止处理')
 return {...file,path,name}
}
export function processingDesktopAdapter(outputs,queryByok){
 const base=guidedDesktopAdapter(outputs,queryByok)
 return {...base,capabilities:context=>{const original=base.capabilities(context),identity=base.identity(),owner=`${identity.scope}|${identity.ownerId}`;const guard=()=>{if(identity.currentIdentity()!==owner)throw Error('账号或服务已变化，请回原账号核实')};return {...original,
  async query(step,row){guard();if(step.op==='media')return api.get(`/api/video-watermark/jobs/${encodeURIComponent(step.taskId)}`);if(row.input.parameters.mode==='byok'){const value=await queryByok(step,row,guard);guard();return value}return api.get(`/api/proxy/gen/tasks/${encodeURIComponent(step.taskId)}`)},
  async saveOutput(row){guard();const response=await nativeFetch(row.result,{method:'GET'});if(!response.ok)throw Error('原处理结果暂不可读取');const mime=response.headers.get('content-type')||'',extension=extensionFromMime(mime),bytes=new Uint8Array(await response.arrayBuffer());guard();if(!bytes.byteLength||extension==='bin')throw Error('处理结果为空或格式不受支持，请在原工具核实');const actualKind=mime.startsWith('image/')?'image':mime.startsWith('audio/')?'audio':mime.startsWith('video/')?'video':null;if(actualKind!==row.mediaKind)throw Error('实际结果类型与任务返回不符');const path=await saveBytes('output',`处理-${row.operationId}.${extension}`,bytes);guard();const file=await invoke('creation_inspect_file',{path});guard();const saved=base.registry().rememberOutput(file);return {reference:saved.reference,fingerprint:saved.fingerprint,mediaKind:saved.kind}}
 }}}
}
