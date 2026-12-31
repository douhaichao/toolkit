"""S05 router; host registers it explicitly alongside the foundation router."""
from fastapi import APIRouter, Depends, Request, Query
from sqlmodel import select
from app.core.auth import get_current_user
from app.core.db import User, get_session
from .references import require_project, Reference
from .output_models import OutputRevision, PlatformDeliveryPackage, GenerationAttempt
from .outputs import OutputCreate, create_output_in_session, require_output, output_view, Strict, verify_cloud_output_source
from .delivery import DeliveryCreate, create_delivery_in_session, require_package, bundle_view, package_view, recheck_package, export_manifest
from .generation_attempts import AttemptCreate, AttemptPatch, create_attempt_in_session, require_attempt, attempt_view, update_attempt
from .platform_rules import platform_rules

router=APIRouter(prefix='/api/v1/creation',tags=['creation-outputs'])
def ok(value): return {'code':0,'data':value}


@router.post('/projects/{project_id}/outputs')
def create_output(project_id:int,body:OutputCreate,request:Request,user:User=Depends(get_current_user)):
    with get_session() as s:
        # Set only by trusted host integration, never by request fields.
        verifier=getattr(request.app.state,'creation_output_cloud_verifier',None)
        value=create_output_in_session(s,user.id,project_id,body,cloud_verifier=verifier)
        s.commit(); return ok(value)


@router.get('/projects/{project_id}/outputs')
def list_outputs(project_id:int,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),user:User=Depends(get_current_user)):
    with get_session() as s:
        require_project(s,user.id,project_id)
        rows=s.exec(select(OutputRevision).where(OutputRevision.user_id==user.id,OutputRevision.project_id==project_id).order_by(OutputRevision.id.desc()).offset(offset).limit(limit)).all()
        return ok({'rows':[output_view(r,s) for r in rows]})


@router.get('/projects/{project_id}/outputs/{output_id}')
def get_output(project_id:int,output_id:int,user:User=Depends(get_current_user)):
    with get_session() as s: return ok(output_view(require_output(s,user.id,project_id,output_id),s))


@router.get('/platform-rules/{platform}')
def get_rules(platform:str,user:User=Depends(get_current_user)):
    return ok(platform_rules(platform))


@router.post('/projects/{project_id}/delivery-packages')
def create_package(project_id:int,body:DeliveryCreate,user:User=Depends(get_current_user)):
    with get_session() as s:
        value=create_delivery_in_session(s,user.id,project_id,body); s.commit(); return ok(value)


@router.get('/projects/{project_id}/delivery-packages')
def list_packages(project_id:int,outputRevisionId:int|None=None,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),user:User=Depends(get_current_user)):
    with get_session() as s:
        require_project(s,user.id,project_id)
        query=select(PlatformDeliveryPackage).where(PlatformDeliveryPackage.user_id==user.id,PlatformDeliveryPackage.project_id==project_id)
        if outputRevisionId is not None: query=query.where(PlatformDeliveryPackage.output_revision_id==outputRevisionId)
        rows=s.exec(query.order_by(PlatformDeliveryPackage.id.desc()).offset(offset).limit(limit)).all()
        return ok({'rows':[package_view(r) for r in rows]})


@router.get('/projects/{project_id}/delivery-packages/{package_id}')
def get_package(project_id:int,package_id:int,user:User=Depends(get_current_user)):
    with get_session() as s: return ok(bundle_view(s,user.id,require_package(s,user.id,project_id,package_id)))


@router.post('/projects/{project_id}/delivery-packages/{package_id}/recheck')
def recheck(project_id:int,package_id:int,user:User=Depends(get_current_user)):
    with get_session() as s: return ok(recheck_package(s,user.id,require_package(s,user.id,project_id,package_id)))


@router.get('/projects/{project_id}/delivery-packages/{package_id}/manifest')
def manifest(project_id:int,package_id:int,user:User=Depends(get_current_user)):
    with get_session() as s: return ok(export_manifest(s,user.id,require_package(s,user.id,project_id,package_id)))


@router.post('/projects/{project_id}/generation-attempts')
def create_attempt(project_id:int,body:AttemptCreate,user:User=Depends(get_current_user)):
    with get_session() as s:
        value=create_attempt_in_session(s,user.id,project_id,body); s.commit(); return ok(value)


@router.get('/projects/{project_id}/generation-attempts')
def list_attempts(project_id:int,limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),user:User=Depends(get_current_user)):
    with get_session() as s:
        require_project(s,user.id,project_id)
        rows=s.exec(select(GenerationAttempt).where(GenerationAttempt.user_id==user.id,GenerationAttempt.project_id==project_id).order_by(GenerationAttempt.id.desc()).offset(offset).limit(limit)).all()
        return ok({'rows':[attempt_view(r) for r in rows]})


@router.get('/projects/{project_id}/generation-attempts/{attempt_id}')
def get_attempt(project_id:int,attempt_id:int,user:User=Depends(get_current_user)):
    with get_session() as s: return ok(attempt_view(require_attempt(s,user.id,project_id,attempt_id)))


@router.patch('/projects/{project_id}/generation-attempts/{attempt_id}')
def patch_attempt(project_id:int,attempt_id:int,body:AttemptPatch,user:User=Depends(get_current_user)):
    with get_session() as s:
        value=update_attempt(s,user.id,project_id,attempt_id,body); s.commit(); return ok(value)


class VerifyAssetRequest(Strict):
    reference: Reference


@router.post('/projects/{project_id}/output-assets/verify')
def verify_asset(project_id:int,body:VerifyAssetRequest,request:Request,user:User=Depends(get_current_user)):
    with get_session() as s:
        require_project(s,user.id,project_id)
        verifier=getattr(request.app.state,'creation_output_cloud_verifier',None) or verify_cloud_output_source
        ref=body.reference.model_dump()
        result=verifier(s,user.id,ref)
        return ok({'reference':ref,**result,'trust':'verified_bytes'})
