"""Owned metadata transactions, CAS and immutable renderer snapshots."""
from copy import deepcopy
from datetime import datetime
import hashlib,json,base64
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from app.tools.creation.models import CreationProject
from app.tools.creation.references import require_project,require_source,identity
from app.tools.creation.api import create_asset_in_session
from app.tools.creation.assets import AssetCreate
from app.tools.creation.outputs import create_output_in_session,OutputCreate
from .models import PrivateRecord,PrivateRevision,LayoutDraft,LayoutRevision,RenderSnapshot,TemplateOperation
from .assets import (read_image_reference,read_template_asset_bytes,store_png,asset_view,asset_reference,require_asset,cleanup_failed_files)
from .recipes import recipe_layout,RENDERER_VERSION,RECIPES
from .render import render_layout,resolve_style,application_status
from .fonts import resolve_font

def fingerprint(value): return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),default=str).encode()).hexdigest()
def operation_query(user_id,key): return select(TemplateOperation).where(TemplateOperation.user_id==user_id,TemplateOperation.operation_key==fingerprint(key))
def run_operation(session,user_id,key,kind,payload,action):
    digest=fingerprint({'kind':kind,'payload':payload})
    existing=session.exec(operation_query(user_id,key)).first()
    def replay(row):
        if row.payload_hash!=digest: raise HTTPException(409,'操作标识已用于不同内容，请恢复原请求或明确开始新操作')
        return row.result
    if existing:return replay(existing)
    try:
        row=TemplateOperation(user_id=user_id,operation_key=fingerprint(key),payload_hash=digest,kind=kind)
        session.add(row);session.flush()
        result=jsonable_encoder(action())
        row.result=result;session.add(row);session.commit();session.info.pop('ct_new_files',None)
        return result
    except IntegrityError:
        session.rollback();cleanup_failed_files(session)
        existing=session.exec(operation_query(user_id,key)).first()
        if existing:return replay(existing)
        raise HTTPException(409,'记录已被其他会话修改，请保留草稿并重新载入')
    except BaseException:
        session.rollback();cleanup_failed_files(session);raise

def require_private(session,user_id,record_id,kind=None):
    row=session.get(PrivateRecord,record_id)
    if not row or row.user_id!=user_id or (kind and row.kind!=kind):raise HTTPException(404,'模板或品牌不存在')
    return row

def private_revision(session,user_id,revision_id,kind):
    version=session.get(PrivateRevision,revision_id)
    if not version:raise HTTPException(404,'模板或品牌版本不存在')
    row=require_private(session,user_id,version.record_id,kind)
    return row,version

def private_view(session,row,revision=None):
    version=session.exec(select(PrivateRevision).where(PrivateRevision.record_id==row.id,PrivateRevision.revision==(revision or row.revision))).first()
    return {'id':row.id,'kind':row.kind,'name':version.content['name'],'revision':version.revision,'revisionId':version.id,'archived':row.archived,'content':version.content['value'],'createdAt':version.created_at.isoformat()}

def validate_brand(session,user_id,values):
    if values.get('logoRef'):read_image_reference(session,user_id,values['logoRef'])
    if values.get('voiceRef'):
        ref=values['voiceRef'];source=require_source(session,user_id,ref)
        underlying=source.reference if ref['namespace']=='creation_asset' else ref
        if underlying['namespace']!='voice_profile':raise HTTPException(422,'声音预设必须选择真实个人音色，静态图片仍不应用声音')
    if values.get('fontId'):resolve_font(values['fontId'])

def validate_layout_assets(session,user_id,layout,brand=None):
    ref=resolve_style(layout,brand or {}).get('logoRef')
    if ref:read_image_reference(session,user_id,ref)
    for page in layout['pages']:
        for e in page['elements']:
            if e['type']=='image' and e.get('reference'):read_image_reference(session,user_id,e['reference'])

