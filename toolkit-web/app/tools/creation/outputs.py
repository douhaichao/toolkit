"""Immutable, owner-scoped output evidence; no generation or media I/O."""
import hashlib
import json
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from .models import CreationAsset
from .references import Reference, require_project, require_source, identity, reference_view
from .output_models import OutputRevision, GenerationAttempt
from app.tools.script.services.documents import get_version


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class ScriptSelection(Strict):
    docId: int = Field(gt=0)
    versionId: int = Field(gt=0)


class SafeParameters(Strict):
    mode: Literal['official','byok','local','static'] = 'static'
    provider: str = Field(default='',max_length=60,pattern=r'^[a-zA-Z0-9_-]*$')
    model: str = Field(default='',max_length=100,pattern=r'^[a-zA-Z0-9_.:-]*$')
    width: int | None = Field(default=None,gt=0,le=32768)
    height: int | None = Field(default=None,gt=0,le=32768)
    duration: float | None = Field(default=None,gt=0,le=86400)
    fps: float | None = Field(default=None,gt=0,le=240)
    aspectRatio: str = Field(default='',pattern=r'^(|[0-9]{1,3}:[0-9]{1,3})$')
    toolInputFingerprint: str = Field(default='',pattern=r'^(|[0-9a-f]{64})$')


class OutputAsset(Strict):
    reference: Reference
    fingerprint: str = Field(pattern=r'^sha256:[0-9a-f]{64}$')
    mediaKind: Literal['video','image','audio']


class OutputCreate(Strict):
    operationId: str = Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    mediaKind: Literal['video','image','image_set','audio']
    productionKind: Literal['generated','static']
    scriptVersion: ScriptSelection | None = None
    assetRefs: list[Reference] = Field(default_factory=list,max_length=100)
    outputAssets: list[OutputAsset] = Field(min_length=1,max_length=100)
    taskRef: Reference | None = None
    attemptId: int | None = Field(default=None,gt=0)
    completion: Literal['complete','partial'] = 'complete'
    parameters: SafeParameters = Field(default_factory=SafeParameters)

    @model_validator(mode='after')
    def output_shape(self):
        expected = 'image' if self.mediaKind=='image_set' else self.mediaKind
        if any(a.mediaKind!=expected for a in self.outputAssets):
            raise ValueError('产物媒体类型与实际文件不一致')
        if self.mediaKind!='image_set' and len(self.outputAssets)!=1:
            raise ValueError('单文件产物只能包含一个实际输出')
        if self.productionKind=='static' and (self.taskRef or self.attemptId):
            raise ValueError('静态排版不登记供应商任务或收费尝试')
        if self.productionKind=='generated' and not self.taskRef:
            raise ValueError('生成产物必须关联实际任务')
        return self


