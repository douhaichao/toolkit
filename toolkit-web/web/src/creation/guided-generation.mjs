import { canonicalJson, hashBytes, normalizeGenerationInput, fingerprintInput, cleanOutputReference } from './generation-attempts.mjs'
const clone = value => JSON.parse(JSON.stringify(value))
const numeric = value => { const id=Number(value); if(!Number.isSafeInteger(id)||id<1)throw Error('需要已保存的项目和脚本版本'); return id }
export async function loadGuidedContext({query,creation,outputs}) {
  if(!query.creationProject)return null
  const projectId=numeric(query.creationProject), project=await creation.getProject(projectId)
  const attempt=query.creationAttempt ? await outputs.getAttempt(projectId,numeric(query.creationAttempt)) : null
  const selection=attempt?.input?.scriptVersion || {docId:numeric(query.scriptDoc),versionId:numeric(query.scriptVersion)}
  const version=await creation.getScriptVersion(projectId,selection.docId,selection.versionId)
  return {projectId,project,attempt,selection,version}
}
// Navigation only. Never exposes the private execution plan and never authorizes a replay.
export function lookupGuidedAttemptTool(storage,{scope,ownerId,projectId,attemptId}) {
  if(!scope||!Number.isSafeInteger(Number(ownerId))||Number(ownerId)<1||!Number.isSafeInteger(Number(projectId))||Number(projectId)<1||!Number.isSafeInteger(Number(attemptId))||Number(attemptId)<1)return null
  try{
    const key=`xiats.guided-generation.v1.${encodeURIComponent(scope)}.${ownerId}.${projectId}`
    const rows=JSON.parse(storage.getItem(key)||'{}')
    const row=Object.values(rows).find(item=>Number(item?.projectId)===Number(projectId)&&Number(item?.attempt?.attemptId)===Number(attemptId))
    return ['digital-human','video-rewrite','media-tools','image-process','image-editor'].includes(row?.execution?.tool)?row.execution.tool:null
  }catch{return null}
}
export async function toolFingerprint(value) { return (await hashBytes(new TextEncoder().encode(canonicalJson(value)))).slice(7) }

