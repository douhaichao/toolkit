"""Transactional drafts with owner-scoped replay. Caller owns commit."""
from copy import deepcopy
from datetime import datetime
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from app.tools.creation.output_models import OutputRevision
from app.tools.creation.outputs import hash_value,require_output,OutputCreate,create_output_in_session
from app.tools.creation.references import require_project
from app.tools.creation.delivery import require_package,DeliveryCreate,create_delivery_in_session
from app.tools.script.services.documents import get_version
from app.tools.script.models import ScriptDoc
from .models import ContentVariant,VariantOperation
from .contracts import Source
from .sync import compare,merge,grouped
from .validation import checked_fields,resources,validate
from .rules import rules_for,production_capabilities


def require_variant(session,user_id,project_id,variant_id,*,editing=False,expected_rev=None):
    require_project(session,user_id,project_id)
    query=select(ContentVariant).where(ContentVariant.id==variant_id,ContentVariant.user_id==user_id,ContentVariant.project_id==project_id)
    if editing:query=query.with_for_update()
    row=session.exec(query.execution_options(populate_existing=True)).first()
    if not row:raise HTTPException(404,'平台变体不存在')
    if expected_rev is not None and row.draft_rev!=expected_rev:raise HTTPException(409,{'code':'stale_variant','message':'草稿已更新，请保留本机编辑并重新载入比较'})
    return row


def operation(session,user_id,project_id,body,action,build):
    require_project(session,user_id,project_id)
    payload=body.model_dump();key=hash_value(payload.pop('operationId'));digest=hash_value({'projectId':project_id,'action':action,'payload':payload})
    query=select(VariantOperation).where(VariantOperation.user_id==user_id,VariantOperation.operation_key==key)
    def replay(row):
        if row.project_id!=project_id or row.payload_hash!=digest:raise HTTPException(409,'操作标识已经用于其他变体内容')
        return deepcopy(row.snapshot)
    previous=session.exec(query).first()
    if previous:return replay(previous)
    # Reserve the unique key before touching a draft; a concurrent identical
    # request waits on this row and then reads its committed response.
    try:
        with session.begin_nested():
            record=VariantOperation(user_id=user_id,project_id=project_id,operation_key=key,payload_hash=digest,snapshot={})
            session.add(record);session.flush()
            result=build()
            record.snapshot=deepcopy(result);session.add(record);session.flush()
        return result
    except IntegrityError:
        previous=session.exec(query.with_for_update(read=True)).first()
        if previous:return replay(previous)
        raise


def source_snapshot(session,user_id,project_id,kind,source):
    selected=source.model_dump() if isinstance(source,Source) else Source.model_validate(source).model_dump()
    output=require_output(session,user_id,project_id,selected['outputRevisionId'])
    selected['scriptVersion']=selected['scriptVersion'] or output.snapshot.get('scriptVersion')
    text=''
    if selected['scriptVersion']:
        sv=selected['scriptVersion'];text=get_version(session,user_id,sv['docId'],sv['versionId'],project_id=project_id)['body']
    fields={'outputRevisionId':output.id,'title':next((line.strip() for line in text.splitlines() if line.strip()),''),
            'body':text,'tags':[],'coverRef':None,'coverOutputRevisionId':None,'imageOrder':deepcopy(output.snapshot['outputAssetRefs'])}
    if selected['packageRevisionId']:
        package=require_package(session,user_id,project_id,selected['packageRevisionId'])
        if package.output_revision_id!=output.id:raise HTTPException(422,'文案包与选定输出版本不一致')
        fields.update({k:deepcopy(package.snapshot[k]) for k in ('title','body','tags','coverRef')})
        fields['coverOutputRevisionId']=package.snapshot.get('coverOutputRevisionId') or (output.id if fields['coverRef'] else None)
    fields=checked_fields(session,user_id,project_id,kind,fields)
    current=resources(session,user_id,project_id,fields)
    if any(r['issue'] or r['availability'] not in ('available','device_required') for r in current):raise HTTPException(409,'选定来源文件不可用，请修复后再创建或同步')
    return selected,fields


def view(session,row):
    rule=rules_for(row.platform);selected=row.source.get('scriptVersion');doc=session.get(ScriptDoc,selected['docId']) if selected else None
    status='unchecked' if not row.validation else 'needs_review' if row.validation['ruleVersion']!=rule['version'] else row.validation['status']
    newest=session.exec(select(OutputRevision.id).where(OutputRevision.user_id==row.user_id,OutputRevision.project_id==row.project_id).order_by(OutputRevision.id.desc()).limit(1)).first()
    before,current=grouped(row.baseline),grouped(row.fields)
    return {'variantId':row.id,'projectId':row.project_id,'platform':row.platform,'contentKind':row.content_kind,'draftRev':row.draft_rev,
            'source':deepcopy(row.source),'baseline':deepcopy(row.baseline),'fields':deepcopy(row.fields),'sourceHistory':deepcopy(row.source_history),
            'overriddenFields':[key for key in before if before[key]!=current[key]],'validation':deepcopy(row.validation),'validationStatus':status,'validationHistory':deepcopy(row.validation_history),
            'currentRuleVersion':rule['version'],'packageRevisionId':row.package_revision_id,'archivedAt':row.archived_at.isoformat() if row.archived_at else None,
            'dependencies':{'newOutputRevisionAvailable':bool(newest and newest>row.fields['outputRevisionId']),'latestOutputRevisionId':newest,'newScriptVersionAvailable':bool(doc and doc.user_id==row.user_id and doc.current_version_id!=selected['versionId']),
                            'resources':resources(session,row.user_id,row.project_id,row.fields)},'capabilities':production_capabilities(row.content_kind)}


