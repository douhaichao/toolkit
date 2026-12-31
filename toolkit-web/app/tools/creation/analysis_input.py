"""Exact owned media handoff and append-only report association; never runs a model."""
from datetime import datetime
import hashlib
import re
from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from .models import CreationProject, CreationAsset, CreationOperation
from .references import Reference, identity, require_project, require_source
from .api import fingerprint, operation_query


def resolve_input(session, user_id, project_id, reference):
    reference = Reference.model_validate(reference).model_dump()
    project = require_project(session, user_id, project_id)
    if identity(reference) not in [identity(r) for r in project.references]:
        raise HTTPException(409, '所选素材版本不在当前作品中，请回作品重新选择')
    source = reference
    row = require_source(session, user_id, source)
    expected, name, kind = '', '', ''
    if isinstance(row, CreationAsset):
        expected, name, kind = row.fingerprint, row.name, row.kind
        source = Reference.model_validate(row.reference).model_dump()
        row = require_source(session, user_id, source)
    if source['storage_scope'] == 'local':
        if source['namespace'] not in {'local_media', 'local_output'} or kind not in {'', 'video'}:
            raise HTTPException(422, '请选择原设备上的视频素材')
    elif source['namespace'] == 'media_asset':
        if row.status != 'ready': raise HTTPException(409, '原视频素材尚不可读取')
        kind = 'video'
    elif source['namespace'] == 'dh_asset' and row.kind in {'actor', 'reference'}:
        kind = 'video'
    else:
        raise HTTPException(422, '该素材不能直接载入视频解析，请在原工具按下载权限保存视频后选择')
    return {'projectId':project.id,'projectRev':project.rev,'assetRef':reference,'sourceRef':source,'name':name or '所选视频','kind':kind,'fingerprint':expected}


def read_input(session, user, project_id, reference):
    resolved = resolve_input(session, user.id, project_id, reference)
    source = resolved['sourceRef']
    if source['storage_scope'] != 'cloud': raise HTTPException(409, '本机素材须在原设备重新定位')
    # Reuse the existing owned-storage verifier and exact-byte reader. Neither follows caller URLs.
    from .outputs import verify_cloud_output_source
    from .output_files import read_output_asset
    evidence = verify_cloud_output_source(session, user.id, source)
    if evidence['mediaKind'] != 'video': raise HTTPException(422, '解析输入必须为视频')
    if resolved['fingerprint'] and evidence['fingerprint'] != resolved['fingerprint']:
        raise HTTPException(409, '素材内容已改变，请登记新版本')
    data, filename = read_output_asset(session, user, {'reference':source, **evidence}, download=True)
    return data, filename, 'sha256:'+hashlib.sha256(data).hexdigest()


def link_report(session, user_id, project_id, body):
    report = Reference.model_validate(body['reportRef']).model_dump()
    payload_hash = fingerprint({'action':'analysis_report','projectId':project_id, **body, 'reportRef':report})
    def replay(operation):
        if operation.payload_hash != payload_hash: raise HTTPException(409, '操作标识已用于不同请求，请恢复原请求')
        require_project(session,user_id,project_id,allow_archived=True,current_read=True)
        return {'projectId':project_id,'reportRef':report,'linked':True}
    existing = session.exec(operation_query(user_id,body['operationId'])).first()
    if existing: return replay(existing)
    try:
        with session.begin_nested():
            project = require_project(session,user_id,project_id)
            if report['namespace'] not in {'video_insight','local_insight'}:
                raise HTTPException(422, '只能关联原视频解析报告')
            require_source(session,user_id,report)
            if report['namespace']=='local_insight' and not re.fullmatch(r'sha256:[a-f0-9]{64}',report['version']):
                raise HTTPException(422, '本机报告需要实际内容指纹')
            operation = CreationOperation(user_id=user_id,operation_id=body['operationId'],operation_key=fingerprint(body['operationId']),payload_hash=payload_hash,project_id=project_id)
            session.add(operation);session.flush()
            if identity(report) not in [identity(r) for r in project.references]:
                if project.rev!=body['expectedProjectRev']: raise HTTPException(409,'作品上下文已变化，请保留报告关联请求并核对最新作品')
                if len(project.references)>=100: raise HTTPException(422,'作品引用已满，请整理后再关联')
                result=session.execute(update(CreationProject).where(CreationProject.id==project_id,CreationProject.user_id==user_id,CreationProject.rev==body['expectedProjectRev']).values(references=[*project.references,report],rev=body['expectedProjectRev']+1,updated_at=datetime.utcnow()).execution_options(synchronize_session=False))
                if result.rowcount!=1: raise HTTPException(409,'作品上下文已变化，请保留报告关联请求并核对最新作品')
            session.flush()
        session.commit();session.expire_all()
    except IntegrityError:
        session.rollback()
        existing=session.exec(operation_query(user_id,body['operationId']).with_for_update(read=True)).first()
        if existing is None: raise
        return replay(existing)
    return {'projectId':project_id,'reportRef':report,'linked':True}
