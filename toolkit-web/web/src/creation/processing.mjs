import { cleanOutputReference, canonicalJson } from './generation-attempts.mjs'
const positive=value=>{const n=Number(value);if(!Number.isSafeInteger(n)||n<1)throw Error('缺少确切作品或产物版本');return n}
export async function loadProcessingSource({query,outputs,kind}) {
 const projectId=positive(query.creationProject),outputId=positive(query.sourceOutput),index=Number(query.sourceIndex??0)
 const output=await outputs.getOutput(projectId,outputId)
 if(output.projectId!==projectId||output.outputRevisionId!==outputId||output.completion!=='complete')throw Error('需要同作品已完成的确切产物')
 if(!Number.isSafeInteger(index)||index<0||index>=output.assets.length)throw Error('所选产物页不存在')
 const asset=output.assets[index]
 if(asset.mediaKind!==kind||canonicalJson(asset.reference)!==canonicalJson(output.outputAssetRefs[index]))throw Error('此工具不支持所选文件类型或版本')
 const file=await outputs.readProcessingSource(asset,output)
 const extension=file.extension||({'image/png':'png','image/jpeg':'jpg','image/webp':'webp','video/mp4':'mp4','video/quicktime':'mov'}[file.mime])
 if(!((kind==='image'?['png','jpg','jpeg','webp']:['mp4','mov','m4v']).includes(extension)))throw Error('所选真实文件格式不在原工具支持范围，请选择另一份产物')
 return {projectId,output,asset,index,file}
}
export function processingRequest({source,tool,mode,model,quote,options,outputKind}) {
 if(!['image','video','audio'].includes(outputKind||source.asset.mediaKind))throw Error('当前项目交付不支持此处理结果类型')
 return {scriptVersion:source.output.scriptVersion||null,assetRefs:[cleanOutputReference(source.asset.reference)],parameters:{mode,provider:tool==='media-tools'?'aliyun-ims':'dashscope',model},quote:{amount:quote},toolInput:{sourceOutput:source.output.outputRevisionId,index:source.index,fingerprint:source.asset.fingerprint,options},execution:{tool,sourceOutput:source.output.outputRevisionId,sourceIndex:source.index,outputKind:outputKind||source.asset.mediaKind,options}}
}
export async function executeMediaProcessing({hooks,execution,capabilities}) {
 const step={op:'media',produces:'result_url',mediaKind:execution.outputKind};await hooks.onStep(step,0)
 hooks.assertExecution();const pre=await capabilities.presign();hooks.assertExecution()
 // IMS returns its original job before its charged start. Preserve it before upload/start.
 await hooks.onTaskRef(String(pre.id));await capabilities.upload(pre);await hooks.beforeSubmit();hooks.assertExecution()
 await capabilities.start(pre.id,execution.options)
 const result=await capabilities.poll(pre.id);hooks.assertExecution()
 if(result.status!=='success'||!result.video_url)throw Error(result.error||'原处理任务尚未完成，请只读查询')
 await hooks.onStepResult(step,0,result.video_url)
 return {result:result.video_url,mediaKind:execution.outputKind}
}
export async function executeImageProcessing({hooks,execution,capabilities}) {
 const step={op:'image',produces:'result_url',mediaKind:'image'};await hooks.onStep(step,0)
 hooks.assertExecution();const source=await capabilities.upload();await hooks.beforeSubmit();hooks.assertExecution()
 const sub=await capabilities.submit(source,execution.options)
 await hooks.onTaskRef(sub.task_id)
 const result=await capabilities.poll(sub.task_id);hooks.assertExecution()
 const urls=result.image_urls||[]
 if(String(result.task_status).toUpperCase()!=='SUCCEEDED'||urls.length!==1)throw Error('图片结果未完成或返回数量与本次单图请求不符，请核实原任务')
 await hooks.onStepResult(step,0,urls[0]);return {result:urls[0],mediaKind:'image'}
}
export async function pollProcessingTask(query,guard,{interval=4000,timeout=35*60*1000}={}) {
 const deadline=Date.now()+timeout
 while(Date.now()<deadline){guard();let result;try{result=await query()}catch(e){guard();if(e.status>=400&&e.status<500)throw e}guard();const status=String(result?.task_status||result?.status||'').toUpperCase();if(['SUCCESS','SUCCEEDED'].includes(status))return result;if(['FAILED','ERROR','CANCELED','CANCELLED'].includes(status))throw Error(result.error||result.message||'原任务失败，请核实原账单');await new Promise(resolve=>setTimeout(resolve,interval))}
 throw Error('原任务尚未确认完成，请使用只读核实，不要重复提交')
}
