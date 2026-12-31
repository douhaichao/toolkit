// Offline contract and schema tests. No server, browser or provider process is started.
import { readFileSync, existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { DatabaseSync } from 'node:sqlite'
import { randomBytes } from 'node:crypto'
import { parseEnv } from 'node:util'
import { createServer, request } from 'node:http'
const root = new URL('../../', import.meta.url)
const get = name => readFileSync(new URL(name,root),'utf8').replaceAll('\r\n','\n')
const app = name => get('toolkit-web/app/'+name)
let checks = 0
function check(condition, category) {
  ++checks
  if (!condition) throw Error('Failed check '+checks+' ('+category+')')
}
const policy = JSON.parse(app('core/secret_policy.json'))
const config = app('core/config.py')
const main = app('api/main.py')
const guard = app('core/secret_guard.py')
const store = app('core/settings_store.py')
const db = app('core/db.py')
const gateway = app('tools/llm_gateway/api.py')
const service = app('tools/llm_gateway/service.py')
const old = main.split('def client_keys(')[1]?.split('\n\n')[0] || ''
check(old.includes('HTTPException(410') && !/store\.|return |secret|builtin_/.test(old),'retired endpoint')
check(main.includes('CredentialBoundary') && main.includes('RequestValidationError'),'response guard')
check(['base64.b64encode','quote_plus','record.exc_info','unsafe(normalized)','_markers'].every(x=>guard.includes(x)),'encoding and log guards')
check(gateway.includes('user_level(session, user)') && gateway.includes('extra="forbid"') && policy.tasks.every(x=>gateway.includes('body.task == "'+x+'"')),'member and task gates')
check(main.includes('max_bytes = 32768') && service.includes('BoundedSemaphore(8)') && !/wallet\./.test(gateway+service),'limits')
check(guard.includes('parts.netloc not in POLICY') && guard.includes('parts.scheme != "https"') && policy.model_hosts.length===2,'hosts')
for (const mod of ['llm_gateway/service','ai_proxy/api','ai_proxy/provider_service','ai_proxy/chat_service','ad_studio/services/ai_client','digital_human/api','editor/one_tap']) {
  const code = app('tools/'+mod+'.py')
  check(code.includes('model_url(') && code.includes('safe_json(') && !/httpx\.post\((?!model_url\()/.test(code),'model transport')
}
check(app('payment/hupijiao.py').includes('if not secret.strip()') && app('payment/hupijiao.py').includes('hmac.compare_digest'),'callback guard')
check(config.includes('parents[2] / ".private"') && config.includes('env_file=(_PRIVATE / ".env", _PRIVATE / f".env.{_APP_ENV}")') && config.includes('hide_input_in_errors=True'),'private environment')
check(db.includes('len(settings.secret_key.strip()) < 32') && db.includes('len(settings.admin_password.strip()) < 8') && db.includes('hide_parameters=True'),'required configuration')
check(store.indexOf('if is_env_pinned(key)') < store.indexOf('row = s.exec') && store.includes('return "", False') && store.includes('crypto.is_encrypted(raw)'),'read order')
const sample = parseEnv(get('toolkit-web/.env.example'))
for(const field of policy.sensitive) check(!sample['WXV_'+field.toUpperCase()],'empty credential example')
for(const name of ['README.md','LICENSE','docs/CONFIGURATION.md','docs/scripts/README.md','docs/NOTICES.md','toolkit-web/requirements.txt','toolkit-web/web/package.json','toolkit-desktop/src/builtinKeys.js','docs/scripts/01-mysql.sql','docs/scripts/01b-public.sql','docs/scripts/02-engagement.sql']) check(existsSync(fileURLToPath(new URL(name,root))),'document paths')
check(get('LICENSE').includes('Permission is hereby granted') && get('LICENSE').includes('THE SOFTWARE IS PROVIDED "AS IS"'),'MIT')
const fields = [...config.matchAll(/^    (\w+):\s*(?:str|bool|int|float|Path)\s*=/gm)].map(m=>'WXV_'+m[1].toUpperCase())
const catalog=get('docs/CONFIGURATION.md')
for(const f of fields) check(catalog.includes(f),'configuration index')
const sql = get('docs/scripts/01-mysql.sql')
check((sql.match(/^CREATE TABLE /gm)||[]).length===116 && (sql.match(/AUTO_INCREMENT/g)||[]).length===110 && (sql.match(/FOREIGN KEY/g)||[]).length===10,'MySQL structural preflight')
check(!/AUTO_INCREMENT\s*=|CREATE DATABASE|^USE |DEFINER|INSERT INTO|--|\/\*|COMMENT /im.test(sql),'MySQL scrub')
check(/^INSERT INTO setting .*'wb_default_chat_model'.*,0\);\s*$/.test(get('docs/scripts/01b-public.sql')),'seed allowlist')
const local = new DatabaseSync(':memory:')
check(local.prepare('PRAGMA database_list').get().file==='','isolated SQLite')
local.exec(get('docs/scripts/02-engagement.sql'))
const objects=local.prepare("SELECT type,name,sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'").all()
const count=t=>objects.filter(o=>o.type===t).length
check(count('table')===15 && count('index')===16 && count('trigger')===6,'SQLite schema')
for (const t of objects.filter(o=>o.type==='table')) {
  check(/^[a-z_]+$/.test(t.name),'local identifier')
  check(local.prepare('SELECT count(*) n FROM '+t.name).get().n===(t.name==='schema_migrations'?10:0),'SQLite rows')
}
check(local.prepare('PRAGMA foreign_key_check').all().length===0 && local.prepare('PRAGMA integrity_check').get().integrity_check==='ok','SQLite integrity')
check(local.prepare('SELECT MAX(version) v FROM schema_migrations').get().v===10,'SQLite version')
local.close()
const hook=await import(new URL('toolkit-desktop/src/builtinKeys.js',root))
check(Object.keys(hook).join()==='clearBuiltinKeys' && hook.clearBuiltinKeys()===undefined,'removed key cache')
const ui=get('toolkit-desktop/src/views/VideoRewrite.vue')
check(!/getBuiltinDashscopeKey|\/api\/client-keys/.test(ui) && ui.includes('proxyChat(') && ui.includes('proxyAsr(') && ui.includes('getSecret('),'separate provider branches')

// A Node simulation of the service contract, independent of Python execution.
const fake=()=>randomBytes(20).toString('base64url')+'+/='
const secret=fake(), pay=fake()
const variants=x=>[x,encodeURIComponent(x),Buffer.from(x).toString('base64'),Buffer.from(x).toString('base64url'),Buffer.from(x).toString('hex')]
const markers=[...variants(secret),...variants(pay)]
function load(profile,common,selected,processValues) {
  if(!policy.profiles.includes(profile)) return null
  return {...parseEnv(common),...parseEnv(selected),...processValues}
}
const env=load('dev','A=one\nB=one\nC=one','B=two\nC=two',{C:'three'})
check(env.A==='one'&&env.B==='two'&&env.C==='three' && !load('../other','','',{}),'mock environment order')
const pick=(environment,row,pinned=false,valid=true)=>pinned&&environment?environment:row?valid?row:'':environment||''
check(pick(secret,pay)===pay && pick(secret,pay,true)===secret && pick(secret,pay,false,false)==='' && !pick('',''),'mock pinned and invalid settings')
const canPay=(id,key)=>Boolean(id?.trim()&&key?.trim())
check(canPay('demo',pay)&&!canPay('','')&&!canPay('demo','  ')&&!canPay('',pay),'mock payment configuration')
function allowed(value) {
  try { const u=new URL(value); return u.protocol==='https:' && !u.username && !u.password && policy.model_hosts.includes(u.host) } catch {return false}
}
check(allowed('https://api.deepseek.com/')&&!allowed('https://api.deepseek.com.invalid/')&&!allowed('http://api.deepseek.com/')&&!allowed('https://api.deepseek.com@invalid.invalid/'),'mock target restriction')
let calls=0
const server=createServer((req,res)=>{
  const path=new URL(req.url,'http://localhost')
  const send=(status,payload)=>{
    const text=JSON.stringify(payload)
    if(markers.some(m=>text.includes(m))) {res.writeHead(502);return res.end('{"detail":"blocked"}')}
    res.writeHead(status,{'content-type':'application/json'});res.end(text)
  }
  const level=req.headers['x-mock-level']
  if(!level)return send(401,{})
  if(path.pathname==='/api/client-keys')return send(410,{})
  if(path.pathname==='/api/config')return send(200,{configured:canPay('demo',pay)})
  if(path.pathname!=='/api/llm/analyze')return send(404,{})
  if(!['vip','svip','admin'].includes(level))return send(403,{})
  if(!policy.tasks.includes(path.searchParams.get('task')) || path.searchParams.has('url'))return send(400,{})
  if(path.searchParams.has('missing'))return send(503,{})
  calls++
  if(path.searchParams.has('echo'))return send(200,{nested:[{value:markers[Number(path.searchParams.get('echo'))]}]})
  if(path.searchParams.has('error'))return send(502,{detail:'Service unavailable'})
  return send(200,{script:'demo'})
})
await new Promise((ok,fail)=>server.once('error',fail).listen(0,'127.0.0.1',ok))
async function probe(path,level,status) {
  const result=await new Promise((ok,fail)=>{
    const req=request({method:path.includes('analyze')?'POST':'GET',host:'127.0.0.1',port:server.address().port,path,agent:false,headers:level?{'x-mock-level':level}:{}},r=>{
      let body='';r.setEncoding('utf8');r.on('data',s=>body+=s);r.on('end',()=>ok([r.statusCode,body,r.headers]))
    })
    req.on('error',fail);req.end()
  })
  check(result[0]===status && !markers.some(m=>JSON.stringify(result).includes(m)),'loopback mock response')
}
try {
  const path='/api/llm/analyze?task='+policy.tasks[0]
  for(const level of ['','normal','expired','revoked','vip','svip','admin']){
    await probe('/api/client-keys',level,level?410:401)
    await probe(path,level,!level?401:['vip','svip','admin'].includes(level)?200:403)
  }
  check(calls===3,'mock denied calls')
  await probe('/api/config','vip',200)
  await probe(path+'&url=invalid','vip',400)
  await probe(path+'&missing','vip',503)
  await probe('/api/llm/analyze?task=freeform','vip',400)
  await probe(path+'&error','vip',502)
  await probe('/api/llm/analyze?task='+policy.tasks[1],'svip',200)
  for(let i=0;i<markers.length;i++) await probe(path+'&echo='+i,'vip',502)
} finally {server.close()}

// Contract checks read the actual defaults and consumer guards. Runtime
// precedence uses a Node model with simulated processes, files and DB failures.
const switches = ['allow_register','asr_enabled','bailian_video_enabled','primary_instance','proxy_enabled','synth_enabled','video_upscale_enabled']
const gated = new Set(['allow_register','proxy_enabled','video_upscale_enabled'])
const defaults = parseEnv(get('toolkit-web/.env.example'))
const selectSwitch = (field, {shared, selected, env, row, pinned=false, error=false}={}) => {
  const fallback = config.match(new RegExp('^    '+field+': bool = (True|False)','m'))[1] === 'True'
  const value = env ?? selected ?? shared ?? fallback
  if (!gated.has(field) || !value || pinned) return value
  return !error && (row ?? true) === true
}
for (const field of switches) {
  check(defaults['WXV_'+field.toUpperCase()] === 'false' && !selectSwitch(field), 'closed startup')
  check(!selectSwitch(field,{row:true}) && !selectSwitch(field,{env:false,shared:true,selected:true,row:true}), 'no implicit activation')
  check(selectSwitch(field,{env:true,selected:false}) && !selectSwitch(field,{shared:true,selected:false}), 'file selection and opt in')
  if (gated.has(field)) {
    check(!selectSwitch(field,{env:true,row:false}) && !selectSwitch(field,{env:true,error:true}), 'DB veto or failure')
    check(selectSwitch(field,{env:true,row:false,pinned:true}) && !selectSwitch(field,{env:false,row:true,pinned:true}), 'pin')
  }
}
check(store.includes('if getattr(settings, key, False) is not True:') &&
      store.includes('value, readable = _load(key, False)') &&
      store.includes('return readable and value is True') &&
      store.includes('value is not None and str(value).strip() != ""'), 'startup opt in and pin')
const mini=app('api/wx_miniapp.py')
check(main.includes('if not store.feature_enabled("allow_register"):') &&
      mini.includes('if not user:\n                if not store.feature_enabled("allow_register"):') &&
      !mini.includes('_default_password(') && mini.includes('ph, pwd_salt = "", ""'), 'new accounts')
check(main.includes('getattr(settings, "primary_instance", False)') && main.includes('if is_primary:\n        scheduler.start()'), 'primary instance')
for(const mod of ['ai_proxy/api','ai_proxy/chat_service','ai_proxy/provider_service','video_upscale/api','video_insight/config','llm_gateway/service'])
  check(app('tools/'+mod+'.py').includes('store.feature_enabled("proxy_enabled")'), 'platform switch')
const upscale=app('tools/video_upscale/api.py').split('def start_job(')[1]
const bailian=app('tools/video_rewrite/bailian_video.py')
check(upscale.includes('viapi.available()') && upscale.indexOf('viapi.available()') < upscale.indexOf('charge_attachment(') &&
      app('tools/video_upscale/viapi.py').includes('store.feature_enabled("video_upscale_enabled")'), 'video dependency preflight')
check(bailian.includes('if not settings.bailian_video_enabled:') && !bailian.includes('settings.oss_access_key_') &&
      app('tools/video_rewrite/asr.py').includes('if not settings.asr_enabled:'), 'no cross-provider fallback')
for (const [mod,name] of [['ai_proxy/api','proxy_tts'],['ai_proxy/api','proxy_voice_enroll'],['editor/one_tap','_tts_once']]) {
  const body=app('tools/'+mod+'.py').split('def '+name+'(')[1].split('\ndef ')[0]
  check(body.includes('not settings.synth_enabled:') && body.indexOf('not settings.synth_enabled:') < body.indexOf('wallet.pre_consume('),'speech gate before wallet')
}
const desktop=JSON.parse(get('toolkit-desktop/package.json'))
const locked=JSON.parse(get('toolkit-desktop/package-lock.json'))
check(locked.version===desktop.version && locked.packages[''].version===desktop.version &&
      locked.packages[''].engines.node===desktop.engines.node,'desktop metadata')
for(const name of ['nopt','abbrev']) check(locked.packages['node_modules/'+name].engines.node===desktop.engines.node,'tool engines')
for (const dir of ['toolkit-desktop','toolkit-web/web']) {
  check(!/<link[^>]*rel=["'][^"']*icon/i.test(get(dir+'/index.html')), 'no broken favicon')
  check(get(dir+'/public/licenses/phosphor.txt')===get('shared/ui/LICENSE.phosphor'),'icon notices')
}
for (const view of ['Terms','Privacy']) check(get('toolkit-web/web/src/views/'+view+'.vue').includes('模板'), 'draft legal page')
for (const translation of ['toolkit-web/web/src/i18n/site.en.json','toolkit-desktop/src/i18n/base-web-site.en.json'])
  check(JSON.parse(get(translation))['待填写，尚未生效']?.includes('Not in effect'),'draft translation')
const copyright='Copyright (c) 2026 douhaichao'
for(const doc of ['LICENSE','README.md','docs/NOTICES.md',...['','en/'].flatMap(lang=>['index','desktop'].map(page=>'toolkit-web/web/public/'+lang+'help/'+page+'.html'))]){
 const text=get(doc)
 check(text.includes(copyright)&&text.includes('MIT')&&!/\[year\]|\[copyright holders\]/.test(text),'MIT scope')
}
const legal=get('toolkit-web/web/src/components/LegalPage.vue')
check(legal.includes('尚未生效')&&legal.includes('部署')&&legal.includes('<slot'),'non-effective template')
for(const view of ['Terms','Privacy']){
 const s=get('toolkit-web/web/src/views/'+view+'.vue')
 check(/import LegalPage from .*components\/LegalPage.vue/.test(s)&&s.includes('<LegalPage ')&&s.includes('模板')&&s.includes('请补充生效日期'),'shared terms')
}
const exporter=app('pipeline/exporter.py')
const packaging=app('openapi_skill/__init__.py')
check(exporter.includes('def looks_like_mp4(raw: bytes) -> bool:')&&exporter.includes('raw[4:8] != b"ftyp"')&&exporter.includes('size > min(len(raw), 4096)')&&exporter.includes('if looks_like_mp4(raw):'),'mp4 header contract')
check(!exporter.includes('decrypt_bytes')&&exporter.indexOf('if video.decode_key is not None:')>0&&exporter.indexOf('if video.decode_key is not None:')<exporter.indexOf('if out.exists()'),'restricted disabled')
check(!packaging.includes('read_bytes(')&&!packaging.includes('if include_restricted:')&&packaging.includes('files["SKILL.md"] = _strip_restricted')&&packaging.includes('SkillTemplateMissing')&&packaging.includes('posixpath.basename(rel).casefold()'),'general Skill only')
for(const code of [app('core/public_store.py'),get('toolkit-desktop/src/curatedPresetCache.js')])check(/site\.example\.invalid\/[a-z]+\/(?:latest|presets)\//.test(code),'public path')
// Node equivalent of the Python header contract. This does not run Python or decode video.
const formats=Array.from(exporter.match(/^    brands = (.+)$/m)[1].matchAll(/b"(.{4})"/g),m=>m[1])
function plainHeader(b,restricted=false){
 if(restricted||b.length<16||b.toString('latin1',4,8)!=='ftyp')return false
 const end=b.readUInt32BE(0)
 if(end<16||end>Math.min(4096,b.length)||end%4)return false
 for(let i=8;i<end;i+=4)if(i!==12&&formats.includes(b.toString('latin1',i,i+4)))return true
 return false
}
const box=(size,type,major,more='')=>Buffer.concat([Buffer.from([0,0,0,size]),Buffer.from(type+major),Buffer.alloc(4),Buffer.from(more)])
for(const [input,expected]of [[box(16,'ftyp','mp42'),true],[box(20,'ftyp','test','isom'),true],[box(16,'ftyp','jpeg'),false],[box(16,'free','mp42'),false],[box(24,'ftyp','mp42'),false],[box(17,'ftyp','mp42','x'),false],[Buffer.alloc(0),false]]){
 check(plainHeader(input)===expected&&!plainHeader(input,true),'header cases')
}
for(const detail of [true,false]){
 const allowed=['SKILL.md','guides/help.md','restricted-tools.md','sub/SVIP-section.md','credentials.env'].filter(x=>!['restricted-tools.md','svip-section.md','credentials.env'].includes(x.split('/').at(-1).toLowerCase()))
 check(allowed.length===2&&allowed.includes('SKILL.md')&&!allowed.some(x=>/restricted|svip/i.test(x)),'optional docs omitted')
}
check(db.includes('len(settings.secret_key.strip()) < 32')&&db.includes('len(settings.admin_password.strip()) < 8')&&db.includes('_DB_URL.startswith'),'fresh settings')
for(const name of ['WXV_DATABASE_URL','WXV_SECRET_KEY','WXV_ADMIN_PASSWORD'])check(!sample[name]&&get('README.md').includes(name),'required server settings')

const keysPanel=get("toolkit-desktop/src/components/ModelKeysPanel.vue")
check(keysPanel.includes("proxyAvailable = ref(false)") && keysPanel.includes("s.enabled === true && s.key_configured === true") && keysPanel.includes("if (mode.value !== 'cyok')"), "client closed by default")
console.log(JSON.stringify({checks,fields:fields.length,sqlite:{tables:count('table'),indexes:count('index'),triggers:count('trigger')},mockProviderCalls:calls,pythonExecuted:false}))