// Private local execution journal. Provider URLs and local paths never enter shared metadata.
// The lock covers the full execution. An existing operation is never executed again,
// including when the previous process died before receiving a submission response.
export function createGuidedGeneration({storage,scope,ownerId,currentIdentity,projectId,client,makeTask,checkpointTask,saveOutput,query,withLock,onChange=()=>{}}) {
  const identity=`${scope}|${ownerId}`, key=`xiats.guided-generation.v1.${encodeURIComponent(scope)}.${ownerId}.${projectId}`
  const assertOwner=()=>{if(!ownerId||currentIdentity()!==identity)throw Error('账号或服务地址已变化，请回到原账号核实任务')}
  const lock=withLock||((name,fn)=>{if(!globalThis.navigator?.locks)throw Error('当前环境无法锁定生成操作，请升级客户端');return navigator.locks.request(name,fn)})
  function all(){assertOwner();const rows=JSON.parse(storage.getItem(key)||'{}');if(!rows||Array.isArray(rows))throw Error('本机生成记录不可读取');return rows}
  function read(op){return clone(all()[op]||null)}
  function write(row){assertOwner();const rows=all();rows[row.operationId]=clone(row);storage.setItem(key,JSON.stringify(rows));onChange(clone(row));return row}
  // A received task ID records a charge that already happened. If identity changed
  // while submission was in flight, retain only that receipt in the frozen owner's
  // existing local journal. Never sync or notify the newly selected account.
  function retainOriginalReceipt(row,index,taskId) {
    const rows=JSON.parse(storage.getItem(key)||'{}')
    if(!rows||typeof rows!=='object'||Array.isArray(rows))throw Error('本机生成记录不可读取')
    const original=rows[row.operationId], step=original?.steps?.[index]
    if(!original||original.operationId!==row.operationId||original.projectId!==projectId
      ||original.attempt?.attemptId!==row.attempt?.attemptId
      ||original.quoteSnapshot?.inputFingerprint!==row.quoteSnapshot?.inputFingerprint
      ||!step||step.op!==row.steps[index]?.op||step.produces!==row.steps[index]?.produces
      ||!['prepared','submitting','running'].includes(step.state)
      ||(step.taskId&&step.taskId!==String(taskId)))throw Error('原任务检查点已变化，请保留记录并核实供应商任务')
    step.taskId=String(taskId);step.state='running'
    storage.setItem(key,JSON.stringify(rows))
  }
  function required(op){const row=read(op);if(!row)throw Error('需要原设备的生成检查点；不会重新提交');return row}
  async function sync(row,state){assertOwner();const remote=await client.updateAttempt(projectId,row.attempt.attemptId,{expectedRev:row.attempt.rev,state,taskRef:row.taskRef||undefined,feeStatus:state==='unknown'?'pending':row.input.parameters.mode==='byok'?'external_unknown':'pending'});assertOwner();row.attempt=remote;row.state=state;write(row)}
  function setResult(row,url,kind,partial,index='stage') {
    const stage=partial?`partial_${index}`:'complete'
    if(row.resultStage!==stage){if(row.output)row.previousOutputs=[...(row.previousOutputs||[]),row.output];row.output=null;row.savedAsset=null}
    row.result=url;row.mediaKind=kind;row.partialEvidence=partial;row.resultStage=stage
  }
  function retainPartial(row) {
    const index=row.steps.findLastIndex(step=>step?.state==='succeeded'&&/^https?:/.test(step.url||''))
    if(index<0)return
    const step=row.steps[index];setResult(row,step.url,step.mediaKind||(step.op==='tts'?'audio':'video'),true,index);write(row)
  }
  async function prepare(request){return lock(key,async()=>{
    assertOwner(); if(!/^[A-Za-z0-9_-]{1,80}$/.test(request.operationId))throw Error('无效操作号')
    const input=normalizeGenerationInput({scriptVersion:request.scriptVersion,assetRefs:request.assetRefs,parameters:{...request.parameters,toolInputFingerprint:await toolFingerprint({toolInput:request.toolInput,execution:request.execution})}})
    const previous=read(request.operationId)
    if(previous){if(canonicalJson(previous.input)!==canonicalJson(input)||previous.quoteSnapshot.amount!==(input.parameters.mode==='official'?request.quote?.amount:null))throw Error('同一操作的输入或报价已变化，请核实原尝试');return previous}
    if(input.parameters.mode==='official'&&(!Number.isFinite(request.quote?.amount)||request.quote.amount<0))throw Error('缺少当前输入的有效报价，请重新获取并确认')
    const quoteSnapshot={inputFingerprint:await fingerprintInput(input),mode:input.parameters.mode,provider:input.parameters.provider,currency:input.parameters.mode==='official'?'CNY':null,amount:input.parameters.mode==='official'?request.quote.amount:null,feeStatus:input.parameters.mode==='official'?'estimated':'external_unknown',quotedAt:new Date().toISOString()}
    const row={operationId:request.operationId,projectId,input,quoteSnapshot,execution:clone(request.execution),state:'prepared',steps:[],taskRef:null,attempt:null,result:null,output:null,started:false,retryOf:request.retryOf||null}
    write(row)
    row.attempt=await client.createAttempt(projectId,{operationId:row.operationId,input,quoteSnapshot,...(request.retryOf?{retryOf:request.retryOf,acknowledgeDuplicateRisk:request.acknowledgeDuplicateRisk===true}:{})})
    write(row);return clone(row)
  })}
  async function run(op,execute){return lock(key,async()=>{
    const row=required(op);if(row.started||row.state!=='prepared'||!row.attempt)throw Error('原尝试已提交或待核实，不能重复执行；请只读恢复')
    row.started=true;write(row)
    try {
      await sync(row,'submitting')
      row.taskRef=cleanOutputReference(await makeTask(clone(row)));write(row)
      await sync(row,'running')
      let index=-1
      const hooks={
        assertExecution:assertOwner,
        async beforeSubmit(){assertOwner();if(index<0)throw Error('缺少原步骤检查点');row.steps[index].state='submitting';write(row);await sync(row,'running');assertOwner()},
        async onStep(step,i){assertOwner();index=i;row.steps[i]={op:step.op,produces:step.produces||'',mediaKind:step.mediaKind||null,state:'prepared'};write(row);await sync(row,'running')},
        async onTaskRef(taskId){
          if(index<0||!taskId)throw Error('缺少原任务检查点')
          if(currentIdentity()!==identity)retainOriginalReceipt(row,index,taskId)
          assertOwner();row.steps[index].taskId=String(taskId);row.steps[index].state='running';write(row)
          await checkpointTask?.(clone(row),String(taskId));await sync(row,'running')
        },
        async onStepResult(step,i,url){assertOwner();row.steps[i]={...row.steps[i],op:step.op,produces:step.produces||'',state:'succeeded',url};write(row)},
      }
      const result=await execute(hooks,clone(row.execution));assertOwner()
      if(!result?.result)throw Error('供应商尚未返回完整成片')
      setResult(row,result.result,result.mediaKind||'video',Boolean(result.partial),row.steps.length-1);write(row);await sync(row,result.partial?'partial':'succeeded');return clone(row)
    } catch(e){try{if(!['succeeded','partial'].includes(row.state))await sync(row,'unknown')}catch{}try{retainPartial(row)}catch{}throw e}
  })}
  async function recover(op){return lock(key,async()=>{
    const row=required(op);if(!row.attempt){const list=await client.listAttempts(projectId);assertOwner();row.attempt=(list.rows||[]).find(item=>item.operationId===row.operationId);if(!row.attempt)return row;write(row)}
    const remote=await client.getAttempt(projectId,row.attempt.attemptId);assertOwner();if(canonicalJson(remote.input)!==canonicalJson(row.input)||remote.operationId!==row.operationId)throw Error('原任务输入不一致，请保留检查点并核实');row.attempt=remote;row.state=remote.state;row.taskRef=remote.taskRef||row.taskRef;write(row)
    if(['succeeded','partial','failed','cancelled'].includes(row.state))return clone(row)
    if(!row.started || row.state==='prepared')return clone(row) // Never resume a prepared execution after reopening.
    retainPartial(row)
    const step=row.steps.at(-1)
    if(step?.taskId&&step.state!=='succeeded'&&query){
      const result=await query(clone(step),clone(row));assertOwner()
      const state=String(result?.task_status||result?.status||'').toUpperCase()
      if(['SUCCEEDED','SUCCESS'].includes(state)){
        const url=result.video_url||result.audio_url||(result.image_urls||[])[0]
        if(url){step.url=url;step.state='succeeded';write(row)}
      } else if(['FAILED','ERROR','CANCELED','CANCELLED'].includes(state)){
        step.state='failed';write(row)
        const prior=row.steps.filter(item=>item?.state==='succeeded'&&/^https?:/.test(item.url||'')).at(-1)
        if(prior){retainPartial(row);await sync(row,'partial')}
        else await sync(row,'failed')
        return clone(row)
      }
    }
    if(step?.state==='succeeded'&&/^https?:/.test(step.url||'')){setResult(row,step.url,step.mediaKind||(step.op==='tts'?'audio':'video'),step.produces!=='result_url',row.steps.length-1);write(row);await sync(row,step.produces==='result_url'?'succeeded':'partial')}
    else if(row.state!=='unknown')await sync(row,'unknown')
    return clone(row)
  })}
  async function save(op){return lock(key,async()=>{
    const row=required(op);if(row.output)return row.output
    if((!['succeeded','partial'].includes(row.state)&&!(['unknown','running'].includes(row.state)&&row.partialEvidence))||!row.result)throw Error('尚无可保存的已完成产物，请先核实任务')
    if(!row.savedAsset){row.savedAsset=await saveOutput(clone(row));assertOwner();write(row)}
    const output=await client.registerOutput(projectId,{operationId:row.state==='succeeded'?`${row.operationId}_out`:`${row.operationId}_${row.resultStage||'partial'}`,mediaKind:row.mediaKind||'video',productionKind:'generated',...row.input,outputAssets:[row.savedAsset],taskRef:row.taskRef,attemptId:row.attempt.attemptId,completion:row.state==='succeeded'?'complete':'partial'})
    assertOwner();row.output=output;write(row);return clone(output)
  })}
  return {prepare,run,recover,save,read,list:()=>Object.values(all()).map(clone),key}
}
