"""Immutable platform packages and honest export manifests, no file transfer."""
from pydantic import Field, field_validator
from fastapi import HTTPException
from .outputs import Strict, immutable_record, require_output, output_view, OutputAsset, verify_output_assets
from .references import Reference, identity, require_project, reference_view
from .output_models import PlatformDeliveryPackage
from .platform_rules import platform_rules, check_rules
from .subtitles import SubtitleFile, subtitle_evidence


class DeliveryCreate(Strict):
    operationId: str = Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    outputRevisionId: int = Field(gt=0)
    platform: str
    coverRef: Reference | None = None
    coverOutputRevisionId: int | None = Field(default=None,gt=0)
    title: str = Field(default='',max_length=2000)
    body: str = Field(default='',max_length=50000)
    tags: list[str] = Field(default_factory=list,max_length=100)
    ruleVersion: str = Field(min_length=1,max_length=120)
    platformFields: dict = Field(default_factory=dict)
    subtitle: SubtitleFile | None = None

    @field_validator('platformFields')
    @classmethod
    def no_unknown_fields(cls,value):
        if value: raise ValueError('平台扩展字段尚未支持，不能静默丢弃或持久化敏感字段')
        return value

    @field_validator('tags')
    @classmethod
    def bounded_tags(cls,value):
        if any(not isinstance(t,str) or not t.strip() or len(t)>200 for t in value):
            raise ValueError('标签不能为空或超过存储长度')
        return value


def require_package(session,user_id,project_id,package_id):
    require_project(session,user_id,project_id)
    row=session.get(PlatformDeliveryPackage,package_id)
    if not row or row.user_id!=user_id or row.project_id!=project_id:
        raise HTTPException(404,'交付包不存在')
    require_output(session,user_id,project_id,row.output_revision_id)
    return row


def package_view(row):
    return {**row.snapshot,'packageRevisionId':row.id,'projectId':row.project_id,'createdAt':row.created_at.isoformat()}


def bundle_view(session,user_id,row):
    output=output_view(require_output(session,user_id,row.project_id,row.output_revision_id),session)
    package=package_view(row)
    # Keep the full immutable evidence in outputRevision; S06 assets stay minimal.
    assets=[{key:a[key] for key in ('reference','fingerprint','mediaKind')} for a in output['assets']]
    checks=check_rules(package,output)
    return {'deliveryPackage':package,'outputRevision':output,'assets':assets,
            'currentRuleVersion':checks['currentRuleVersion'],'ruleCheck':checks,
            **({'coverAsset':package['coverAsset']} if package.get('coverAsset') else {}),
            **({'subtitleFile':package['subtitleFile']} if package.get('subtitleFile') else {})}


def create_delivery_in_session(session,user_id,project_id,body:DeliveryCreate):
    require_project(session,user_id,project_id)
    payload=body.model_dump(exclude={'operationId'})
    if body.coverOutputRevisionId is None: payload.pop('coverOutputRevisionId')
    if body.subtitle is None: payload.pop('subtitle')
    def build():
        output=require_output(session,user_id,project_id,body.outputRevisionId)
        if output.snapshot['completion']!='complete': raise HTTPException(409,{'code':'incomplete_output','message':'产物仅部分完成，不能冻结完整交付包'})
        if body.ruleVersion!=platform_rules(body.platform)['version']: raise HTTPException(409,{'code':'stale_rules','message':'平台规则已更新，请重新检查'})
        if body.subtitle and output.snapshot['mediaKind'] not in ('video','audio'):
            raise HTTPException(422,'字幕只能关联明确的视频或音频产物版本')
        refs=output.snapshot['outputAssetRefs']
        for ref in refs:
            if reference_view(session,user_id,ref)['availability'] not in ('available','device_required'):
                raise HTTPException(409,{'code':'missing_output','message':'实际产物来源缺失或版本变化，请在原工具核验'})
        cover_asset=None
        if body.coverRef:
            cover_output=require_output(session,user_id,project_id,body.coverOutputRevisionId or output.id)
            if cover_output.snapshot['completion']!='complete':raise HTTPException(409,'封面产物尚未完整完成')
            matching=[a for a in cover_output.snapshot['assets'] if identity(a['reference'])==identity(body.coverRef.model_dump())]
            if len(matching)!=1 or matching[0]['mediaKind']!='image':
                raise HTTPException(422,'封面必须是所选同作品产物版本中的实际图片')
            cover_asset=verify_output_assets(session,user_id,[OutputAsset(**{key:matching[0][key] for key in ('reference','fingerprint','mediaKind')})])[0]
        elif body.coverOutputRevisionId is not None:raise HTTPException(422,'封面版本必须同时选择实际封面')
        snapshot={**payload,'ruleSnapshot':platform_rules(body.platform),**({'coverAsset':cover_asset,'coverRef':cover_asset['reference']} if cover_asset else {})}
        rule_check=check_rules(snapshot,output_view(output,session))
        if rule_check['hardFailures']: raise HTTPException(409,{'code':'platform_hard_limit','message':'实际内容未满足已核实的平台硬限制','ruleCheck':rule_check})
        if body.subtitle:
            snapshot['subtitleFile']=subtitle_evidence(body.subtitle,output.id)
            snapshot.pop('subtitle',None)
        return {'output_revision_id':body.outputRevisionId,'snapshot':snapshot}
    row=immutable_record(session,PlatformDeliveryPackage,user_id,project_id,body.operationId,payload,build)
    return bundle_view(session,user_id,row)


def recheck_package(session,user_id,row):
    bundle=bundle_view(session,user_id,row)
    resources=[{'reference':a['reference'],'fingerprint':a['fingerprint'],
                'availability':reference_view(session,user_id,a['reference'])['availability'],
                'bytesVerified':False} for a in [*bundle['assets'],*([bundle['coverAsset']] if bundle.get('coverAsset') else [])]]
    missing=[r for r in resources if r['availability'] not in ('available','device_required')]
    return {'ruleCheck':bundle['ruleCheck'],'resources':resources,'canResolveFiles':not missing,
            'readyForPublish':False,'requiresOriginalToolPreflight':True}


def export_manifest(session,user_id,row):
    bundle=bundle_view(session,user_id,row)
    check=recheck_package(session,user_id,row)
    if not check['canResolveFiles']: raise HTTPException(409,'缺少必需产物，不能导出完整交付')
    if bundle['ruleCheck']['hardFailures']: raise HTTPException(409,'当前内容未满足已核实的平台硬限制，请修改后重新冻结')
    if bundle['ruleCheck']['status']=='stale': raise HTTPException(409,'规则已更新，请重新检查并冻结交付包')
    package=bundle['deliveryPackage']
    files=[{'order':index,'role':'output','required':True,**asset} for index,asset in enumerate(bundle['assets'])]
    if bundle.get('coverAsset'):
        files.append({'order':len(files),'role':'cover','required':True,**bundle['coverAsset']})
    if bundle.get('subtitleFile'):
        files.append({'order':len(files),'role':'subtitles','required':True,**{k:v for k,v in bundle['subtitleFile'].items() if k!='content'}})
    return {'deliveryPackage':package,'outputRevisionId':row.output_revision_id,'files':files,
            'optionalMissing':[] if bundle.get('subtitleFile') else ['subtitles'],'filesExported':False,'requiresOriginalToolAuthorization':True,
            'ruleCheck':bundle['ruleCheck']}
