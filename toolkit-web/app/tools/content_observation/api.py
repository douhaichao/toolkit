"""Session-authenticated S08 HTTP endpoints; local-only interpretation of input."""
from fastapi import APIRouter,Depends,HTTPException
from pydantic import Field
from sqlmodel import select
from app.core.auth import get_current_user
from app.core.db import User,get_session
from app.tools.creation.references import require_project
from .models import Observation,ObservationRevision,ObservationOperation,ImportPreview,ReviewRevision
from .metrics import Contract,Operation,ObservationCreate,ObservationPatch,METRICS
from .service import (transact,operation_query,require_observation,revision_view,validate_snapshot,put_snapshot,correct_snapshot)
from .import_csv import template,preview_csv,export_csv,MAX_BYTES,MAX_ROWS
from .review import ReviewSave,Derive,get_review,review_view,save_review,derive_preview,derive_project,derive_payload

router=APIRouter(prefix='/api/v1/content-observation',tags=['content-observation'])
def ok(data): return {'code':0,'message':'ok','data':data}

class PreviewRequest(Contract):
    csvText: str = Field(max_length=MAX_BYTES)

class ImportRequest(Operation):
    previewId: int = Field(ge=1)
    selectedRows: list[int] = Field(min_length=1,max_length=MAX_ROWS)

@router.get('/metrics')
def metrics(user:User=Depends(get_current_user)):
    return ok({'rows':METRICS,'templateVersion':'1','maxBytes':MAX_BYTES,'maxRows':MAX_ROWS})

@router.get('/template')
def get_template(user:User=Depends(get_current_user)):
    return ok({'filename':'content-observation-v1.csv','content':template()})

@router.get('/operations/{operation_id}')
def get_operation(operation_id:str,user:User=Depends(get_current_user)):
    with get_session() as session:
        row=session.exec(operation_query(user.id,operation_id)).first()
        if not row: raise HTTPException(404,'观察操作不存在')
        require_project(session,user.id,row.project_id,allow_archived=True)
        return ok(row.result)

@router.get('/projects/{project_id}/observations')
def list_observations(project_id:int,archived:bool=False,user:User=Depends(get_current_user)):
    with get_session() as session:
        require_project(session,user.id,project_id,allow_archived=True)
        rows=session.exec(select(Observation).where(Observation.user_id==user.id,Observation.project_id==project_id,Observation.archived==archived).order_by(Observation.id.desc())).all()
        return ok({'rows':[revision_view(session,r) for r in rows]})

@router.post('/projects/{project_id}/observations')
def create_observation(project_id:int,body:ObservationCreate,user:User=Depends(get_current_user)):
    with get_session() as session:
        payload=body.model_dump(exclude={'operationId'})
        def action(operation):
            snapshot=validate_snapshot(session,user.id,project_id,payload)
            return put_snapshot(session,user.id,project_id,snapshot,'manual',body.operationId)[0]
        return ok(transact(session,user.id,project_id,body.operationId,'observation',payload,action))

@router.get('/observations/{observation_id}/history')
def observation_history(observation_id:int,user:User=Depends(get_current_user)):
    with get_session() as session:
        row=require_observation(session,user.id,observation_id)
        rows=session.exec(select(ObservationRevision).where(ObservationRevision.observation_id==row.id).order_by(ObservationRevision.revision)).all()
        return ok({'rows':[r.snapshot for r in rows]})

@router.patch('/observations/{observation_id}')
def patch_observation(observation_id:int,body:ObservationPatch,user:User=Depends(get_current_user)):
    with get_session() as session:
        row=require_observation(session,user.id,observation_id)
        return ok(transact(session,user.id,row.project_id,body.operationId,'correction',{'observationId':observation_id,**body.model_dump(exclude_unset=True,exclude={'operationId'})},lambda op:correct_snapshot(session,user.id,row,body)))

@router.get('/projects/{project_id}/export')
def export_observations(project_id:int,user:User=Depends(get_current_user)):
    with get_session() as session:
        require_project(session,user.id,project_id,allow_archived=True)
        rows=session.exec(select(Observation).where(Observation.user_id==user.id,Observation.project_id==project_id)).all()
        return ok({'filename':f'observations-{project_id}-v1.csv','content':export_csv([revision_view(session,r) for r in rows])})

@router.post('/projects/{project_id}/imports/preview')
def preview_import(project_id:int,body:PreviewRequest,user:User=Depends(get_current_user)):
    with get_session() as session:
        require_project(session,user.id,project_id)
        fingerprint,rows=preview_csv(session,user.id,project_id,body.csvText)
        record=ImportPreview(user_id=user.id,project_id=project_id,file_fingerprint=fingerprint,rows=rows)
        session.add(record);session.commit();session.refresh(record)
        return ok({'previewId':record.id,'fileFingerprint':fingerprint,'rows':rows,'maxBytes':MAX_BYTES,'maxRows':MAX_ROWS})

