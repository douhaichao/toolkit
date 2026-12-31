"""Authenticated finite template API. No network calls, arbitrary paths or paid jobs."""
import base64,json,hashlib
from pathlib import Path
from typing import Annotated,Literal
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlmodel import select
from app.core.auth import get_current_user
from app.core.db import User,get_session
from app.core.billing import user_level
from app.tools.creation.references import require_project
from app.tools.creation.api import create_asset_in_session
from app.tools.creation.assets import AssetCreate
from . import assets,service
from .models import TemplateAsset,PrivateRecord,PrivateRevision,LayoutDraft
from .contracts import Upload,TemplateSave,BrandSave,LayoutCreate,LayoutSave,Preview,Export,BrandPreview,Fragment,TemplatePreview
from .recipes import RECIPES,recipe_layout,RENDERER_VERSION
from .fonts import font_catalog
from .render import resolve_style,application_status

router=APIRouter(prefix='/api/v1/creation-templates',tags=['creation-templates'])
SAMPLE_DIR=Path(__file__).resolve().parent/'samples'
def ok(data):return {'code':0,'message':'ok','data':data}
def payload(body,**context):return {**context,**body.model_dump(exclude={'operationId'},exclude_unset=True)}
def require_download(session,user):
    if user_level(session,user)!='svip':raise HTTPException(403,'保存产物需开通会员；未开通可在线预览')

