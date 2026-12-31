const BASE='/api/v1/creation/projects'
const id=v=>{if(!Number.isSafeInteger(Number(v))||Number(v)<1)throw Error('需要已保存的作品或变体');return Number(v)}
export function createVariantClient(request,{outputClient,scopeKey,publishCapabilities}={}){
 const path=p=>`${BASE}/${id(p)}/variants`
 async function call(method,url,body,query){const value=await request(method,url,body,query);if(value?.code!==0)throw Error(value?.message||'平台草稿服务暂不可用');return value.data}
 return {outputs:outputClient,scopeKey,publishCapabilities,
  list:(p,query)=>call('GET',path(p),undefined,query),get:(p,v)=>call('GET',`${path(p)}/${id(v)}`),
  create:(p,body)=>call('POST',path(p),body),save:(p,v,body)=>call('PATCH',`${path(p)}/${id(v)}`,body),
  syncPreview:(p,v,body)=>call('POST',`${path(p)}/${id(v)}/sync-preview`,body),sync:(p,v,body)=>call('POST',`${path(p)}/${id(v)}/sync`,body),
  validate:(p,v,body)=>call('POST',`${path(p)}/${id(v)}/validate`,body),delivery:(p,v,body)=>call('POST',`${path(p)}/${id(v)}/delivery`,body),archive:(p,v,body)=>call('POST',`${path(p)}/${id(v)}/archive`,body),
  listScripts:p=>call('GET','/api/v1/script/docs',undefined,{projectId:id(p)}),
  listScriptVersions:doc=>call('GET',`/api/v1/script/docs/${id(doc)}/versions`),
 }
}
