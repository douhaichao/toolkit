"""Owner checks, immutable snapshots and transactional idempotency."""
from datetime import datetime, timezone
import hashlib
import json
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from app.tools.creation.references import require_project, identity
from .models import Observation, ObservationRevision, ObservationOperation
from .metrics import Snapshot, canonical_work

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,default=str).encode()).hexdigest()

def now(): return datetime.now(timezone.utc).isoformat()

def operation_query(user_id,operation_id):
    return select(ObservationOperation).where(ObservationOperation.user_id==user_id,ObservationOperation.operation_key==fingerprint(operation_id))

def replay(row,payload_hash):
    if row.payload_hash!=payload_hash: raise HTTPException(409,'operationId 已用于不同请求，请保留原请求恢复结果')
    return row.result

def transact(session,user_id,project_id,operation_id,kind,payload,action):
    require_project(session,user_id,project_id,allow_archived=True)
    payload_hash=fingerprint({'kind':kind,'projectId':project_id,'payload':payload})
    existing=session.exec(operation_query(user_id,operation_id)).first()
    if existing: return replay(existing,payload_hash)
    require_project(session,user_id,project_id,current_read=True)
    try:
        operation=ObservationOperation(user_id=user_id,project_id=project_id,operation_id=operation_id,operation_key=fingerprint(operation_id),payload_hash=payload_hash,kind=kind)
        session.add(operation);session.flush()
        result=jsonable_encoder(action(operation))
        operation.result=result
        session.add(operation);session.commit()
        return result
    except IntegrityError:
        session.rollback()
        existing=session.exec(operation_query(user_id,operation_id)).first()
        if existing: return replay(existing,payload_hash)
        raise HTTPException(409,'记录同时发生变化，请保留草稿并重新载入')

def validate_relations(session,user_id,project_id,snapshot):
    # These links may only be accepted through server-owned domain readers.
    # A local receipt, arbitrary ID or client verification claim is not authority.
    receipt=snapshot.get('receiptRef')
    if receipt is not None:
        if receipt['namespace']!='local_receipt' or receipt['storage_scope']!='local':
            raise HTTPException(422,'只接受当前作品已登记的本机发布记录描述引用')
        project=require_project(session,user_id,project_id)
        if identity(receipt) not in {identity(ref) for ref in project.references}:
            raise HTTPException(404,'本机发布记录未关联当前作品或设备版本不一致')
    if snapshot.get('outputRevisionId') is not None:
        from app.tools.creation.outputs import require_output
        require_output(session,user_id,project_id,snapshot['outputRevisionId'])

def validate_snapshot(session,user_id,project_id,payload):
    try: snapshot=Snapshot.model_validate(payload).model_dump()
    except ValidationError as exc: raise HTTPException(422,str(exc))
    validate_relations(session,user_id,project_id,snapshot)
    return snapshot

def snapshot_key(user_id,project_id,snapshot):
    fields=('platform','subjectScope','subjectRef','metricKey','definitionVersion','unit','statisticKind','observedAt','windowStart','windowEnd')
    return fingerprint([user_id,project_id,*[snapshot[k] for k in fields]])

def require_observation(session,user_id,observation_id):
    row=session.get(Observation,observation_id)
    if row is None or row.user_id!=user_id: raise HTTPException(404,'观察不存在')
    require_project(session,user_id,row.project_id,allow_archived=True)
    return row

def revision_view(session,row,revision=None):
    version=session.exec(select(ObservationRevision).where(ObservationRevision.observation_id==row.id,ObservationRevision.revision==(revision or row.revision))).first()
    if version is None: raise HTTPException(404,'观察修订不存在')
    return version.snapshot

def duplicate_status(existing,snapshot):
    # Channels, filenames and labels cannot create another logical snapshot.
    if any(existing.get(k)!=snapshot.get(k) for k in ('valueState','value','outputRevisionId','receiptRef')):
        return 'conflict'
    return 'duplicate'

def classify_snapshot(session,user_id,project_id,snapshot):
    row=session.exec(select(Observation).where(Observation.user_id==user_id,Observation.snapshot_key==snapshot_key(user_id,project_id,snapshot))).first()
    if row is None: return 'valid',None
    return duplicate_status(revision_view(session,row),snapshot),row

def put_snapshot(session,user_id,project_id,snapshot,source,operation_id):
    status,row=classify_snapshot(session,user_id,project_id,snapshot)
    if status=='conflict': raise HTTPException(409,'同一快照的数值或关联冲突，请显式纠正并注明原因')
    if row: return revision_view(session,row),'duplicate'
    row=Observation(user_id=user_id,project_id=project_id,snapshot_key=snapshot_key(user_id,project_id,snapshot))
    session.add(row);session.flush()
    _,content_id=canonical_work(snapshot['platform'],snapshot['canonicalUrl'])
    view={**snapshot,'id':row.id,'projectId':project_id,'revision':1,'platformContentId':content_id,'authorStatus':'unverified','ownerPlatformUid':None,'source':source,'trust':'user_reported','receiptTrust':'local_reported' if snapshot.get('receiptRef') else None,'createdAt':now(),'recordedBy':user_id,'logicalSnapshotKey':row.snapshot_key,'operationId':operation_id,'supersedesRevision':None,'correctionReason':'','archived':False}
    session.add(ObservationRevision(observation_id=row.id,revision=1,snapshot=view));session.flush()
    return view,'created'

def correct_snapshot(session,user_id,row,body):
    current=revision_view(session,row)
    if row.revision!=body.expectedRev: raise HTTPException(409,'观察已更新，请保留草稿并重新载入')
    changes=body.model_dump(exclude_unset=True,exclude={'operationId','expectedRev','correctionReason'})
    if any(changes.get(k) is None for k in ('valueState','note','archived') if k in changes): raise HTTPException(422,'状态、备注和归档不能为 null')
    snapshot={k:current[k] for k in Snapshot.model_fields}
    snapshot.update({k:v for k,v in changes.items() if k in Snapshot.model_fields})
    snapshot=validate_snapshot(session,user_id,row.project_id,snapshot)
    result=session.execute(update(Observation).where(Observation.id==row.id,Observation.revision==body.expectedRev).values(revision=body.expectedRev+1,archived=changes.get('archived',row.archived)).execution_options(synchronize_session=False))
    if result.rowcount!=1: raise HTTPException(409,'观察已更新，请保留草稿并重新载入')
    view={**current,**snapshot,'receiptTrust':'local_reported' if snapshot.get('receiptRef') else None,'revision':body.expectedRev+1,'createdAt':now(),'operationId':body.operationId,'supersedesRevision':body.expectedRev,'correctionReason':body.correctionReason,'archived':changes.get('archived',row.archived)}
    session.add(ObservationRevision(observation_id=row.id,revision=view['revision'],snapshot=view));session.flush()
    return view
