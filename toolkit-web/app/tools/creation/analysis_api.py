from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from app.core.auth import get_current_user
from app.core.db import User, get_session
from app.tools.creation import analysis_corrections as service
from app.tools.creation.references import Reference

router=APIRouter(prefix='/api/v1/creation/projects/{project_id}/analysis',tags=['analysis-corrections'])
def ok(data):return {'code':0,'data':data}
class Input(BaseModel):model_config=ConfigDict(extra='forbid')
class TimeMarker(Input):
    startMs:int=Field(ge=0,strict=True)
    endMs:int=Field(gt=0,strict=True)
    text:str=Field(min_length=1,max_length=100000)
    timeSource:Literal['source','manual']
class LocalSelection(Input):
    text:str=Field(min_length=1,max_length=100000)
    timeMarkers:list[TimeMarker]=Field(default_factory=list,max_length=5000)
class CorrectionIn(Input):
    operationId:str=Field(min_length=1,max_length=128)
    reportRef:Reference
    sourceFingerprint:str=Field(min_length=1,max_length=80)
    expectedRevision:int=Field(ge=0)
    body:str=Field(min_length=1,max_length=100000)
    timeMarkers:list[TimeMarker]=Field(default_factory=list,max_length=5000)
    assetRef:Reference|None=None
    localSelection:LocalSelection|None=None
class TextRange(Input):
    start:int=Field(ge=0,strict=True)
    end:int=Field(gt=0,strict=True)
class CandidateIn(Input):
    operationId:str=Field(min_length=1,max_length=128)
    correctionId:int=Field(gt=0)
    goal:str=Field(min_length=1,max_length=2000)
    selectedRanges:list[TextRange]=Field(min_length=1,max_length=200)
    paragraphs:list[str]=Field(min_length=1,max_length=200)
    allowHistorical:bool=False
class ApplyIn(Input):
    operationId:str=Field(min_length=1,max_length=128)
    docId:int=Field(gt=0)
    expectedRev:int=Field(ge=1)
    parentVersionId:int=Field(gt=0)
    selectedParagraphs:list[int]=Field(min_length=1,max_length=200)
    allowHistorical:bool=False
    localVersion:str|None=None
@router.get('/report')
def report(project_id:int,reportId:int=Query(gt=0),reportVersion:str=Query(min_length=1),user:User=Depends(get_current_user)):
    with get_session() as s:return ok(service.read_report(s,user.id,project_id,reportId,reportVersion))
@router.get('/corrections')
def corrections(project_id:int,reportId:str,reportVersion:str,scope:Literal['cloud','local']='cloud',deviceRef:str='',user:User=Depends(get_current_user)):
    with get_session() as s:return ok(service.list_corrections(s,user.id,project_id,reportId,reportVersion,scope,deviceRef))
@router.post('/corrections')
def save(project_id:int,body:CorrectionIn,user:User=Depends(get_current_user)):
    with get_session() as s:return ok(service.save_correction(s,user.id,project_id,body.model_dump()))
@router.post('/candidates')
def candidate(project_id:int,body:CandidateIn,user:User=Depends(get_current_user)):
    with get_session() as s:return ok(service.create_candidate(s,user.id,project_id,body.model_dump()))
@router.get('/candidates/{candidate_id}')
def get_candidate(project_id:int,candidate_id:int,user:User=Depends(get_current_user)):
    with get_session() as s:return ok(service.get_candidate(s,user.id,project_id,candidate_id))
@router.post('/candidates/{candidate_id}/apply')
def apply(project_id:int,candidate_id:int,body:ApplyIn,user:User=Depends(get_current_user)):
    with get_session() as s:return ok(service.apply_candidate(s,user.id,project_id,candidate_id,body.model_dump()))

class AnalysisInputIn(Input):
    assetRef:Reference
class ReportLinkIn(Input):
    operationId:str=Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    expectedProjectRev:int=Field(ge=1)
    reportRef:Reference
@router.post('/input')
def input_asset(project_id:int,body:AnalysisInputIn,user:User=Depends(get_current_user)):
    from .analysis_input import resolve_input
    with get_session() as s:return ok(resolve_input(s,user.id,project_id,body.assetRef.model_dump()))
@router.post('/input/file')
def input_file(project_id:int,body:AnalysisInputIn,user:User=Depends(get_current_user)):
    import mimetypes
    from fastapi import Response
    from .analysis_input import read_input
    with get_session() as s:
        data,name,digest=read_input(s,user,project_id,body.assetRef.model_dump())
        return Response(data,media_type=mimetypes.guess_type(name)[0] or 'application/octet-stream',headers={'X-Content-SHA256':digest,'X-Media-Filename':name,'X-Content-Type-Options':'nosniff','Cache-Control':'private, no-store'})
@router.post('/reports')
def link_report(project_id:int,body:ReportLinkIn,user:User=Depends(get_current_user)):
    from .analysis_input import link_report
    with get_session() as s:return ok(link_report(s,user.id,project_id,body.model_dump()))
