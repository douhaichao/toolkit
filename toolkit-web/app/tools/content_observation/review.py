"""Explicit evidence revisions and same-transaction derivation through S01."""
import hashlib
from copy import deepcopy
from typing import Annotated
from pydantic import Field,StrictInt
from sqlalchemy import update
from sqlmodel import select
from fastapi import HTTPException
from app.tools.creation.references import Reference,require_project,identity,reference_view,validate_references
from .metrics import Contract,Operation
from .models import Review,ReviewRevision,Derivation
from .service import require_observation,revision_view,now,fingerprint

class Evidence(Contract):
    observationId: int = Field(ge=1)
    revision: int = Field(ge=1)

class Feedback(Contract):
    text: str = Field(min_length=1,max_length=4000)
    sourceLabel: str = Field(min_length=1,max_length=300)

class ReviewSave(Operation):
    expectedRev: int = Field(ge=0)
    body: str = Field(default='',max_length=12000)
    keep: str = Field(default='',max_length=4000)
    change: str = Field(default='',max_length=4000)
    evidence: list[Evidence] = Field(default_factory=list,max_length=100)
    feedback: list[Feedback] = Field(default_factory=list,max_length=50)

class ScriptSelection(Contract):
    docId: int = Field(ge=1)
    versionId: int = Field(ge=1)
    bodySha256: str = Field(pattern=r'^sha256:[a-f0-9]{64}$')

class Derive(Operation):
    reviewRevision: int = Field(ge=1)
    title: str = Field(min_length=1,max_length=200)
    goal: str = Field(default='',max_length=2000)
    references: list[Reference] = Field(default_factory=list,max_length=100)
    acknowledgeUnavailable: bool = False
    scriptVersion: ScriptSelection | None = None
    outputRevisionIds: list[Annotated[StrictInt,Field(ge=1)]] = Field(default_factory=list,max_length=50)

def get_review(session,user_id,project_id):
    return session.exec(select(Review).where(Review.user_id==user_id,Review.project_id==project_id)).first()

def get_review_revision(session,row,revision=None):
    record=session.exec(select(ReviewRevision).where(ReviewRevision.review_id==row.id,ReviewRevision.revision==(revision or row.revision))).first()
    if not record: raise HTTPException(404,'复盘修订不存在')
    return record.content

def evidence_view(session,user_id,project_id,evidence):
    result=[]
    for ref in evidence:
        row=require_observation(session,user_id,ref['observationId'])
        if row.project_id!=project_id: raise HTTPException(404,'观察不属于当前作品')
        result.append({**ref,'snapshot':revision_view(session,row,ref['revision']),'hasNewRevision':row.revision>ref['revision']})
    return result

def review_view(session,row,revision=None):
    content=get_review_revision(session,row,revision)
    return {**content,'evidence':evidence_view(session,row.user_id,row.project_id,content['evidence'])}

def save_review(session,user_id,project_id,body):
    evidence=[r.model_dump() for r in body.evidence]
    evidence_view(session,user_id,project_id,evidence)
    if len({(r['observationId'],r['revision']) for r in evidence})!=len(evidence): raise HTTPException(422,'复盘证据不能重复')
    row=get_review(session,user_id,project_id)
    current=row.revision if row else 0
    if current!=body.expectedRev: raise HTTPException(409,'复盘已更新，请保留草稿并重新载入')
    if row:
        result=session.execute(update(Review).where(Review.id==row.id,Review.revision==body.expectedRev).values(revision=current+1).execution_options(synchronize_session=False))
        if result.rowcount!=1: raise HTTPException(409,'复盘已更新，请保留草稿并重新载入')
    else:
        row=Review(user_id=user_id,project_id=project_id)
        session.add(row);session.flush()
    content={'id':row.id,'projectId':project_id,'revision':current+1,'body':body.body,'keep':body.keep,'change':body.change,'evidence':evidence,'feedback':[dict(**r.model_dump(),source='user_provided') for r in body.feedback],'createdAt':now()}
    session.add(ReviewRevision(review_id=row.id,revision=current+1,content=content));session.flush()
    return {**content,'evidence':evidence_view(session,user_id,project_id,evidence)}