def create_variant(session,user_id,project_id,body):
    def build():
        source,fields=source_snapshot(session,user_id,project_id,body.contentKind,body.source)
        row=ContentVariant(user_id=user_id,project_id=project_id,platform=body.platform,content_kind=body.contentKind,source=source,baseline=fields,fields=deepcopy(fields))
        session.add(row);session.flush();return view(session,row)
    return operation(session,user_id,project_id,body,'create',build)


def mutate(session,user_id,project_id,variant_id,body,action,apply,*,allow_archived=False):
    def build():
        row=require_variant(session,user_id,project_id,variant_id,editing=True,expected_rev=body.expectedRev)
        if row.archived_at and not allow_archived:raise HTTPException(409,'变体已归档，请先恢复')
        row.draft_rev+=1;row.updated_at=datetime.utcnow()
        previous_validation=deepcopy(row.validation)
        result=apply(row)
        if previous_validation and previous_validation!=row.validation:row.validation_history=[*row.validation_history,previous_validation]
        session.add(row);session.flush()
        return result(row) if callable(result) else view(session,row)
    return operation(session,user_id,project_id,body,f'{action}:{variant_id}',build)


def save_variant(session,user_id,project_id,variant_id,body):
    def apply(row):
        row.fields=checked_fields(session,user_id,project_id,row.content_kind,body.fields.model_dump());row.validation=None
    return mutate(session,user_id,project_id,variant_id,body,'save',apply)


def sync_preview(session,user_id,project_id,variant_id,body):
    row=require_variant(session,user_id,project_id,variant_id)
    source,fields=source_snapshot(session,user_id,project_id,row.content_kind,body.source)
    return {'draftRev':row.draft_rev,'source':source,'sourceFingerprint':hash_value({'source':source,'fields':fields}),
            'fields':compare(row.baseline,row.fields,fields)}


def sync_variant(session,user_id,project_id,variant_id,body):
    def apply(row):
        source,incoming=source_snapshot(session,user_id,project_id,row.content_kind,body.source)
        if hash_value({'source':source,'fields':incoming})!=body.sourceFingerprint:raise HTTPException(409,'来源选择已变化，请重新查看同步预览')
        fields=merge(compare(row.baseline,row.fields,incoming),body.choices)
        row.fields=checked_fields(session,user_id,project_id,row.content_kind,fields)
        row.source_history=[*row.source_history,{'source':row.source,'baseline':row.baseline,'draftRev':row.draft_rev-1}]
        row.source=source;row.baseline=incoming;row.validation=None
    return mutate(session,user_id,project_id,variant_id,body,'sync',apply)


def validate_variant(session,user_id,project_id,variant_id,body):
    def apply(row):row.validation=validate(session,user_id,project_id,row)
    return mutate(session,user_id,project_id,variant_id,body,'validate',apply)


def archive_variant(session,user_id,project_id,variant_id,body):
    def apply(row):row.archived_at=datetime.utcnow() if body.archived else None;row.validation=None
    return mutate(session,user_id,project_id,variant_id,body,'archive',apply,allow_archived=True)


def deliver_variant(session,user_id,project_id,variant_id,body):
    def apply(row):
        saved=row.validation;fresh=validate(session,user_id,project_id,row)
        if not saved or saved['inputFingerprint']!=body.validationFingerprint or fresh['inputFingerprint']!=body.validationFingerprint or saved['ruleVersion']!=fresh['ruleVersion']:
            raise HTTPException(409,{'code':'stale_validation','message':'草稿或规则变化，请重新检查当前预览'})
        if fresh['status']=='blocked':raise HTTPException(409,'存在必需资源或平台硬限制问题，不能创建交付')
        if fresh['status']!='passed' and not body.acknowledgeUnknownRules:raise HTTPException(409,'规则或本机字节仍待核验，请明确确认导出后继续在原工具及平台复核')
        fields=row.fields;original=require_output(session,user_id,project_id,fields['outputRevisionId']);output_id=original.id
        if fields['imageOrder']!=original.snapshot['outputAssetRefs']:
            snapshot=original.snapshot
            assets=[next(a for a in snapshot['assets'] if a['reference']==ref) for ref in fields['imageOrder']]
            payload={key:snapshot[key] for key in ('mediaKind','productionKind','scriptVersion','assetRefs','taskRef','attemptId','completion','parameters')}
            payload.update(operationId='variant-order-'+hash_value({'variant':row.id,'operation':body.operationId}),outputAssets=[{key:a[key] for key in ('reference','fingerprint','mediaKind')} for a in assets])
            output_id=create_output_in_session(session,user_id,project_id,OutputCreate(**payload))['outputRevisionId']
        values={key:fields[key] for key in ('title','body','tags','coverRef','coverOutputRevisionId')}
        # This is the unique S05 constructor, not a second package implementation.
        delivery_body=DeliveryCreate(operationId='variant-package-'+hash_value({'variant':row.id,'operation':body.operationId})[:60],outputRevisionId=output_id,platform=row.platform,ruleVersion=fresh['ruleVersion'],**values)
        # VariantFields already validates bounds. Preserve its exact text rather
        # than applying the legacy direct-delivery whitespace normalization.
        delivery_body=delivery_body.model_copy(update={key:deepcopy(fields[key]) for key in ('title','body','tags')})
        bundle=create_delivery_in_session(session,user_id,project_id,delivery_body)
        row.package_revision_id=bundle['deliveryPackage']['packageRevisionId'];row.validation=fresh
        return lambda updated:{'variant':view(session,updated),'bundle':bundle}
    return mutate(session,user_id,project_id,variant_id,body,'delivery',apply)
