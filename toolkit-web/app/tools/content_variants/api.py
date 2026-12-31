from fastapi import APIRouter,Depends,Query
from sqlmodel import select
from app.core.auth import get_current_user
from app.core.db import get_session,User
from app.tools.creation.references import require_project
from .contracts import VariantCreate,VariantPatch,SyncPreview,SyncApply,RevisionOperation,DeliveryRequest,ArchiveRequest
from .models import ContentVariant
from . import service
router=APIRouter(prefix='/api/v1/creation/projects/{project_id}/variants',tags=['content-variants'])
def ok(value):return {'code':0,'data':value}

@router.get('')
def listing(project_id:int,includeArchived:bool=False,limit:int=Query(100,ge=1,le=200),offset:int=Query(0,ge=0),user:User=Depends(get_current_user)):
    with get_session() as s:
        require_project(s,user.id,project_id)
        query=select(ContentVariant).where(ContentVariant.user_id==user.id,ContentVariant.project_id==project_id)
        if not includeArchived:query=query.where(ContentVariant.archived_at.is_(None))
        rows=s.exec(query.order_by(ContentVariant.id.desc()).offset(offset).limit(limit)).all()
        return ok({'rows':[service.view(s,row) for row in rows]})
@router.get('/{variant_id}')
def get(project_id:int,variant_id:int,user:User=Depends(get_current_user)):
    with get_session() as s:return ok(service.view(s,service.require_variant(s,user.id,project_id,variant_id)))
@router.post('')
def create(project_id:int,body:VariantCreate,user:User=Depends(get_current_user)):
    with get_session() as s:
        value=service.create_variant(s,user.id,project_id,body);s.commit();return ok(value)
@router.patch('/{variant_id}')
def save(project_id:int,variant_id:int,body:VariantPatch,user:User=Depends(get_current_user)):
    with get_session() as s:
        value=service.save_variant(s,user.id,project_id,variant_id,body);s.commit();return ok(value)
@router.post('/{variant_id}/sync-preview')
def preview(project_id:int,variant_id:int,body:SyncPreview,user:User=Depends(get_current_user)):
    with get_session() as s:return ok(service.sync_preview(s,user.id,project_id,variant_id,body))
@router.post('/{variant_id}/sync')
def sync(project_id:int,variant_id:int,body:SyncApply,user:User=Depends(get_current_user)):
    with get_session() as s:
        value=service.sync_variant(s,user.id,project_id,variant_id,body);s.commit();return ok(value)
@router.post('/{variant_id}/validate')
def validate(project_id:int,variant_id:int,body:RevisionOperation,user:User=Depends(get_current_user)):
    with get_session() as s:
        value=service.validate_variant(s,user.id,project_id,variant_id,body);s.commit();return ok(value)
@router.post('/{variant_id}/delivery')
def delivery(project_id:int,variant_id:int,body:DeliveryRequest,user:User=Depends(get_current_user)):
    with get_session() as s:
        value=service.deliver_variant(s,user.id,project_id,variant_id,body);s.commit();return ok(value)
@router.post('/{variant_id}/archive')
def archive(project_id:int,variant_id:int,body:ArchiveRequest,user:User=Depends(get_current_user)):
    with get_session() as s:
        value=service.archive_variant(s,user.id,project_id,variant_id,body);s.commit();return ok(value)
