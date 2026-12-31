const ownText=(value,max)=>typeof value==='string'?value.trim().slice(0,max):''
const fingerprint=value=>/^sha256:[0-9a-f]{64}$/.test(value||'')
export function publicSourceUrl(value){
 const candidates=ownText(value,8192).match(/https?:\/\/[^\s<>"']+/g)||[]
 if(candidates.length!==1)return ''
 try{
  const url=new URL(candidates[0].replace(/[，。；、）)\]】]+$/,''))
  const host=url.hostname.toLowerCase().replace(/\.+$/,'')
  if(url.username||url.password||!host.includes('.')||/^[\d.]+$/.test(host)||host.includes(':')||/(^|\.)(localhost|local|lan|internal)$/.test(host))return ''
  url.search='';url.hash=''
  return url.href.length<=2048?url.href:''
 }catch{return ''}
}
function validFile(file){return file&&typeof file.path==='string'&&file.path&&typeof file.name==='string'&&file.name&&Number.isFinite(file.size)&&file.size>0&&fingerprint(file.fingerprint)}
export function createDownloadCatalog(storage,{scope,ownerId},uuid=()=>crypto.randomUUID(),now=()=>new Date().toISOString()){
 if(!scope||!Number.isSafeInteger(Number(ownerId))||Number(ownerId)<1)throw Error('请先登录后读取本机下载记录')
 const key=`xiats.creation.downloads.v1:${encodeURIComponent(JSON.stringify([scope,String(ownerId)]))}`
 function list(){const rows=JSON.parse(storage.getItem(key)||'[]');if(!Array.isArray(rows))throw Error('本机下载记录格式无法读取');return rows}
 return {list,record({files,sourceUrl='',result={}}){
   if(!Array.isArray(files)||!files.length||files.some(file=>!validFile(file)))throw Error('只有实际保存并核对内容的文件才能加入下载记录')
   const batch=uuid(),downloadedAt=now()
   const rows=files.map((file,index)=>({id:`${batch}:${index}`,file:{path:file.path,name:file.name,size:file.size,fingerprint:file.fingerprint},title:ownText(result.title,200)||file.name,source_url:publicSourceUrl(sourceUrl),source_author:ownText(result.nickname,200),tool:ownText(result.tool,100),sourceRecordId:ownText(result.export_id,200)||null,downloadedAt,publishedAt:null,sourceKind:'download'}))
   storage.setItem(key,JSON.stringify([...rows,...list()]));return rows
 }}
}
export function mediaLibraryRecords(files,kind){
 return files.map((file,index)=>({id:`library:${kind}:${index}:${file.name}`,file:{path:file.path,name:file.name,size:file.size,fingerprint:null},title:file.name,source_url:'',source_author:'',tool:'',sourceRecordId:null,downloadedAt:null,publishedAt:null,sourceKind:'media_library'}))
}
const refKey=ref=>JSON.stringify([ref.namespace,String(ref.id),String(ref.version),ref.storage_scope,ref.device_ref||''])
export async function registerDownloadSelection({project,selections,registry,inspect,client,assertCurrent}){
 assertCurrent()
 if(!project?.id||!project.rev||project.archived_at)throw Error('请选择当前可编辑的作品')
 if(!Array.isArray(selections)||!selections.length)throw Error('请明确选择需要加入作品的文件')
 const ready=[]
 // Check every selected physical file before the first cloud metadata mutation.
 for(let index=0;index<selections.length;index++){
   const selected=selections[index]
   if(!['reference','production'].includes(selected.purpose))throw Error('请选择参考资料或用于成片')
   assertCurrent();const actual=await inspect(selected.record.file.path);assertCurrent()
   if(!validFile(actual))throw Error('实际文件不可用，不能登记为就绪素材')
   if(selected.record.file.fingerprint&&actual.fingerprint!==selected.record.file.fingerprint)throw Error('文件内容已变化，请保留原下载记录并另行登记新版本')
   if(ready.some(item=>item.body.fingerprint===actual.fingerprint))throw Error('所选文件内容重复，请保留一条并明确其用途后再关联')
   if(selected.record.source_url&&!publicSourceUrl(selected.record.source_url))throw Error('来源链接不是可登记的公开页面，请修正或明确留空')
   const local=registry.remember(actual,{purpose:selected.purpose,usage_note:ownText(selected.usage_note,2000)})
   const body={...local,order:index,source_url:publicSourceUrl(selected.record.source_url),source_author:ownText(selected.record.source_author,200)}
   ready.push({body,selected})
 }
 const references=[]
 for(const {body,selected} of ready){
   assertCurrent();let asset=await client.registerAsset(body);assertCurrent()
   if(asset.archived_at)throw Error('该文件的目录记录已归档，请先在作品素材中明确恢复')
   const changes={}
   if(selected.update_source){
     const previous={source_url:asset.source_url||'',source_author:asset.source_author||''},next={source_url:body.source_url,source_author:body.source_author}
     const fields=Object.keys(next).filter(key=>next[key]!==previous[key])
     const approval=selected.sourceApproval
     const exact=approval&&approval.assetId===asset.id&&approval.expectedRev===asset.rev&&JSON.stringify(approval.previous)===JSON.stringify(previous)&&JSON.stringify(approval.next)===JSON.stringify(next)
     if(fields.some(key=>previous[key])&&!exact){
       const error=Error('已有来源说明与当前输入不同，请先对照原值和新值再明确确认')
       error.code='source_conflict';error.sourceConflict={recordId:selected.record.id,assetId:asset.id,expectedRev:asset.rev,previous,next};throw error
     }
     for(const key of fields)changes[key]=next[key]
   }
   for(const key of ['purpose','order'])if(asset[key]!==body[key])changes[key]=body[key]
   if(body.usage_note&&asset.usage_note!==body.usage_note)changes.usage_note=body.usage_note
   if(Object.keys(changes).length){assertCurrent();asset=await client.updateAsset(asset.id,{expected_rev:asset.rev,...changes});assertCurrent()}
   const reference={namespace:'creation_asset',id:String(asset.id),version:String(asset.version),storage_scope:'cloud',kind:asset.kind}
   if(!references.some(r=>refKey(r)===refKey(reference)))references.push(reference)
 }
 const selectedKeys=new Set(references.map(refKey))
 const prior=(project.references||[]).filter(ref=>!selectedKeys.has(refKey(ref)))
 assertCurrent();const result=await client.updateProject(project.id,{expected_rev:project.rev,references:[...prior,...references]});assertCurrent()
 return result
}
