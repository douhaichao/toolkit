const BASE='/api/v1/creation-templates'
export function createTemplatesClient(request){
  async function call(method,path,body,query){const r=await request(method,BASE+path,body,query);if(r?.code!==0)throw new Error(r?.message||'模板服务返回异常，请保留草稿。');return r.data}
  return {
    async getProject(id){const r=await request('GET',`/api/v1/creation/projects/${id}`);if(r.code!==0)throw new Error('无法读取作品版本');return r.data},
    catalog:()=>call('GET','/catalog'),sample:(recipe,page=1)=>call('GET',`/samples/${encodeURIComponent(recipe)}/${page}`),
    listAssets:query=>call('GET','/assets',undefined,query),getAsset:id=>call('GET',`/assets/${id}`),uploadAsset:body=>call('POST','/assets',body),assetPreview:id=>call('GET',`/assets/${id}/preview`),
    listTemplates:()=>call('GET','/templates'),saveTemplate:(body,id)=>call(id?'PATCH':'POST',id?`/templates/${id}`:'/templates',body),templateHistory:id=>call('GET',`/templates/${id}/revisions`),
    listBrands:()=>call('GET','/brands'),saveBrand:(body,id)=>call(id?'PATCH':'POST',id?`/brands/${id}`:'/brands',body),brandHistory:id=>call('GET',`/brands/${id}/revisions`),
    listLayouts:id=>call('GET',`/projects/${id}/layouts`),createLayout:(id,body)=>call('POST',`/projects/${id}/layouts`,body),layoutHistory:id=>call('GET',`/layouts/${id}/revisions`),getLayout:id=>call('GET',`/layouts/${id}`),saveLayout:(id,body)=>call('PATCH',`/layouts/${id}`,body),
    previewLayout:(id,body)=>call('POST',`/layouts/${id}/preview`,body),exportLayout:(id,body)=>call('POST',`/layouts/${id}/export`,body),previewTemplate:(id,body)=>call('POST',`/layouts/${id}/template-preview`,body),previewBrand:(id,body)=>call('POST',`/layouts/${id}/brand-preview`,body),
    applyScriptFragment:(id,body)=>call('POST',`/layouts/${id}/script-fragment`,body),operation:id=>call('GET',`/operations/${encodeURIComponent(id)}`),
    async listVoices(){const r=await request('GET','/api/dh/sources');return r.voices||[]},
    async listScripts(projectId){const r=await request('GET','/api/v1/script/docs',undefined,{projectId,limit:100});if(r.code!==0)throw new Error('无法读取脚本');return r.data.rows||[]},
    async scriptVersions(id){const r=await request('GET',`/api/v1/script/docs/${id}/versions`,undefined,{limit:100});if(r.code!==0)throw new Error('无法读取脚本版本');return r.data.rows||[]},
  }
}
export function templateError(error){const detail=error?.response?.data?.detail??error?.detail;if(detail?.problems)return detail.problems.map(p=>`${p.pageId} / ${p.elementId}：${p.message}`).join('；');if(typeof detail==='string')return detail;if(detail?.message)return detail.message;if(Array.isArray(detail))return detail.map(p=>`${(p.loc||[]).slice(1).join('.')}：${p.msg}`).join('；');return error?.message||'操作未完成，请保留当前草稿后重试。'}
