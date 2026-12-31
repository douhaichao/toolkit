import { canonicalJson, hashBytes } from './generation-attempts.mjs'
const BASE='/api/v1/creation'
const id=value=>{if(!Number.isSafeInteger(Number(value))||Number(value)<1)throw Error('需要已保存的规范项目或版本');return Number(value)}

export function createOutputClient(request,{fileCapabilities,previewAsset,scopeKey}={}){
 async function call(method,path,body,query){const value=await request(method,path,body,query);if(value?.code!==0)throw Error(value?.message||'无法读取产物服务结果');return value.data}
 const project=value=>`${BASE}/projects/${id(value)}`
 return {
  scopeKey,verifyOutputAsset:(p,reference)=>call('POST',`${project(p)}/output-assets/verify`,{reference}),
  listOutputs:p=>call('GET',`${project(p)}/outputs`),getOutput:(p,o)=>call('GET',`${project(p)}/outputs/${id(o)}`),registerOutput:(p,b)=>call('POST',`${project(p)}/outputs`,b),
  getRules:platform=>call('GET',`${BASE}/platform-rules/${encodeURIComponent(platform)}`),
  createDeliveryPackage:(p,b)=>call('POST',`${project(p)}/delivery-packages`,b),listDeliveryPackages:(p,o)=>call('GET',`${project(p)}/delivery-packages`,undefined,{outputRevisionId:o}),
  getDeliveryPackage:(p,d)=>call('GET',`${project(p)}/delivery-packages/${id(d)}`),recheckDeliveryPackage:(p,d)=>call('POST',`${project(p)}/delivery-packages/${id(d)}/recheck`),getExportManifest:(p,d)=>call('GET',`${project(p)}/delivery-packages/${id(d)}/manifest`),
  createAttempt:(p,b)=>call('POST',`${project(p)}/generation-attempts`,b),listAttempts:p=>call('GET',`${project(p)}/generation-attempts`),getAttempt:(p,a)=>call('GET',`${project(p)}/generation-attempts/${id(a)}`),updateAttempt:(p,a,b)=>call('PATCH',`${project(p)}/generation-attempts/${id(a)}`,b),
  canExportFiles:Boolean(fileCapabilities),previewAsset,
  async exportFiles(p,d){if(!fileCapabilities)throw Error('请在具备原工具文件导出能力的设备继续');const bundle=await call('GET',`${project(p)}/delivery-packages/${id(d)}`);await call('GET',`${project(p)}/delivery-packages/${id(d)}/manifest`);return exportDeliveryFiles(bundle,fileCapabilities)},
 }
}

// Resolve/download and authorization stay in real source-tool capabilities. All
// required bytes are checked before the first write; no URLs/credentials in output.
export async function exportDeliveryFiles(bundle,capabilities){
 const {deliveryPackage:pkg,outputRevision:output,assets,currentRuleVersion}=bundle
 if(currentRuleVersion&&currentRuleVersion!==pkg.ruleVersion)throw Error('规则已变化，请重新复核交付版本')
 if(!capabilities?.authorize||!capabilities?.resolve||!capabilities?.write)throw Error('缺少原工具导出权限或文件能力')
 if(!output?.outputAssetRefs?.length||assets.length!==output.outputAssetRefs.length)throw Error('缺少必需产物')
 let coverAsset=bundle.coverAsset
 if(pkg.coverRef){
  coverAsset=coverAsset||assets.find(asset=>canonicalJson(asset.reference)===canonicalJson(pkg.coverRef))
  if(!coverAsset||coverAsset.mediaKind!=='image'||canonicalJson(coverAsset.reference)!==canonicalJson(pkg.coverRef))throw Error('缺少对应版本的必需封面')
 }else if(coverAsset)throw Error('封面证据与交付包不一致')
 const required=[...assets,...(coverAsset?[coverAsset]:[])]
 const resolved=[]
 for(let index=0;index<required.length;index++){
  const asset=required[index]
  if(index<assets.length&&canonicalJson(asset.reference)!==canonicalJson(output.outputAssetRefs[index]))throw Error('产物顺序或版本不一致')
  if(await capabilities.authorize(asset,bundle)!==true)throw Error('原工具下载权益或文件权限不足')
  let file
  try{file=await capabilities.resolve(asset,bundle)}catch{file=await capabilities.resolveLocal?.(asset,bundle)}
  if(!file?.bytes||file.mediaKind!==asset.mediaKind)throw Error('缺少必需文件或媒体类型不一致')
  const verifiedBytes=new Uint8Array(file.bytes instanceof ArrayBuffer?file.bytes.slice(0):file.bytes)
  if(!verifiedBytes.byteLength)throw Error('缺少必需文件内容')
  if(await hashBytes(verifiedBytes)!==asset.fingerprint)throw Error('文件指纹不一致，请重新定位原版本')
  const extension={image:'bin',video:'bin',audio:'bin'}[asset.mediaKind]
  if(!extension)throw Error('不支持的真实产物类型')
  resolved.push({name:`${index<assets.length?'output-'+(index+1):'cover'}.${file.extension&&/^(png|jpg|jpeg|webp|mp4|mov|webm|mp3|wav|m4a)$/.test(file.extension)?file.extension:extension}`,bytes:verifiedBytes})
 }
 const subtitle=bundle.subtitleFile
 if(Boolean(subtitle)!==Boolean(pkg.subtitleFile)||subtitle&&canonicalJson(subtitle)!==canonicalJson(pkg.subtitleFile))throw Error('字幕证据与交付包不一致')
 if(subtitle){
  if(!['srt','vtt'].includes(subtitle.format)||typeof subtitle.content!=='string'||subtitle.outputRevisionId!==output.outputRevisionId)throw Error('字幕不属于此输出版本')
  const bytes=new TextEncoder().encode(subtitle.content)
  if(!bytes.byteLength||bytes.byteLength>256*1024||await hashBytes(bytes)!==subtitle.fingerprint)throw Error('字幕文件指纹不一致')
  if(await capabilities.authorize({role:'subtitles',...subtitle},bundle)!==true)throw Error('字幕导出权限不足')
  resolved.push({name:`subtitles.${subtitle.format}`,bytes})
 }
 const manifest={deliveryPackage:pkg,outputRevisionId:output.outputRevisionId,assets,...(coverAsset?{coverAsset}:{}),...(subtitle?{subtitleFile:{...subtitle,content:undefined}}:{}),optionalMissing:subtitle?[]:['subtitles'],filesExported:false}
 const text=new TextEncoder().encode([pkg.title,pkg.body,(pkg.tags||[]).join(' ')].join('\n\n'))
 const files=[...resolved,{name:'content.txt',bytes:text},{name:'manifest.json',bytes:new TextEncoder().encode(JSON.stringify(manifest,null,2))}]
 let count=0
 for(const file of files){const receipt=await capabilities.write(file.name,file.bytes);if(receipt?.written!==true)throw Error(`文件导出未确认，已写入 ${count} 项，请检查目标位置`);count++}
 return {filesExported:true,fileCount:count,packageRevisionId:pkg.packageRevisionId,ruleStatus:bundle.ruleCheck?.status||'unknown'}
}
export function isDefinitiveOutputRejection(error){
 const status=error?.status??error?.response?.status
 const detail=error?.detail??error?.response?.data?.detail
 return status===422||(status===409&&['stale_rules','incomplete_output','missing_output','platform_hard_limit'].includes(detail?.code))
}
