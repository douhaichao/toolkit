import {computed,ref,watch,nextTick,onBeforeUnmount} from 'vue'
import {ElMessageBox} from '../i18n/messages.js'
import {createGuidedGeneration} from './guided-generation.mjs'
import {loadProcessingSource,processingRequest} from './processing.mjs'
import {creationEnabled} from './features.mjs'
export function useProcessing({route,router,outputs,adapter,tool,kind,onSource,onReset=()=>{}}) {
 const active=computed(()=>creationEnabled&&Boolean(route.query.creationProject)),source=ref(null),row=ref(null),busy=ref(false),error=ref('')
 let epoch=0,runner=null,retryOf=null,changing=false
 const blocked=computed(()=>active.value&&(!source.value||!!row.value||busy.value))
 const current=()=>adapter.identity(), stamp=()=>`${current().scope}|${current().ownerId}`
 async function replace(query){changing=true;try{await router.replace({query});await nextTick()}finally{changing=false}}
 async function initialize(){if(!creationEnabled)return;const ticket=++epoch;if(active.value||source.value)onReset();source.value=null;row.value=null;runner=null;retryOf=null;error.value='';busy.value=false;if(!active.value)return
  const identity=current(),owner=stamp(),projectId=Number(route.query.creationProject);busy.value=true
  const guard=()=>{if(ticket!==epoch||stamp()!==owner)throw Error('账号或作品上下文已变化，请回原作品核实')}
  try{
   if(!identity.ownerId)throw Error('请先登录')
   runner=createGuidedGeneration({storage:localStorage,...identity,projectId,client:outputs,...adapter.capabilities({projectId}),onChange:value=>{if(ticket===epoch)row.value=value}})
   let query={...route.query}
   if(query.creationAttempt){const remote=await outputs.getAttempt(projectId,Number(query.creationAttempt));guard();const saved=runner.read(remote.operationId);if(!saved||saved.execution.tool!==tool)throw Error('缺少原工具执行检查点，请回原设备核实，不能重新处理');row.value=saved;query={...query,sourceOutput:saved.execution.sourceOutput,sourceIndex:saved.execution.sourceIndex}}
   const selected=await loadProcessingSource({query,outputs,kind});guard();source.value=selected
   if(!row.value)row.value=runner.list().filter(r=>r.execution.tool===tool&&r.execution.sourceOutput===selected.output.outputRevisionId&&r.execution.sourceIndex===selected.index).at(-1)||null
   await onSource(selected.file,selected,guard);guard()
  }catch(e){if(ticket===epoch){source.value=null;error.value=e.message}}finally{if(ticket===epoch)busy.value=false}
 }
 async function start(config,confirm,execute,assertMode=()=>{}) {
  if(!creationEnabled)return
  if(blocked.value)throw Error('请先核实原处理记录，或明确新建尝试')
  const ticket=epoch,owner=stamp(),original=source.value,engine=runner,options=JSON.parse(JSON.stringify(config));busy.value=true;error.value=''
  const guard=()=>{if(ticket!==epoch||stamp()!==owner)throw Error('账号或作品已变化，操作已停止');assertMode()}
  try{
   guard();const quote=await confirm(options);if(quote===false)return;guard()
   const fresh=await loadProcessingSource({query:{creationProject:original.projectId,sourceOutput:original.output.outputRevisionId,sourceIndex:original.index},outputs,kind});guard()
   const request=processingRequest({source:fresh,tool,...options,quote:quote?.amount??null})
   const prepared=await engine.prepare({...request,operationId:crypto.randomUUID(),...(retryOf?{retryOf,acknowledgeDuplicateRisk:true}:{})});guard()
   await replace({...route.query,creationAttempt:String(prepared.attempt.attemptId)});guard()
   await engine.run(prepared.operationId,(hooks,execution)=>execute({...hooks,assertExecution:()=>{hooks.assertExecution();guard()}},execution,fresh.file));guard()
   try{await engine.save(prepared.operationId);guard()}catch(e){guard();error.value='处理已完成，产物保存待继续：'+e.message}
  }catch(e){if(ticket===epoch)error.value=e.message;if(e!=='cancel'&&e!=='recharge')throw e}finally{if(ticket===epoch)busy.value=false}
 }
 async function action(name){if(!creationEnabled)return;const ticket=epoch,engine=runner,value=row.value;if(!engine||!value)return;busy.value=true;error.value='';try{await engine[name](value.operationId)}catch(e){if(ticket===epoch)error.value=e.message}finally{if(ticket===epoch)busy.value=false}}
 async function newAttempt(){if(!creationEnabled)return;const ticket=epoch;try{await ElMessageBox.confirm('原处理任务可能已经扣费。新尝试会重新确认费用；原记录仍保留。','新建处理尝试',{type:'warning',confirmButtonText:'确认准备新尝试',cancelButtonText:'取消'})}catch{return}if(ticket!==epoch)return;retryOf=row.value?.attempt?.attemptId||null;row.value=null;const query={...route.query};delete query.creationAttempt;await replace(query)}
 function back(){if(!creationEnabled)return;router.push({path:adapter.projectPath(Number(route.query.creationProject)),query:{creationTab:row.value?.mediaKind==='audio'?'outputs':'variants',...(route.query.creationVariant?{creationVariant:route.query.creationVariant}:{}),...(row.value?.output?{creationResult:String(row.value.output.outputRevisionId)}:{})}})}
 watch(()=>[route.query.creationProject,route.query.sourceOutput,route.query.sourceIndex,route.query.creationAttempt,stamp()],(value,previous)=>{if(changing&&previous&&[0,1,2,4].every(index=>value[index]===previous[index]))return;initialize()},{immediate:true})
 onBeforeUnmount(()=>{epoch++})
 return {active,source,row,busy,error,blocked,start,recover:()=>action('recover'),save:()=>action('save'),newAttempt,back}
}