@router.post('/projects/{project_id}/imports')
def confirm_import(project_id:int,body:ImportRequest,user:User=Depends(get_current_user)):
    with get_session() as session:
        selected=sorted(set(body.selectedRows))
        if len(selected)!=len(body.selectedRows): raise HTTPException(422,'不能重复选择同一行')
        def action(operation):
            preview=session.get(ImportPreview,body.previewId)
            if not preview or preview.user_id!=user.id or preview.project_id!=project_id: raise HTTPException(404,'导入预览不存在')
            rows={r['row']:r for r in preview.rows}
            if any(n not in rows or rows[n]['status'] not in ('valid','duplicate') for n in selected): raise HTTPException(422,'只能明确选择预览中的有效或重复行；错误与冲突行须修正或排除')
            results=[]
            for n in selected:
                snapshot=validate_snapshot(session,user.id,project_id,rows[n]['snapshot'])
                view,status=put_snapshot(session,user.id,project_id,snapshot,'csv',body.operationId)
                results.append({'row':n,'status':status,'observationId':view['id'],'revision':view['revision']})
            return {'importId':operation.id,'operationId':body.operationId,'previewId':preview.id,'fileFingerprint':preview.file_fingerprint,'results':results,'excludedRows':[r['row'] for r in preview.rows if r['row'] not in selected]}
        return ok(transact(session,user.id,project_id,body.operationId,'import',{'previewId':body.previewId,'selectedRows':selected},action))

@router.get('/projects/{project_id}/imports')
def list_imports(project_id:int,user:User=Depends(get_current_user)):
    with get_session() as session:
        require_project(session,user.id,project_id,allow_archived=True)
        rows=session.exec(select(ObservationOperation).where(ObservationOperation.user_id==user.id,ObservationOperation.project_id==project_id,ObservationOperation.kind=='import').order_by(ObservationOperation.id.desc())).all()
        return ok({'rows':[dict(**r.result,createdAt=r.created_at.isoformat()) for r in rows]})

@router.get('/projects/{project_id}/review')
def read_review(project_id:int,user:User=Depends(get_current_user)):
    with get_session() as session:
        require_project(session,user.id,project_id,allow_archived=True)
        row=get_review(session,user.id,project_id)
        return ok(review_view(session,row) if row else None)

@router.get('/projects/{project_id}/review/history')
def review_history(project_id:int,user:User=Depends(get_current_user)):
    with get_session() as session:
        require_project(session,user.id,project_id,allow_archived=True)
        row=get_review(session,user.id,project_id)
        records=session.exec(select(ReviewRevision).where(ReviewRevision.review_id==row.id).order_by(ReviewRevision.revision)).all() if row else []
        return ok({'rows':[review_view(session,row,r.revision) for r in records]})

@router.put('/projects/{project_id}/review')
def put_review(project_id:int,body:ReviewSave,user:User=Depends(get_current_user)):
    with get_session() as session:
        return ok(transact(session,user.id,project_id,body.operationId,'review',body.model_dump(exclude={'operationId'}),lambda op:save_review(session,user.id,project_id,body)))

@router.post('/projects/{project_id}/derive/preview')
def preview_derive(project_id:int,body:Derive,user:User=Depends(get_current_user)):
    with get_session() as session: return ok(derive_preview(session,user.id,project_id,body))

@router.post('/projects/{project_id}/derive')
def confirm_derive(project_id:int,body:Derive,user:User=Depends(get_current_user)):
    with get_session() as session:
        return ok(transact(session,user.id,project_id,body.operationId,'derive',derive_payload(body),lambda op:derive_project(session,user.id,project_id,body)))


@router.get('/projects/{project_id}/derive/sources')
def read_derive_sources(project_id:int,user:User=Depends(get_current_user)):
    from .review import derive_sources
    with get_session() as session:return ok(derive_sources(session,user.id,project_id))

@router.get('/projects/{project_id}/derive/scripts/{doc_id}/versions')
def read_derive_versions(project_id:int,doc_id:int,user:User=Depends(get_current_user)):
    from .review import derive_script_versions
    with get_session() as session:return ok(derive_script_versions(session,user.id,project_id,doc_id))

@router.get('/projects/{project_id}/origin')
def read_origin(project_id:int,user:User=Depends(get_current_user)):
    from .review import derivation_origin
    with get_session() as session:return ok(derivation_origin(session,user.id,project_id))