def script_fingerprint(body):
    return 'sha256:'+hashlib.sha256(body.encode('utf-8')).hexdigest()


def derive_sources(session,user_id,project_id):
    from app.tools.script.models import ScriptDoc
    from app.tools.script.services.documents import doc_view
    from app.tools.creation.output_models import OutputRevision
    from app.tools.creation.outputs import output_view
    require_project(session,user_id,project_id,allow_archived=True)
    docs=session.exec(select(ScriptDoc).where(ScriptDoc.user_id==user_id,ScriptDoc.project_id==project_id).order_by(ScriptDoc.id.desc())).all()
    outputs=session.exec(select(OutputRevision).where(OutputRevision.user_id==user_id,OutputRevision.project_id==project_id).order_by(OutputRevision.id.desc())).all()
    return {'scripts':[doc_view(doc) for doc in docs],'outputs':[output_view(row) for row in outputs]}


def derive_script_versions(session,user_id,project_id,doc_id):
    from app.tools.script.models import ScriptDoc,ScriptVersion
    from app.tools.script.services.documents import version_view
    require_project(session,user_id,project_id,allow_archived=True)
    doc=session.get(ScriptDoc,doc_id)
    if not doc or doc.user_id!=user_id or doc.project_id!=project_id:raise HTTPException(404,'脚本文档不属于源作品')
    rows=session.exec(select(ScriptVersion).where(ScriptVersion.doc_id==doc_id,ScriptVersion.user_id==user_id).order_by(ScriptVersion.id.desc())).all()
    return {'rows':[{**version_view(doc,row),'bodySha256':script_fingerprint(row.body)} for row in rows]}


def derive_preview(session,user_id,project_id,body):
    project=require_project(session,user_id,project_id)
    row=get_review(session,user_id,project_id)
    if not row: raise HTTPException(404,'请先保存复盘')
    if row.revision!=body.reviewRevision: raise HTTPException(409,'复盘版本已变化，请重新预览')
    review=get_review_revision(session,row)
    evidence=evidence_view(session,user_id,project_id,review['evidence'])
    refs=[r.model_dump() for r in body.references]
    source_keys={identity(ref) for ref in project.references}
    if any(identity(ref) not in source_keys for ref in refs): raise HTTPException(422,'只能带入源作品中明确选定的资源引用')
    if len({identity(ref) for ref in refs})!=len(refs):raise HTTPException(422,'选定资源不能重复')
    selected_script=None
    if body.scriptVersion:
        from app.tools.script.services.documents import get_version
        from app.tools.script.models import ScriptDoc
        selection=body.scriptVersion
        version=get_version(session,user_id,selection.docId,selection.versionId,project_id=project_id)
        actual_hash=script_fingerprint(version['body'])
        if actual_hash!=selection.bodySha256:raise HTTPException(409,'选定脚本正文已变化，请重新查看版本再预览')
        doc=session.get(ScriptDoc,selection.docId)
        selected_script={'docId':selection.docId,'versionId':selection.versionId,'bodySha256':actual_hash,'body':version['body'],'title':doc.title,'archived':bool(doc.archived_at)}
    if len(set(body.outputRevisionIds))!=len(body.outputRevisionIds) or any(value<1 for value in body.outputRevisionIds):raise HTTPException(422,'产物版本标识必须有效且不能重复')
    outputs=[]
    if body.outputRevisionIds:
        from app.tools.creation.outputs import require_output,output_view
        for output_id in body.outputRevisionIds:
            output=require_output(session,user_id,project_id,output_id)
            view=output_view(output)
            actual_refs=output.snapshot.get('outputAssetRefs') or [item['reference'] for item in output.snapshot.get('assets',[])]
            if not actual_refs:raise HTTPException(422,'选定产物版本没有真实产物引用')
            refs.extend(Reference.model_validate(ref).model_dump() for ref in actual_refs)
            outputs.append(view)
    refs=list({identity(ref):ref for ref in refs}.values())
    validate_references(session,user_id,refs)
    views=[reference_view(session,user_id,r) for r in refs]
    warnings=[]
    for view in views:
        if view['availability']!='available': warnings.append(f"资源 {view['id']} 需在原设备重新核对，保留引用不表示可立即使用")
    return {'sourceProjectId':project_id,'reviewRevision':body.reviewRevision,'title':body.title,'goal':body.goal,'references':views,'evidence':evidence,'review':{'body':review['body'],'keep':review['keep'],'change':review['change'],'feedback':deepcopy(review['feedback'])},'scriptVersion':selected_script,'outputs':outputs,'warnings':warnings}