def save_private(session,user_id,kind,body,record_id=None):
    value=(body.layout if kind=='template' else body.values).model_dump(exclude_unset=True)
    if kind=='template':validate_layout_assets(session,user_id,value)
    else:validate_brand(session,user_id,value)
    if record_id:
        row=require_private(session,user_id,record_id,kind)
        count=session.execute(update(PrivateRecord).where(PrivateRecord.id==row.id,PrivateRecord.revision==body.expectedRev).values(revision=body.expectedRev+1,name=body.name,archived=body.archived).execution_options(synchronize_session=False)).rowcount
        if count!=1:raise HTTPException(409,'模板或品牌版本已变化，请保留草稿')
        revision=body.expectedRev+1
    else:
        if body.expectedRev!=0:raise HTTPException(409,'新记录的 expectedRev 必须为0')
        row=PrivateRecord(user_id=user_id,kind=kind,name=body.name,archived=body.archived);session.add(row);session.flush();revision=1
    version=PrivateRevision(record_id=row.id,revision=revision,content={'name':body.name,'value':value})
    session.add(version);session.flush();session.refresh(row)
    return private_view(session,row,revision)

def require_layout(session,user_id,layout_id):
    row=session.get(LayoutDraft,layout_id)
    if not row or row.user_id!=user_id:raise HTTPException(404,'版式不存在')
    require_project(session,user_id,row.project_id,allow_archived=True)
    return row

def current_content(session,row):
    version=session.exec(select(LayoutRevision).where(LayoutRevision.layout_id==row.id,LayoutRevision.revision==row.revision)).first()
    return version.content

def layout_view(session,row):
    project=require_project(session,row.user_id,row.project_id,allow_archived=True)
    return {'id':row.id,'projectId':row.project_id,'projectRev':project.rev,'name':row.name,'revision':row.revision,**current_content(session,row)}

def advance_project(session,user_id,project_id,expected_rev):
    require_project(session,user_id,project_id,current_read=True)
    count=session.execute(update(CreationProject).where(CreationProject.id==project_id,CreationProject.user_id==user_id,CreationProject.rev==expected_rev,CreationProject.archived_at.is_(None)).values(rev=expected_rev+1,updated_at=datetime.utcnow()).execution_options(synchronize_session=False)).rowcount
    if count!=1:raise HTTPException(409,'作品上下文已变化，请保留版式草稿并重新载入作品')
    session.expire_all()
    return expected_rev+1

def brand_values(session,user_id,revision_id,allow_archived=True):
    if revision_id is None:return {}
    row,version=private_revision(session,user_id,revision_id,'brand')
    if row.archived and not allow_archived:raise HTTPException(409,'品牌已归档，请选择可用版本')
    return deepcopy(version.content['value'])

def script_source(session,user_id,project_id,layout):
    selection=layout.get('scriptSelection')
    if not selection:return None
    from app.tools.script.services.documents import get_version
    version=get_version(session,user_id,selection['docId'],selection['versionId'],project_id=project_id)
    if selection['start']>=selection['end'] or selection['end']>len(version['body']):raise HTTPException(422,'所选脚本片段范围无效')
    if not any(p['id']==selection['pageId'] and any(e['id']==selection['elementId'] and e['type']=='text' for e in p['elements']) for p in layout['pages']):raise HTTPException(422,'脚本应用位置不存在')
    return {**selection,'selectedText':version['body'][selection['start']:selection['end']]}

def create_layout(session,user_id,project_id,body):
    require_project(session,user_id,project_id)
    if body.recipeId:
        if body.recipeId not in {r['id'] for r in RECIPES}:raise HTTPException(422,'未知内置配方')
        layout=recipe_layout(body.recipeId)
    else:
        record,version=private_revision(session,user_id,body.templateRevisionId,'template')
        if record.archived:raise HTTPException(409,'模板已归档，请选择其他版本')
        layout=deepcopy(version.content['value'])
    brand=brand_values(session,user_id,body.brandRevisionId,False)
    validate_layout_assets(session,user_id,layout,brand)
    source=script_source(session,user_id,project_id,layout)
    project_rev=advance_project(session,user_id,project_id,body.expectedProjectRev)
    row=LayoutDraft(user_id=user_id,project_id=project_id,name=body.name);session.add(row);session.flush()
    content={'layout':layout,'templateRevisionId':body.templateRevisionId,'brandRevisionId':body.brandRevisionId,'brandSnapshot':brand,'scriptSource':source}
    session.add(LayoutRevision(layout_id=row.id,revision=1,content=content));session.flush()
    return {**layout_view(session,row),'projectRev':project_rev}

