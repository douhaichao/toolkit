import {reportSchema,visualSchema} from './schemas.mjs'
export const PROMPT_VERSION='video-detail-v2.4'
const fail=code=>{throw new Error(code)}
function schemaCheck(value,schema,root) {
  if(schema.$ref) return schemaCheck(value,root.$defs[schema.$ref.split('/').pop()],root)
  if(schema.anyOf) {
    for(const option of schema.anyOf) {try{schemaCheck(value,option,root);return}catch{}}
    fail('invalid_type')
  }
  if('const' in schema && value!==schema.const) fail('invalid_constant')
  if(schema.enum && !schema.enum.includes(value)) fail('invalid_enum')
  if(schema.type==='null' && value!==null) fail('invalid_null')
  if(schema.type==='string'){
    if(typeof value!=='string') fail('invalid_string')
    const n=Array.from(value.trim()).length
    if(n<(schema.minLength??0)||Array.from(value).length>(schema.maxLength??Infinity)) fail('invalid_length')
    if(schema.pattern&&!new RegExp(schema.pattern).test(value)) fail('invalid_pattern')
  }
  if(schema.type==='integer'){
    if(!Number.isSafeInteger(value)||value<(schema.minimum??-Infinity)||value>(schema.maximum??Infinity)||value<=(schema.exclusiveMinimum??-Infinity)) fail('invalid_integer')
  }
  if(schema.type==='array'){
    if(!Array.isArray(value)||value.length<(schema.minItems??0)||value.length>(schema.maxItems??Infinity)) fail('invalid_array')
    value.forEach(item=>schemaCheck(item,schema.items,root))
  }
  if(schema.type==='object'){
    if(!value||typeof value!=='object'||Array.isArray(value)) fail('invalid_object')
    for(const name of schema.required||[]) if(!(name in value)) fail('missing_'+name)
    for(const [name,item] of Object.entries(value)){
      if(!(name in schema.properties)){if(schema.additionalProperties===false)fail('unknown_'+name)}
      else schemaCheck(item,schema.properties[name],root)
    }
  }
}
function unique(rows,key){
  const ids=rows.map(r=>r[key])
  if(new Set(ids).size!==ids.length) fail('duplicate_'+key)
  return new Set(ids)
}
function validate(payload,schema,durationMs){
  if(!Number.isSafeInteger(durationMs)||durationMs<=0)fail('invalid_duration')
  schemaCheck(payload,schema,schema)
  unique(payload.evidence,'evidence_id')
  const evidence=Object.fromEntries(payload.evidence.map(e=>[e.evidence_id,e]))
  function walk(node){
    if(Array.isArray(node)){node.forEach(walk);return}
    if(!node||typeof node!=='object')return
    if('start_ms' in node&&(node.start_ms>durationMs+500||('end_ms' in node&&!(node.end_ms>node.start_ms&&node.end_ms<=durationMs+500))))fail('invalid_time_range')
    for(const id of node.evidence_ids||[]) if(!evidence[id])fail('unknown_evidence')
    for(const id of node.dialogue_segment_ids||[]) if(evidence[id]?.source!=='asr')fail('unknown_dialogue')
    Object.values(node).forEach(walk)
  }
  walk(payload)
  return structuredClone(payload)
}
function shotsCheck(shots){
  unique(shots,'shot_id')
  for(let i=1;i<shots.length;i++)if(shots[i].start_ms<shots[i-1].end_ms)fail('overlapping_shots')
}
export function validateReport(payload,{durationMs}){
  const data=validate(payload,reportSchema,durationMs)
  shotsCheck(data.prompt_bundle.shots)
  return data
}
export function validateVisual(payload,{durationMs}){
  const data=validate(payload,visualSchema,durationMs)
  shotsCheck(data.shots)
  const characters=unique(data.characters,'character_id')
  const times=data.coverage.sampled_timestamps_ms
  if(data.coverage.mode==='sampled_frames'){
    if(!times.length||!data.coverage.limitations.length||data.shots.some(s=>s.boundary_precision==='exact')||data.evidence.some(e=>e.precision==='exact'))fail('invalid_sparse_claim')
    for(const shot of data.shots)for(const subject of shot.subjects)if(subject.actions.some(a=>a.sequence.length))fail('invalid_sparse_sequence')
  }
  if(times.some((t,i)=>!Number.isSafeInteger(t)||t<0||t>durationMs||(i>0&&t<=times[i-1])))fail('invalid_sample_times')
  for(const shot of data.shots)for(const subject of shot.subjects){
    if(!characters.has(subject.character_id))fail('unknown_character')
    for(const key of ['expressions','actions','interactions'])for(const event of subject[key]||[]){
      if(event.start_ms<shot.start_ms||event.end_ms>shot.end_ms)fail('event_outside_shot')
    }
  }
  return data
}