def derive_project(session,user_id,project_id,body):
    preview=derive_preview(session,user_id,project_id,body)
    if preview['warnings'] and not body.acknowledgeUnavailable: raise HTTPException(422,'请排除不可立即使用的资源，或明确确认保留为参考')
    row=get_review(session,user_id,project_id)
    result=session.execute(update(Review).where(Review.id==row.id,Review.revision==body.reviewRevision).values(revision=body.reviewRevision).execution_options(synchronize_session=False))
    if result.rowcount!=1: raise HTTPException(409,'复盘已变化，请重新预览')
    from app.tools.creation.api import create_project_in_session,ProjectCreate
    refs=[Reference.model_validate({key:value for key,value in ref.items() if key in Reference.model_fields}) for ref in preview['references']]
    creation_body=ProjectCreate(operation_id='co_'+fingerprint(body.operationId),title=body.title,goal=body.goal,references=refs)
    project=create_project_in_session(session,user_id,creation_body)
    if not isinstance(project,dict):
        from app.tools.creation.api import project_view
        project=project_view(session,project)
    selected_sources={'review':preview['review'],'outputs':preview['outputs'],'script':None}
    if preview['scriptVersion']:
        from app.tools.script.services.documents import create_document_in_session
        source=preview['scriptVersion']
        copied=create_document_in_session(session,user_id,project_id=project['id'],title=source['title'],body=source['body'],operation_id='co_script_'+fingerprint(body.operationId),operation='review_inherit',action='review_inherit',request_payload={'sourceProjectId':project_id,'sourceDocId':source['docId'],'sourceVersionId':source['versionId'],'bodySha256':source['bodySha256'],'projectId':project['id']})
        selected_sources['script']={'source':{key:source[key] for key in ('docId','versionId','bodySha256','title','archived')},'target':{'docId':copied['docId'],'versionId':copied['versionId']}}
    evidence=[{'observationId':r['observationId'],'revision':r['revision']} for r in preview['evidence']]
    session.add(Derivation(user_id=user_id,operation_key=fingerprint(body.operationId),source_project_id=project_id,review_revision=body.reviewRevision,project_id=project['id'],evidence=evidence,selected_sources=selected_sources));session.flush()
    return {'project':project,'derivedFromProjectId':project_id,'reviewRevision':body.reviewRevision,'evidence':evidence,'selectedSources':selected_sources}


def derivation_origin(session,user_id,project_id):
    require_project(session,user_id,project_id,allow_archived=True)
    row=session.exec(select(Derivation).where(Derivation.user_id==user_id,Derivation.project_id==project_id)).first()
    if not row:return None
    require_project(session,user_id,row.source_project_id,allow_archived=True)
    return {'derivedFromProjectId':row.source_project_id,'reviewRevision':row.review_revision,'evidence':row.evidence,'selectedSources':row.selected_sources}



def derive_payload(body):
    value=body.model_dump(exclude={'operationId'})
    # Empty optional fields remain semantically the original S08 contract, so
    # already-saved operations can still be recovered after this additive upgrade.
    if value.get('scriptVersion') is None:value.pop('scriptVersion',None)
    if not value.get('outputRevisionIds'):value.pop('outputRevisionIds',None)
    return value