def save_layout(session,user_id,row,body):
    old=current_content(session,row);layout=body.layout.model_dump(exclude_unset=True)
    template_id=body.templateRevisionId if 'templateRevisionId' in body.model_fields_set else old['templateRevisionId']
    template_layout=old['layout']
    if template_id!=old['templateRevisionId']:
        if not template_id or not body.acknowledgeTemplateChange:raise HTTPException(422,'更换模板版本前必须明确确认升级预览')
        record,version=private_revision(session,user_id,template_id,'template')
        if record.archived:raise HTTPException(409,'目标模板已归档')
        template_layout=version.content['value']
    if layout['recipeId']!=template_layout['recipeId'] or layout['defaults']!=template_layout['defaults']:raise HTTPException(422,'模板默认值不能由普通编辑覆盖，请用局部修改或明确选择模板修订')
    brand_id=body.brandRevisionId if 'brandRevisionId' in body.model_fields_set else old['brandRevisionId']
    if brand_id!=old['brandRevisionId'] and not body.acknowledgeBrandChange:raise HTTPException(422,'采用不同品牌版本前必须确认差异预览')
    brand=brand_values(session,user_id,brand_id,brand_id==old['brandRevisionId'])
    previous_style=resolve_style(old['layout'],old['brandSnapshot']);next_style=resolve_style(layout,brand)
    if previous_style['fontId']!=next_style['fontId']:
        try:resolve_font(previous_style['fontId'])
        except HTTPException:
            if not body.acknowledgeFontReplacement:raise HTTPException(422,'原字体缺失，请明确确认替代字体再保存')
    resolve_font(next_style['fontId']);validate_layout_assets(session,user_id,layout,brand)
    source=script_source(session,user_id,row.project_id,layout)
    project_rev=advance_project(session,user_id,row.project_id,body.expectedProjectRev)
    count=session.execute(update(LayoutDraft).where(LayoutDraft.id==row.id,LayoutDraft.revision==body.expectedRev).values(revision=body.expectedRev+1,name=body.name,updated_at=datetime.utcnow()).execution_options(synchronize_session=False)).rowcount
    if count!=1:raise HTTPException(409,'版式版本已变化，请保留草稿并重新载入或另存')
    content={'layout':layout,'templateRevisionId':template_id,'brandRevisionId':brand_id,'brandSnapshot':brand,'scriptSource':source}
    session.add(LayoutRevision(layout_id=row.id,revision=body.expectedRev+1,content=content));session.flush();session.refresh(row)
    return {**layout_view(session,row),'projectRev':project_rev}

def preview_layout(session,user_id,row,expected_rev):
    require_project(session,user_id,row.project_id,current_read=True)
    if row.revision!=expected_rev:raise HTTPException(409,'版式已变化，请先保存并重新预览')
    content=current_content(session,row)
    render=render_layout(content['layout'],content['brandSnapshot'],lambda ref:read_image_reference(session,user_id,ref))
    metadata={k:v for k,v in render.items() if k!='pages'}
    pages=[]
    if sum(len(p['bytes']) for p in render['pages'])>32*1024*1024:raise HTTPException(422,'渲染总量超过32MiB，请减少页面尺寸')
    for index,page in enumerate(render['pages']):
        asset=store_png(session,user_id,f'{row.name} · {index+1}',page['bytes'],'output','本人有限版式实际渲染产物；使用者须保有输入素材使用权')
        pages.append({'pageId':page['pageId'],'assetId':asset.id,'sha256':asset.fingerprint})
    frozen={**content,**metadata,'pages':pages}
    snapshot=RenderSnapshot(user_id=user_id,layout_id=row.id,layout_revision=row.revision,fingerprint='sha256:'+fingerprint(frozen),content=frozen)
    session.add(snapshot);session.flush()
    return {'snapshotId':snapshot.id}

