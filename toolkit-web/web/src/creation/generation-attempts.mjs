const REF_FIELDS=['namespace','id','version','storage_scope','device_ref','kind','status']
const PARAM_DEFAULTS={mode:'static',provider:'',model:'',width:null,height:null,duration:null,fps:null,aspectRatio:'',toolInputFingerprint:''}
const LOCAL=new Set(['local_media','local_generation','local_insight','local_output','local_receipt'])
const CLOUD=new Set(['gen_history','video_insight','edit_project','ad_project','media_asset','dh_asset','voice_profile','creation_asset','creation_template_asset'])
const clone=value=>JSON.parse(JSON.stringify(value))
function exact(value,keys){if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(k=>!keys.includes(k)))throw Error('包含不允许的字段，请勿保存密钥、路径或媒体')}
export function cleanOutputReference(value){
 exact(value,REF_FIELDS)
 const r={device_ref:'',kind:'',status:'',...value}
 if(!/^[A-Za-z0-9_-]{1,100}$/.test(r.id)||!/^[A-Za-z0-9_.:-]{1,100}$/.test(r.version)||!/^[A-Za-z0-9_-]{0,100}$/.test(r.device_ref))throw Error('引用标识无效')
 if(r.storage_scope==='local'){if(!LOCAL.has(r.namespace)||!r.device_ref)throw Error('本机来源需要原设备')}
 else if(r.storage_scope==='cloud'&&CLOUD.has(r.namespace)&&/^[0-9]+$/.test(r.id)&&BigInt(r.id)>0n&&!r.device_ref)r.id=BigInt(r.id).toString()
 else throw Error('来源范围无效')
 if(!/^[A-Za-z0-9_-]{0,40}$/.test(r.kind)||!/^[A-Za-z0-9_-]{0,40}$/.test(r.status))throw Error('来源描述无效')
 return r
}
export function normalizeGenerationInput(input){
 exact(input,['scriptVersion','assetRefs','parameters']);exact(input.parameters,Object.keys(PARAM_DEFAULTS))
 const parameters={...PARAM_DEFAULTS,...input.parameters}
 if(!['official','byok','local','static'].includes(parameters.mode)||!/^[A-Za-z0-9_-]{0,60}$/.test(parameters.provider)||!/^[A-Za-z0-9_.:-]{0,100}$/.test(parameters.model))throw Error('执行参数无效')
 for(const key of ['width','height','duration','fps'])if(parameters[key]!==null&&(!Number.isFinite(parameters[key])||parameters[key]<=0))throw Error('执行参数无效')
 if(!/^(|[0-9]{1,3}:[0-9]{1,3})$/.test(parameters.aspectRatio))throw Error('画幅无效')
 if(!/^(|[0-9a-f]{64})$/.test(parameters.toolInputFingerprint))throw Error('原工具输入指纹无效')
 let scriptVersion=input.scriptVersion??null
 if(scriptVersion){exact(scriptVersion,['docId','versionId']);if(!Number.isSafeInteger(scriptVersion.docId)||scriptVersion.docId<=0||!Number.isSafeInteger(scriptVersion.versionId)||scriptVersion.versionId<=0)throw Error('需要已保存的确切脚本版本')}
 return {scriptVersion,assetRefs:(input.assetRefs||[]).map(cleanOutputReference),parameters}
}
export function canonicalJson(value){if(Array.isArray(value))return '['+value.map(canonicalJson).join(',')+']';if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+canonicalJson(value[k])).join(',')+'}';return JSON.stringify(value)}
export async function hashBytes(bytes){return 'sha256:'+Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('')}
export async function fingerprintInput(input){return (await hashBytes(new TextEncoder().encode(canonicalJson(normalizeGenerationInput(input))))).slice(7)}
const runningLocks=new Map()
async function processLock(name,fn){const before=runningLocks.get(name)||Promise.resolve();let release;const next=new Promise(r=>release=r);runningLocks.set(name,next);await before;try{return await fn()}finally{release();if(runningLocks.get(name)===next)runningLocks.delete(name)}}
function safeQuote(value){
 exact(value,['inputFingerprint','mode','provider','currency','amount','feeStatus','quotedAt'])
 if(!/^[0-9a-f]{64}$/.test(value.inputFingerprint)||!['estimated','external_unknown','not_applicable'].includes(value.feeStatus)||!Number.isFinite(Date.parse(value.quotedAt)))throw Error('需要原工具的有效报价')
 if(value.amount!=null&&(!Number.isFinite(value.amount)||value.amount<0))throw Error('报价金额无效')
 if(value.feeStatus==='external_unknown'&&value.amount!=null)throw Error('未知外部费用不能写为零元')
 return {currency:null,amount:null,...value}
}