def hash_value(value):
    # JSON clients encode integral floats as integers; priced inputs must hash alike.
    def canonical(item):
        if isinstance(item,float) and item.is_integer(): return int(item)
        if isinstance(item,dict): return {key:canonical(v) for key,v in item.items()}
        if isinstance(item,list): return [canonical(v) for v in item]
        return item
    return hashlib.sha256(json.dumps(canonical(value),sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def immutable_record(session, model, user_id, project_id, operation_id, payload, build):
    """Common intent reservation: one immutable row, caller owns commit."""
    key=hash_value(operation_id)
    digest=hash_value({'projectId':project_id,**payload})
    query=select(model).where(model.user_id==user_id,model.operation_key==key)
    def replay(row):
        if row.project_id!=project_id or row.payload_hash!=digest:
            raise HTTPException(409,'操作标识已用于不同内容，请保留原意图或明确新建版本')
        return row
    existing=session.exec(query).first()
    if existing: return replay(existing)
    try:
        with session.begin_nested():
            row=model(user_id=user_id,project_id=project_id,operation_key=key,payload_hash=digest,**build())
            session.add(row); session.flush()
        return row
    except IntegrityError:
        existing=session.exec(query.with_for_update(read=True)).first()
        if existing is None: raise
        return replay(existing)


def validate_inputs(session,user_id,project_id,script_version,refs):
    require_project(session,user_id,project_id)
    if script_version:
        get_version(session,user_id,script_version.docId,script_version.versionId,project_id=project_id)
    values=[r.model_dump() if isinstance(r,Reference) else r for r in refs]
    if len({identity(r) for r in values})!=len(values):
        raise HTTPException(422,'重复的输入素材')
    for r in values: require_source(session,user_id,r)
    return values


def verify_output_assets(session,user_id,assets,cloud_verifier=None):
    """Local hashes are reported evidence; cloud verification is a server adapter."""
    verified=[]
    for item in assets:
        value=item.model_dump()
        ref=value['reference']
        current=reference_view(session,user_id,ref)
        value['reference']={key:current[key] for key in Reference.model_fields}
        source=require_source(session,user_id,ref)
        underlying=source.reference if isinstance(source,CreationAsset) else ref
        underlying_view=reference_view(session,user_id,underlying)
        underlying={key:underlying_view[key] for key in Reference.model_fields}
        if ref['namespace']=='creation_asset' and source.fingerprint!=item.fingerprint:
            raise HTTPException(409,'素材内容指纹与目录版本不一致')
        if underlying['storage_scope']=='local':
            if underlying['namespace'] not in {'local_output','local_generation'}:
                raise HTTPException(422,'实际输出必须来自产物记录，不能用来源素材代替')
            value.update(trust='local_reported',sourceReference=underlying)
        else:
            verifier=cloud_verifier or verify_cloud_output_source
            evidence=verifier(session,user_id,ref)
            if not evidence or evidence.get('fingerprint')!=item.fingerprint or evidence.get('mediaKind')!=item.mediaKind or not evidence.get('provenance'):
                raise HTTPException(409,'实际云端产物与提供的指纹或类型不一致')
            value.update(trust='verified_bytes',sourceReference=underlying,verificationSource=evidence['provenance'])
            if evidence.get('mediaFacts'): value['mediaFacts']=evidence['mediaFacts']
        verified.append(value)
    if len({identity(a['reference']) for a in verified})!=len(verified):
        raise HTTPException(422,'重复的实际输出文件')
    return verified


def require_output(session,user_id,project_id,output_id):
    require_project(session,user_id,project_id)
    row=session.get(OutputRevision,output_id)
    if row is None or row.user_id!=user_id or row.project_id!=project_id:
        raise HTTPException(404,'产物版本不存在')
    return row


def output_view(row,session=None):
    view={**row.snapshot,'outputRevisionId':row.id,'projectId':row.project_id,'createdAt':row.created_at.isoformat()}
    if session is not None:
        from app.tools.script.models import ScriptDoc
        selected=row.snapshot.get('scriptVersion')
        doc=session.get(ScriptDoc,selected['docId']) if selected else None
        view['dependencies']={'newScriptVersionAvailable':bool(doc and doc.user_id==row.user_id and doc.current_version_id!=selected['versionId']),
                              'sources':[reference_view(session,row.user_id,ref) for ref in row.snapshot['assetRefs']]}
    return view


def create_output_in_session(session,user_id,project_id,body:OutputCreate,*,cloud_verifier=None):
    require_project(session,user_id,project_id)
    payload=body.model_dump(exclude={'operationId'})
    def build():
        refs=validate_inputs(session,user_id,project_id,body.scriptVersion,body.assetRefs)
        assets=verify_output_assets(session,user_id,body.outputAssets,cloud_verifier)
        if {identity(r) for r in refs}&{identity(a['reference']) for a in assets}:
            raise HTTPException(422,'来源素材不能同时冒充实际输出')
        if body.taskRef:
            task=body.taskRef.model_dump()
            if task['namespace'] not in {'gen_history','local_generation'}:
                raise HTTPException(422,'任务引用必须来自实际生成记录')
            source_task=require_source(session,user_id,task)
            if source_task is not None and body.completion=='complete' and getattr(source_task,'status','') not in ('success','succeeded','done'):
                raise HTTPException(409,'原任务尚未确认完整产物，不能登记为已完成')
        frozen_input={'scriptVersion':payload['scriptVersion'],'assetRefs':refs,'parameters':payload['parameters']}
        if body.attemptId:
            attempt=session.get(GenerationAttempt,body.attemptId)
            if not attempt or attempt.user_id!=user_id or attempt.project_id!=project_id:
                raise HTTPException(404,'生成尝试不存在')
            if attempt.snapshot['input']!=frozen_input or not attempt.task_ref or identity(attempt.task_ref)!=identity(body.taskRef.model_dump()):
                raise HTTPException(409,'产物输入或任务与原执行尝试不一致')
            # Saving already completed bytes must not settle or complete an unresolved
            # later step. Exact input/task matching and byte verification still apply.
            if body.completion == 'complete' and attempt.state != 'succeeded':
                raise HTTPException(409,'原尝试尚未确认完整产物，不能将部分结果升级为完整产物')
            partial_while_pending = body.completion == 'partial' and attempt.state in ('unknown', 'running')
            if attempt.state not in ('succeeded','partial') and not partial_while_pending:
                raise HTTPException(409,'尚未核实实际产物的生成尝试')
        source_assets=[]
        for ref in refs:
            source=require_source(session,user_id,ref)
            source_view=reference_view(session,user_id,ref)
            source_assets.append({'reference':ref,'sourceReference':source_view.get('source_reference',ref),
                                  'fingerprint':getattr(source,'fingerprint',None),
                                  'trust':source_view['trust']})
        snapshot={k:v for k,v in payload.items() if k!='outputAssets'}
        snapshot['sourceAssets']=source_assets
        snapshot.update(assetRefs=refs,assets=assets,outputAssetRefs=[a['reference'] for a in assets],inputFingerprint=hash_value(frozen_input))
        return {'snapshot':snapshot}
    row=immutable_record(session,OutputRevision,user_id,project_id,body.operationId,payload,build)
    return output_view(row,session)


def verify_cloud_output_source(session,user_id,ref):
    """Hash existing owned storage, never a caller/source-row URL.

    MediaAsset and DhAsset already grant their owner read/preview access in the
    original tools. Gated editor renders and arbitrary GenHistory URLs are not
    included: those need their original download endpoint and entitlement checks.
    """
    import re
    from .media_facts import inspect_bytes, inspect_path
    from pathlib import Path
    from app.core.config import settings
    from app.core import public_store
    row=require_source(session,user_id,ref)
    if isinstance(row,CreationAsset):
        return verify_cloud_output_source(session,user_id,row.reference)
    try:
        if ref['namespace']=='creation_template_asset':
            if getattr(row,'role',None)!='output':
                raise HTTPException(422,'模板输入图不能冒充渲染输出')
            from app.tools.creation_templates.assets import read_template_asset_bytes
            data=read_template_asset_bytes(session,user_id,int(ref['id']))
            if not data: raise HTTPException(409,'模板渲染输出为空')
            return {'fingerprint':'sha256:'+hashlib.sha256(data).hexdigest(),'mediaKind':'image','provenance':'creation_templates_bytes','mediaFacts':inspect_bytes(data,'image',extension='png')}
        if ref['namespace']=='media_asset':
            if row.status!='ready': raise HTTPException(409,'原视频素材不可读取')
            root=Path(settings.media_dir).resolve()
            path=(root/row.stored_name).resolve()
            if not row.stored_name or not path.is_relative_to(root) or path==root or not path.is_file():
                raise HTTPException(409,'原视频文件缺失或存储位置无效')
            from app.tools.video_rewrite.storage import ALLOWED_EXT
            if path.suffix.lower() not in ALLOWED_EXT: raise HTTPException(409,'原工具不支持该视频类型')
            before=path.stat(); digest=hashlib.sha256()
            with path.open('rb') as stream:
                while chunk:=stream.read(1024*1024): digest.update(chunk)
            after=path.stat()
            if before.st_size<=0 or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
                raise HTTPException(409,'读取期间文件变化或为空，请在原工具重新核验')
            facts=inspect_path(path,'video','sha256:'+digest.hexdigest(),after.st_size)
            latest=path.stat()
            if (after.st_size,after.st_mtime_ns)!=(latest.st_size,latest.st_mtime_ns): raise HTTPException(409,'媒体探测期间文件变化，请重新核验')
            return {'fingerprint':'sha256:'+digest.hexdigest(),'mediaKind':'video','provenance':'owned-media-storage-sha256','mediaFacts':facts}
        if ref['namespace']=='dh_asset':
            allowed={'portrait':('image',{'png','jpg','jpeg','webp'}),'product':('image',{'png','jpg','jpeg','webp'}),
                     'audio':('audio',{'mp3','wav','m4a','aac','flac','ogg'}),
                     'actor':('video',{'mp4','mov','webm','m4v'}),'reference':('video',{'mp4','mov','webm','m4v'})}
            spec=allowed.get(row.kind)
            match=re.fullmatch(r'xiats/dh/'+str(user_id)+'/'+str(row.id)+r'\.([a-z0-9]+)',row.oss_path or '')
            if not spec or not match or match.group(1) not in spec[1]:
                raise HTTPException(409,'原数字人素材的存储标识或类型无效')
            if public_store._use_mount():
                root=public_store._root().resolve(); path=(root/row.oss_path).resolve()
                if not path.is_relative_to(root): raise HTTPException(409,'素材存储位置无效')
            data=public_store.read_rel(row.oss_path)
            if not data: raise HTTPException(409,'原数字人素材为空')
            return {'fingerprint':'sha256:'+hashlib.sha256(data).hexdigest(),'mediaKind':spec[0],'provenance':'owned-dh-object-sha256','mediaFacts':inspect_bytes(data,spec[0],extension=match.group(1))}
    except HTTPException: raise
    except Exception:
        raise HTTPException(409,'原工具存储暂不可读取，请核实原版本后重试') from None
    raise HTTPException(409,'此来源须先通过原工具下载门禁保存到本人素材库，不能直接核验任意生成URL')
