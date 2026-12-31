from datetime import datetime
from fastapi import HTTPException
from pydantic import ValidationError
from app.tools.creation.references import Reference,identity,reference_view
from app.tools.creation.outputs import require_output,hash_value,OutputAsset,verify_output_assets
from .contracts import VariantFields
from .rules import rules_for,check


def checked_fields(session,user_id,project_id,kind,fields):
    try:values=VariantFields.model_validate(fields).model_dump()
    except ValidationError:raise HTTPException(422,'来源文案超过草稿存储长度或格式无效，请明确调整后重试；未截断或修改原稿') from None
    output=require_output(session,user_id,project_id,values['outputRevisionId'])
    if output.snapshot['mediaKind']!=kind:raise HTTPException(422,'变体类型必须与实际产物一致，不能只改媒体标签')
    if output.snapshot['completion']!='complete':raise HTTPException(409,'产物尚未完整完成')
    actual=output.snapshot['outputAssetRefs'];order=values['imageOrder']
    if len(order)!=len(actual) or {identity(r) for r in order}!={identity(r) for r in actual}:raise HTTPException(422,'图页顺序必须是实际产物的完整无重复排列')
    # Use the authoritative frozen references rather than caller metadata.
    values['imageOrder']=[next(r for r in actual if identity(r)==identity(item)) for item in order]
    if kind!='image_set' and values['imageOrder']!=actual:raise HTTPException(422,'该产物不支持图页重排')
    if values['coverRef']:
        cover=require_output(session,user_id,project_id,values['coverOutputRevisionId'] or values['outputRevisionId'])
        matching=[a for a in cover.snapshot['assets'] if identity(a['reference'])==identity(values['coverRef']) and a['mediaKind']=='image']
        if cover.snapshot['completion']!='complete' or len(matching)!=1:raise HTTPException(422,'封面必须选用本作品已登记的实际图片产物')
        values['coverRef']=matching[0]['reference'];values['coverOutputRevisionId']=cover.id
    elif values['coverOutputRevisionId'] is not None:raise HTTPException(422,'封面版本必须同时选择实际图片')
    return values

def resources(session,user_id,project_id,fields):
    output=require_output(session,user_id,project_id,fields['outputRevisionId'])
    assets=list(output.snapshot['assets'])
    if fields['coverRef']:
        cover=require_output(session,user_id,project_id,fields['coverOutputRevisionId'])
        assets += [a for a in cover.snapshot['assets'] if identity(a['reference'])==identity(fields['coverRef'])]
    rows=[]
    for asset in assets:
        state=reference_view(session,user_id,asset['reference'])
        verified=False;reason=None
        if state['availability']=='available':
            try:
                verify_output_assets(session,user_id,[OutputAsset(**{k:asset[k] for k in ('reference','fingerprint','mediaKind')})]);verified=True
            except HTTPException as exc:reason=str(exc.detail)
        rows.append({'reference':asset['reference'],'fingerprint':asset['fingerprint'],'availability':state['availability'],
                     'bytesVerified':verified,'issue':reason})
    return rows

def validate(session,user_id,project_id,variant):
    fields=checked_fields(session,user_id,project_id,variant.content_kind,variant.fields)
    rs=resources(session,user_id,project_id,fields);rules=rules_for(variant.platform);result=check(fields,variant.platform,require_output(session,user_id,project_id,fields['outputRevisionId']).snapshot)
    issues=[{'field':'media','severity':'blocking','message':r['issue'] or '实际素材已失效，请恢复原版本或重新关联','reference':r['reference']} for r in rs if r['issue'] or r['availability'] not in ('available','device_required')]
    issues += [{'field':'media','severity':'unknown','message':'本机文件须在原工具核验真实字节及下载权限'} for r in rs if r['availability']=='device_required']
    issues += [{'field':f,'severity':'unknown','message':'平台规则尚未核实，导出后须在平台复核'} for f in result['unknown']]
    issues += [{'field':v.get('field','media'),'severity':'blocking','message':v.get('message','未满足平台硬限制')} for v in result['hardFailures']]
    status='blocked' if any(v['severity']=='blocking' for v in issues) else 'unknown' if any(v['severity']=='unknown' for v in issues) or not result['passed'] else 'passed'
    return {'draftRev':variant.draft_rev,'inputFingerprint':hash_value(fields),'ruleVersion':rules['version'],'checkedAt':datetime.utcnow().isoformat(),
            'status':status,'resources':rs,'issues':issues,'rules':rules,'ruleCheck':result}