// Storage and lock are required capabilities at the old-tool boundary. Credentials
// stay in execute/query closures; this module only passes the frozen safe snapshot.
export function createGenerationRunner({storage,scope,ownerId,currentOwner=()=>ownerId,execute,query,preflight,reserve,withLock,now=()=>new Date().toISOString()}){
 if(!ownerId||!scope||!storage?.getItem||!storage?.setItem)throw Error('需要账号隔离的持久存储')
 const key=`xiats.generation.v1.${encodeURIComponent(scope)}.${encodeURIComponent(ownerId)}`
 const account=()=>{if(String(currentOwner())!==String(ownerId))throw Error('账号已切换，请返回原账号恢复')}
 const load=()=>{account();const rows=JSON.parse(storage.getItem(key)||'[]');if(!Array.isArray(rows))throw Error('执行记录损坏，请保留原存储并人工核实');return rows}
 const write=rows=>{account();storage.setItem(key,JSON.stringify(rows))}
 const lock=fn=>withLock?withLock(key,fn):globalThis.navigator?.locks?globalThis.navigator.locks.request(key,fn):typeof window==='undefined'?processLock(key,fn):Promise.reject(Error('缺少跨窗口执行锁，暂不能提交收费请求'))
 function observed(row,result){
  if(!result||!['running','unknown','succeeded','partial','failed'].includes(result.state))return {...row,state:'unknown',feeStatus:'pending',updatedAt:now()}
  const taskRef=result.taskRef?cleanOutputReference(result.taskRef):row.taskRef
  if(['running','succeeded','partial'].includes(result.state)&&!taskRef)throw Error('缺少原任务回执，必须保持待核实')
  if(taskRef&&!['local_generation','gen_history'].includes(taskRef.namespace))throw Error('无效任务引用')
  if(row.taskRef&&canonicalJson(taskRef)!==canonicalJson(row.taskRef))throw Error('不能替换原任务')
  return {...row,state:result.state,taskRef,outputRefs:(result.outputRefs||row.outputRefs||[]).map(cleanOutputReference),feeStatus:result.state==='unknown'?'pending':['settled','pending','external_unknown','not_applicable'].includes(result.feeStatus)?result.feeStatus:'pending',updatedAt:now()}
 }
 async function start(request){return lock(async()=>{
  account();if(!/^[A-Za-z0-9_-]{1,80}$/.test(request.operationId))throw Error('操作标识无效')
  const input=normalizeGenerationInput(request.input), quoteSnapshot=safeQuote(request.quoteSnapshot)
  const fingerprint=await fingerprintInput(input);account()
  const rows=load(),existing=rows.find(r=>r.operationId===request.operationId)
  if(existing){if(existing.inputFingerprint!==fingerprint||canonicalJson(existing.quoteSnapshot)!==canonicalJson(quoteSnapshot))throw Error('同一操作携带不同输入或报价');return clone(existing.state==='submitting'?{...existing,state:'unknown'}:existing)}
  if(fingerprint!==quoteSnapshot.inputFingerprint||input.parameters.mode!==quoteSnapshot.mode||input.parameters.provider!==quoteSnapshot.provider)throw Error('计价输入已变化，请重新报价确认')
  if(typeof preflight!=='function'||(await preflight(clone(input)))?.ok!==true)throw Error('原工具预检失败：请检查素材、格式和权限')
  account()
  const row={operationId:request.operationId,input,inputFingerprint:fingerprint,quoteSnapshot,state:'prepared',taskRef:null,outputRefs:[],feeStatus:'pending',retryOf:request.retryOf??null,createdAt:now(),updatedAt:now()}
  rows.push(row);write(rows)
  if(reserve){const registered=await reserve(clone(row));account();row.serverAttemptId=registered.attemptId;row.serverRev=registered.rev;write(rows)}
  row.state='submitting';row.updatedAt=now();write(rows)
  try{const response=await execute(clone(row));const next=observed(row,response);account();Object.assign(row,next);write(rows)}
  catch{row.state='unknown';row.feeStatus='pending';row.updatedAt=now();try{write(rows)}catch{} /* durable submitting already prevents resubmission */}
  account();return clone(row)
 })}
 async function recover(operationId){return lock(async()=>{
  const rows=load(),row=rows.find(r=>r.operationId===operationId);if(!row)throw Error('原执行记录不存在')
  if(['succeeded','partial','failed','cancelled'].includes(row.state))return clone(row)
  if(row.state==='submitting'){row.state='unknown';row.feeStatus='pending';write(rows)}
  if(typeof query!=='function')return clone(row)
  try{const response=await query(clone(row));account();if(response)Object.assign(row,observed(row,response));write(rows)}catch{account();if(row.state!=='prepared')row.state='unknown';row.feeStatus='pending';write(rows)}
  return clone(row)
 })}
 async function retry(operationId,request){const original=load().find(r=>r.operationId===operationId);if(!original)throw Error('原执行不存在');if(request.operationId===operationId)throw Error('新执行必须使用新操作标识');if(['submitting','running','unknown'].includes(original.state)&&request.acknowledgeDuplicateRisk!==true)throw Error('请明确确认可能重复收费风险');return start({...request,retryOf:operationId})}
 return {start,recover,retry,list:()=>load().map(r=>clone(r.state==='submitting'?{...r,state:'unknown'}:r))}
}