@router.get('/catalog')
def catalog(user:User=Depends(get_current_user)):
    try:manifest=json.loads((SAMPLE_DIR/'manifest.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):manifest={}
    rows=[]
    for recipe in RECIPES:
        proof=manifest.get('recipes',{}).get(recipe['id'])
        if not proof or proof.get('rendererVersion')!=RENDERER_VERSION or not all((SAMPLE_DIR/p['file']).is_file() for p in proof['pages']):continue
        rows.append({**recipe,'layout':recipe_layout(recipe['id']),'samplePages':proof['pages'],'sampleFont':proof['font'],'rendererVersion':RENDERER_VERSION})
    return ok({'recipes':rows,'fonts':font_catalog(),'capabilities':{'schemaVersion':1,'maxPages':8,'maxUploadBytes':assets.MAX_UPLOAD_BYTES,'staticPreview':'actual_png','voice':'unsupported','subtitle':'unsupported'},'unavailableReason':None if rows else '内置配方尚无匹配渲染版本的真实样例'})

@router.get('/samples/{recipe}/{page}')
def sample(recipe:str,page:int,user:User=Depends(get_current_user)):
    if recipe not in {r['id'] for r in RECIPES} or page<1 or page>8:raise HTTPException(404,'样例不存在')
    try:
        manifest=json.loads((SAMPLE_DIR/'manifest.json').read_text(encoding='utf-8'));entry=manifest['recipes'][recipe]['pages'][page-1];data=(SAMPLE_DIR/entry['file']).read_bytes()
        if 'sha256:'+hashlib.sha256(data).hexdigest()!=entry['sha256']:raise HTTPException(409,'样例文件已变化')
    except (OSError,ValueError,KeyError,IndexError):raise HTTPException(404,'实际样例尚未生成')
    return ok({'dataUrl':'data:image/png;base64,'+base64.b64encode(data).decode(),'sha256':entry['sha256']})

@router.post('/assets')
def upload_image(body:Upload,user:User=Depends(get_current_user)):
    with get_session() as session:
        def action():
            data,size=assets.normalize_upload(body.dataBase64)
            row=assets.store_png(session,user.id,body.name,data,'input',body.usageNote)
            catalog=create_asset_in_session(session,user.id,AssetCreate(reference=assets.asset_reference(row),name=row.name,kind='image',purpose='reference',fingerprint=row.fingerprint,usage_note=row.usage_note))
            return {**assets.asset_view(row),'catalogAssetId':catalog['id']}
        return ok(service.run_operation(session,user.id,body.operationId,'upload',payload(body),action))

@router.get('/assets')
def list_assets(user:User=Depends(get_current_user),role:Literal['all','input','output']='all',limit:Annotated[int,Query(ge=1,le=200)]=200,before:Annotated[int|None,Query(ge=1)]=None,q:Annotated[str,Query(max_length=200)]=''):
    with get_session() as session:
        query=select(TemplateAsset).where(TemplateAsset.user_id==user.id,TemplateAsset.status=='ready')
        if role!='all':query=query.where(TemplateAsset.role==role)
        if before is not None:query=query.where(TemplateAsset.id<before)
        if q.strip():query=query.where(TemplateAsset.name.contains(q.strip(),autoescape=True))
        rows=session.exec(query.order_by(TemplateAsset.id.desc()).limit(limit+1)).all()
        has_more=len(rows)>limit;rows=rows[:limit]
        return ok({'rows':[assets.asset_view(r) for r in rows],'nextCursor':rows[-1].id if has_more else None})

@router.get('/assets/{asset_id}')
def read_asset(asset_id:int,user:User=Depends(get_current_user)):
    with get_session() as session:return ok(assets.asset_view(assets.require_asset(session,user.id,asset_id)))

@router.get('/assets/{asset_id}/preview')
def preview_asset(asset_id:int,user:User=Depends(get_current_user)):
    with get_session() as session:
        row=assets.require_asset(session,user.id,asset_id);data=assets.read_template_asset_bytes(session,user.id,asset_id)
        return ok({'dataUrl':'data:image/png;base64,'+base64.b64encode(data).decode(),'sha256':row.fingerprint})

def list_private(kind,user):
    with get_session() as session:
        rows=session.exec(select(PrivateRecord).where(PrivateRecord.user_id==user.id,PrivateRecord.kind==kind).order_by(PrivateRecord.id.desc())).all()
        return ok({'rows':[service.private_view(session,r) for r in rows]})

def write_private(kind,body,user,record_id=None):
    with get_session() as session:
        if record_id:service.require_private(session,user.id,record_id,kind)
        return ok(service.run_operation(session,user.id,body.operationId,kind,payload(body,recordId=record_id),lambda:service.save_private(session,user.id,kind,body,record_id)))

def private_history(kind,record_id,user):
    with get_session() as session:
        row=service.require_private(session,user.id,record_id,kind)
        versions=session.exec(select(PrivateRevision).where(PrivateRevision.record_id==row.id).order_by(PrivateRevision.revision)).all()
        return ok({'rows':[service.private_view(session,row,v.revision) for v in versions]})

@router.get('/templates')
def templates(user:User=Depends(get_current_user)):return list_private('template',user)
@router.post('/templates')
def add_template(body:TemplateSave,user:User=Depends(get_current_user)):return write_private('template',body,user)
@router.patch('/templates/{record_id}')
def update_template(record_id:int,body:TemplateSave,user:User=Depends(get_current_user)):return write_private('template',body,user,record_id)
@router.get('/templates/{record_id}/revisions')
def template_history(record_id:int,user:User=Depends(get_current_user)):return private_history('template',record_id,user)
@router.get('/brands')
def brands(user:User=Depends(get_current_user)):return list_private('brand',user)
@router.post('/brands')
def add_brand(body:BrandSave,user:User=Depends(get_current_user)):return write_private('brand',body,user)
@router.patch('/brands/{record_id}')
def update_brand(record_id:int,body:BrandSave,user:User=Depends(get_current_user)):return write_private('brand',body,user,record_id)
@router.get('/brands/{record_id}/revisions')
def brand_history(record_id:int,user:User=Depends(get_current_user)):return private_history('brand',record_id,user)

@router.get('/projects/{project_id}/layouts')
def list_layouts(project_id:int,user:User=Depends(get_current_user)):
    with get_session() as session:
        require_project(session,user.id,project_id,allow_archived=True)
        rows=session.exec(select(LayoutDraft).where(LayoutDraft.user_id==user.id,LayoutDraft.project_id==project_id).order_by(LayoutDraft.updated_at.desc())).all()
        return ok({'rows':[service.layout_view(session,r) for r in rows]})

@router.post('/projects/{project_id}/layouts')
def add_layout(project_id:int,body:LayoutCreate,user:User=Depends(get_current_user)):
    with get_session() as session:
        require_project(session,user.id,project_id,allow_archived=True)
        return ok(service.run_operation(session,user.id,body.operationId,'layout-create',payload(body,projectId=project_id),lambda:service.create_layout(session,user.id,project_id,body)))

@router.get('/layouts/{layout_id}')
def read_layout(layout_id:int,user:User=Depends(get_current_user)):
    with get_session() as session:return ok(service.layout_view(session,service.require_layout(session,user.id,layout_id)))

@router.patch('/layouts/{layout_id}')
def update_layout(layout_id:int,body:LayoutSave,user:User=Depends(get_current_user)):
    with get_session() as session:
        row=service.require_layout(session,user.id,layout_id)
        return ok(service.run_operation(session,user.id,body.operationId,'layout-save',payload(body,layoutId=layout_id),lambda:service.save_layout(session,user.id,row,body)))

@router.get('/layouts/{layout_id}/revisions')
def layout_history(layout_id:int,user:User=Depends(get_current_user)):
    from .models import LayoutRevision
    with get_session() as session:
        row=service.require_layout(session,user.id,layout_id)
        versions=session.exec(select(LayoutRevision).where(LayoutRevision.layout_id==row.id).order_by(LayoutRevision.revision)).all()
        return ok({'rows':[{'revision':v.revision,**v.content} for v in versions]})

@router.post('/layouts/{layout_id}/brand-preview')
def preview_brand(layout_id:int,body:BrandPreview,user:User=Depends(get_current_user)):
    from copy import deepcopy
    with get_session() as session:
        row=service.require_layout(session,user.id,layout_id);current=service.current_content(session,row);brand=service.brand_values(session,user.id,body.brandRevisionId,False)
        proposed=deepcopy(current['layout']);replaced=list(proposed['overrides']) if body.resetOverrides else []
        if body.resetOverrides:proposed['overrides']={}
        before=resolve_style(current['layout'],current['brandSnapshot']);after=resolve_style(proposed,brand)
        return ok({'before':before,'after':after,'changes':[{'field':k,'before':before.get(k),'after':after.get(k)} for k in after if before.get(k)!=after.get(k)],'replacedOverrides':replaced,'application':application_status(after,brand,proposed),'layout':proposed,'brandRevisionId':body.brandRevisionId})

@router.post('/layouts/{layout_id}/script-fragment')
def script_fragment(layout_id:int,body:Fragment,user:User=Depends(get_current_user)):
    from copy import deepcopy
    with get_session() as session:
        row=service.require_layout(session,user.id,layout_id);layout=deepcopy(service.current_content(session,row)['layout']);layout['scriptSelection']=body.model_dump()
        source=service.script_source(session,user.id,row.project_id,layout)
        for page in layout['pages']:
            for element in page['elements']:
                if page['id']==body.pageId and element['id']==body.elementId:element['text']=source['selectedText']
        return ok({'layout':layout,'scriptSource':source})

@router.post('/layouts/{layout_id}/preview')
def render_preview(layout_id:int,body:Preview,user:User=Depends(get_current_user)):
    with get_session() as session:
        row=service.require_layout(session,user.id,layout_id)
        result=service.run_operation(session,user.id,body.operationId,'preview',payload(body,layoutId=layout_id),lambda:service.preview_layout(session,user.id,row,body.expectedRev))
        return ok(service.preview_view(session,user.id,result['snapshotId']))

@router.post('/layouts/{layout_id}/export')
def export(layout_id:int,body:Export,user:User=Depends(get_current_user)):
    with get_session() as session:
        row=service.require_layout(session,user.id,layout_id);require_download(session,user)
        result=service.run_operation(session,user.id,body.operationId,'export',payload(body,layoutId=layout_id),lambda:service.export_layout(session,user.id,row,body))
        return ok(service.export_view(session,user.id,result))

@router.get('/operations/{operation_id}')
def recover_operation(operation_id:str,user:User=Depends(get_current_user)):
    with get_session() as session:
        row=session.exec(service.operation_query(user.id,operation_id)).first()
        if not row:raise HTTPException(404,'版式操作不存在')
        if row.kind=='preview':return ok(service.preview_view(session,user.id,row.result['snapshotId']))
        if row.kind=='export':
            require_download(session,user)
            return ok(service.export_view(session,user.id,row.result))
        return ok(row.result)


@router.post('/layouts/{layout_id}/template-preview')
def preview_template(layout_id:int,body:TemplatePreview,user:User=Depends(get_current_user)):
    from copy import deepcopy
    with get_session() as session:
        row=service.require_layout(session,user.id,layout_id);current=service.current_content(session,row)
        record,version=service.private_revision(session,user.id,body.templateRevisionId,'template')
        if record.archived:raise HTTPException(409,'模板已归档')
        proposed=deepcopy(version.content['value']);warnings=[]
        if body.preserveContent:
            for index,page in enumerate(proposed['pages']):
                if index>=len(current['layout']['pages']):continue
                source=current['layout']['pages'][index]
                for element in page['elements']:
                    match=next((e for e in source['elements'] if e['id']==element['id'] and e['type']==element['type']),None)
                    if match and element['type']=='text':element['text']=match['text']
                    if match and element['type']=='image':element['reference']=match.get('reference')
            if len(proposed['pages'])!=len(current['layout']['pages']):warnings.append('新模板页面数量不同，请逐页核对未映射的文字与图片')
        proposed['overrides']={} if body.resetOverrides else deepcopy(current['layout']['overrides'])
        proposed['scriptSelection']=None
        if current['layout'].get('scriptSelection'):warnings.append('模板更换改变应用位置，稿件引用需要重新明确选择；旧版式仍保留原依据')
        return ok({'layout':proposed,'templateRevisionId':version.id,'beforeRevisionId':current['templateRevisionId'],'replacedOverrides':list(current['layout']['overrides']) if body.resetOverrides else [],'warnings':warnings})