def require_snapshot(session,user_id,snapshot_id):
    row=session.get(RenderSnapshot,snapshot_id)
    if not row or row.user_id!=user_id:raise HTTPException(404,'渲染快照不存在')
    require_layout(session,user_id,row.layout_id)
    return row

def preview_view(session,user_id,snapshot_id):
    snapshot=require_snapshot(session,user_id,snapshot_id);content=snapshot.content
    pages=[{**p,'dataUrl':'data:image/png;base64,'+base64.b64encode(read_template_asset_bytes(session,user_id,p['assetId'])).decode()} for p in content['pages']]
    return {'snapshotId':snapshot.id,'layoutId':snapshot.layout_id,'layoutRev':snapshot.layout_revision,'contentFingerprint':snapshot.fingerprint,'rendererVersion':content['rendererVersion'],'effectiveStyle':content['effectiveStyle'],'font':content['font'],'application':content['application'],'pages':pages}

def export_layout(session,user_id,row,body):
    require_project(session,user_id,row.project_id,current_read=True)
    snapshot=require_snapshot(session,user_id,body.snapshotId)
    if snapshot.layout_id!=row.id:raise HTTPException(404,'快照不属于当前版式')
    if row.revision!=body.expectedRev or snapshot.layout_revision!=row.revision:raise HTTPException(409,'预览已过期，请保存后重新预览')
    frozen=snapshot.content
    if frozen['rendererVersion']!=RENDERER_VERSION or resolve_font(frozen['font']['id'])['checksum']!=frozen['font']['checksum']:raise HTTPException(409,'字体或渲染器版本已变化，请重新预览')
    sources=[]
    for asset in frozen['sourceAssets']:
        data=read_image_reference(session,user_id,asset['reference'])
        if 'sha256:'+hashlib.sha256(data).hexdigest()!=asset['fingerprint']:raise HTTPException(409,'来源素材与预览不一致，请重新关联并预览')
        sources.append(asset['reference'])
    outputs=[];catalog=[]
    for index,page in enumerate(frozen['pages']):
        asset=require_asset(session,user_id,page['assetId']);data=read_template_asset_bytes(session,user_id,asset.id)
        if asset.fingerprint!=page['sha256']:raise HTTPException(409,'产物字节与预览不一致')
        ref=asset_reference(asset)
        catalog.append(create_asset_in_session(session,user_id,AssetCreate(reference=ref,name=asset.name,kind='image',purpose='production',order=index,fingerprint=asset.fingerprint,usage_note=asset.usage_note)))
        outputs.append({'reference':ref,'fingerprint':asset.fingerprint,'mediaKind':'image'})
    selection=frozen.get('scriptSource');script={'docId':selection['docId'],'versionId':selection['versionId']} if selection else None
    body_out=OutputCreate(operationId=f'ct_snapshot_{snapshot.id}',mediaKind='image' if len(outputs)==1 else 'image_set',productionKind='static',scriptVersion=script,assetRefs=sources,outputAssets=outputs,parameters={'mode':'static','width':frozen['layout']['width'],'height':frozen['layout']['height']})
    output=create_output_in_session(session,user_id,row.project_id,body_out)
    return {'snapshotId':snapshot.id,'outputRevision':output,'coverRef':outputs[0]['reference'] if len(outputs)==1 else None,'catalogAssetIds':[a['id'] for a in catalog]}

def export_view(session,user_id,result):
    snapshot=require_snapshot(session,user_id,result['snapshotId']);files=[]
    for index,page in enumerate(snapshot.content['pages']):
        data=read_template_asset_bytes(session,user_id,page['assetId'])
        files.append({'name':f'layout-{snapshot.layout_id}-r{snapshot.layout_revision}-{index+1:02d}.png','dataBase64':base64.b64encode(data).decode(),'sha256':page['sha256']})
    return {**result,'files':files}
