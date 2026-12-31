import { computed, ref, watch, nextTick } from 'vue'
import { ElMessageBox } from '../i18n/messages.js'
import { createGuidedGeneration, loadGuidedContext } from './guided-generation.mjs'
import { creationError, cleanReference } from './client.mjs'
import { creationEnabled } from './features.mjs'

export function useGuidedGeneration({route,router,creation,outputs,adapter,script,tool}) {
  const active=computed(()=>creationEnabled && Boolean(route.query.creationProject)), context=ref(null), row=ref(null), error=ref(''), busy=ref(false), assets=ref([])
  let runner=null, retryOf=null, epoch=0, changingRoute=false
  const dirty=computed(()=>Boolean(context.value)&&script.value!==context.value.version.body)
  const blocked=computed(()=>active.value&&(!context.value||Boolean(row.value)||busy.value||script.value!==context.value.version.body))
  const status=computed(()=>row.value?.output?(['unknown','running'].includes(row.value.state)?'部分产物已保存；原尝试结果及费用仍待核实':'产物已保存到作品'):({prepared:'已保留生成意图，尚未确认提交',submitting:'提交结果待核实',running:'生成中',unknown:'结果未知，请核实原任务',succeeded:'生成完成，可保存产物',partial:'部分步骤完成，可保存现有产物',failed:'任务已失败',cancelled:'已取消'})[row.value?.state]||'使用已保存的准确脚本版本')
  async function replaceQuery(query){changingRoute=true;try{await router.replace({query});await nextTick()}finally{changingRoute=false}}
  async function initialize(){
    if(!active.value)return
    const ticket=++epoch;busy.value=true;error.value=''
    try {
      const identity=adapter.identity();if(!identity.ownerId)throw Error('请先登录后继续项目生成')
      const value=await loadGuidedContext({query:route.query,creation,outputs});if(ticket!==epoch||identity.currentIdentity()!==`${identity.scope}|${identity.ownerId}`)return
      context.value=value;script.value=value.version.body
      runner=createGuidedGeneration({storage:localStorage,...identity,projectId:value.projectId,client:outputs,...adapter.capabilities(value),onChange:r=>{if(ticket===epoch)row.value=r}})
      const listed=await creation.listAssets({limit:100})
      if(ticket!==epoch || identity.currentIdentity()!==`${identity.scope}|${identity.ownerId}`)return
      assets.value=(listed.rows||[]).filter(a=>value.project.references.some(r=>r.namespace==='creation_asset'&&String(r.id)===String(a.id)&&String(r.version)===String(a.version)))
      row.value=value.attempt ? runner.read(value.attempt.operationId) : runner.list().filter(r=>r.execution?.tool===tool).at(-1)||null
      if(value.attempt&&!row.value) {row.value={...value.attempt,attempt:value.attempt,remoteOnly:true};error.value='缺少原设备的执行检查点。可以查看原尝试；不会重新提交或推测结果。'}
    }catch(e){if(ticket===epoch)error.value=creationError(e)}finally{if(ticket===epoch)busy.value=false}
  }
  function assertReady(){if(!active.value)return; if(!context.value||!runner)throw Error(error.value||'项目尚未载入');if(script.value!==context.value.version.body)throw Error('正文已修改，请先将修改保存为新脚本版本，再继续');if(row.value)throw Error('已有生成尝试，请核实原结果，或明确新建尝试')}
  async function generate(request,execute){
    if(!creationEnabled)return
    assertReady();const ticket=epoch, currentRunner=runner;const assertContext=()=>{if(ticket!==epoch)throw Error('作品上下文已变化，原任务记录仍保留；请在原作品核实')};busy.value=true;error.value=''
    try {
      const r=await currentRunner.prepare({...request,operationId:crypto.randomUUID(),scriptVersion:context.value.selection,execution:{...request.execution,tool},...(retryOf?{retryOf,acknowledgeDuplicateRisk:true}:{})})
      assertContext();row.value=r
      await replaceQuery({...route.query,creationProject:String(context.value.projectId),scriptDoc:String(context.value.selection.docId),scriptVersion:String(context.value.selection.versionId),creationAttempt:String(r.attempt.attemptId)})
      assertContext();const result=await currentRunner.run(r.operationId,execute);assertContext();row.value=result
      try{await currentRunner.save(result.operationId);assertContext()}catch(e){assertContext();error.value='成片已生成，保存尚未完成：'+creationError(e)}
      return result
    }catch(e){if(ticket===epoch)error.value=creationError(e);throw e}finally{if(ticket===epoch)busy.value=false}
  }
  async function recover(){if(!creationEnabled||!runner||!row.value||row.value.remoteOnly)return;busy.value=true;error.value='';try{row.value=await runner.recover(row.value.operationId)}catch(e){error.value=creationError(e)}finally{busy.value=false}}
  async function save(){if(!creationEnabled)return;busy.value=true;error.value='';try{await runner.save(row.value.operationId)}catch(e){error.value=creationError(e)}finally{busy.value=false}}
  async function newAttempt(){
    if(!creationEnabled)return
    try{await ElMessageBox.confirm('这会创建新的生成尝试并重新确认费用。原任务可能仍在执行或已经扣费，重复生成可能再次收费。旧记录仍然保留。','新建生成尝试',{confirmButtonText:'我了解，准备新尝试',cancelButtonText:'保留原尝试',type:'warning'})}catch{return}
    retryOf=row.value?.attempt?.attemptId||null;row.value=null;error.value='';const query={...route.query};delete query.creationAttempt;await replaceQuery(query)
  }
  async function saveScript(){
    if(!creationEnabled||!context.value||row.value||!script.value.trim())return
    const ticket=epoch, identity=adapter.identity(), identityKey=`${identity.scope}|${identity.ownerId}`, projectId=context.value.projectId
    const assertCurrent=()=>{if(ticket!==epoch||identity.currentIdentity()!==identityKey||context.value?.projectId!==projectId)throw Error('账号或作品已变化，草稿已保留在原账号')}
    const key=`xiats.guided-script.v1.${encodeURIComponent(identityKey)}.${projectId}`
    busy.value=true;error.value=''
    try{
      const body=script.value
      let pending=JSON.parse(localStorage.getItem(key)||'null')
      if(!pending){
        const doc=await creation.getScript(context.value.selection.docId);assertCurrent()
        pending={docId:doc.docId,body:{body,expectedRev:doc.rev,parentVersionId:context.value.selection.versionId,sourceRefs:(context.value.version.sourceRefs||[]).map(cleanReference),operation:'manual_save',operationId:crypto.randomUUID()}}
        localStorage.setItem(key,JSON.stringify(pending))
      }
      let result
      try{result=(await creation.getScriptOperation(pending.body.operationId)).result}catch(e){if((e.status??e.response?.status)!==404)throw e}
      assertCurrent()
      if(!result)result=await creation.saveScriptVersion(pending.docId,pending.body)
      assertCurrent()
      const version=await creation.getScriptVersion(projectId,pending.docId,result.versionId);assertCurrent()
      context.value.selection={docId:pending.docId,versionId:version.versionId};context.value.version=version
      if(script.value===pending.body.body)script.value=version.body
      localStorage.removeItem(key)
      await replaceQuery({...route.query,scriptDoc:String(pending.docId),scriptVersion:String(version.versionId)})
    }catch(e){error.value=creationError(e)}finally{busy.value=false}
  }
  watch(()=>[route.query.creationProject,route.query.scriptDoc,route.query.scriptVersion,route.query.creationAttempt,adapter.identity().ownerId,adapter.identity().scope],()=>{
    if(!creationEnabled||changingRoute)return
    ++epoch;context.value=null;row.value=null;assets.value=[];runner=null;retryOf=null;error.value='';script.value=''
    if(active.value)initialize()
  })
  const back=()=>{if(!creationEnabled)return;const id=context.value?.projectId||route.query.creationProject;return router.push({path:adapter.projectPath?adapter.projectPath(id):`/projects/${id}`})}
  return {active,context,row,error,busy,assets,blocked,status,dirty,saveScript,initialize,assertReady,generate,recover,save,newAttempt,back}
}
