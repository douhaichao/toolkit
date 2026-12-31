"""Owner checked manual corrections and explicit, idempotent ScriptDoc handoff."""
from __future__ import annotations
import hashlib
import json
import re
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from app.core.db import VideoInsightJob
from app.tools.creation.references import Reference, require_project, require_source
from app.tools.creation.analysis_models import AnalysisCorrection, AnalysisCandidate
from app.tools.script.services import documents

def dump(value): return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
def digest(value): return hashlib.sha256(dump(value).encode()).hexdigest()
def reference(value):
    try:
        result=Reference.model_validate(value).model_dump()
        result['kind']='';result['status']=''
        return result
    except ValidationError as e: raise HTTPException(422, '来源引用无效') from e

def _text(value, label='正文'):
    if not isinstance(value,str) or not value.strip() or len(value)>100000: raise HTTPException(422, f'{label}不能为空或超过100000字')
    return value

def _operation(value):
    if not isinstance(value,str) or not value.strip() or len(value)>128: raise HTTPException(422,'operationId无效')
    return value

def _old(session, cls, user_id, payload):
    op=_operation(payload.get('operationId'))
    old=session.exec(select(cls).where(cls.user_id==user_id,cls.operation_id==op)).first()
    if old and (old.operation_id!=op or old.payload_fingerprint!=digest(payload)): raise HTTPException(409,'此操作标识已用于不同内容，请保留编辑并核实')
    return old

def _segments(transcript):
    result=[]
    for segment in transcript.get('segments') or []:
        if not isinstance(segment,dict):continue
        start,end=segment.get('start_ms'),segment.get('end_ms')
        if type(start) is int and type(end) is int and 0<=start<end and isinstance(segment.get('text'),str):
            result.append({'startMs':start,'endMs':end,'text':segment['text'],'timeSource':'source'})
    return result

def read_report(session,user_id,project_id,report_id,report_version):
    require_project(session,user_id,project_id,allow_archived=True)
    try: report_number=int(report_id)
    except (ValueError,TypeError):raise HTTPException(422,'报告编号无效')
    report=session.get(VideoInsightJob,report_number)
    if report is None or report.user_id!=user_id: raise HTTPException(404,'分析报告不存在')
    if str(report.attempt_no)!=str(report_version): raise HTTPException(409,'报告版本已变化，请重新载入或明确使用已保存的旧校对')
    if report.asr_status!='success':raise HTTPException(409,'此报告没有已完成的对白，不能将画面分析当口播原文')
    try: transcript=json.loads(report.transcript_json);source=json.loads(report.source_json)
    except (ValueError,TypeError):raise HTTPException(409,'原报告内容不可读取')
    text=transcript.get('full_text') or transcript.get('text') or '\n'.join(str(s.get('text','')) for s in transcript.get('segments',[]) if isinstance(s,dict))
    _text(text,'原始对白')
    asset=reference(source['asset_ref']) if source.get('asset_ref') else None
    if asset is not None:require_source(session,user_id,asset)
    return {'reportRef':reference({'namespace':'video_insight','id':str(report.id),'version':str(report.attempt_no),'storage_scope':'cloud'}),
            'sourceFingerprint':'sha256:'+digest({'source':source,'transcript':transcript}),
            'originalText':text,'segments':_segments(transcript),'trust':'source_record','assetRef':asset}

def _times(markers, original, *, local=False):
    if not isinstance(markers,list) or len(markers)>5000:raise HTTPException(422,'时间标记无效')
    result=[]
    for marker in markers:
        if not isinstance(marker,dict) or set(marker)-{'startMs','endMs','text','timeSource'}:raise HTTPException(422,'时间标记包含未知字段')
        start,end=marker.get('startMs'),marker.get('endMs')
        if type(start) is not int or type(end) is not int or not 0<=start<end:raise HTTPException(422,'时间区间无效；没有时间时请留空')
        if marker.get('timeSource') not in ('source','manual'):raise HTTPException(422,'时间来源必须为原报告或人工标注')
        _text(marker.get('text'),'时间标记内容')
        if marker['timeSource']=='source' and marker not in original and not local:raise HTTPException(422,'原报告没有该时间证据，手工添加请标为manual')
        result.append(marker)
    return result

def _row(session,cls,user_id,project_id,row_id):
    require_project(session,user_id,project_id,allow_archived=True)
    row=session.get(cls,int(row_id))
    if row is None or row.user_id!=user_id or row.project_id!=project_id:raise HTTPException(404,'校对或候选记录不存在')
    return row

def source_status(session,row):
    ref=json.loads(row.report_ref_json)
    if row.trust=='local_reported':return 'local_reported'
    try:
        source=read_report(session,row.user_id,row.project_id,int(ref['id']),ref['version'])
        return 'current' if source['sourceFingerprint']==row.source_fingerprint else 'changed'
    except HTTPException as e:return 'changed' if e.status_code==409 else 'missing'

def correction_view(session,row):
    return {'correctionId':row.id,'projectId':row.project_id,'reportRef':json.loads(row.report_ref_json),'sourceFingerprint':row.source_fingerprint,
            'assetRef':json.loads(row.asset_ref_json),'originalText':row.original_text,'originalTimes':json.loads(row.original_times_json),
            'body':row.body,'timeMarkers':json.loads(row.times_json),'correctionRevision':row.correction_revision,'trust':row.trust,
            'sourceStatus':source_status(session,row),'createdAt':row.created_at.isoformat(),'createdBy':row.user_id}

def get_correction(session,user_id,project_id,correction_id):return correction_view(session,_row(session,AnalysisCorrection,user_id,project_id,correction_id))
def list_corrections(session,user_id,project_id,report_id,report_version,scope='cloud',device_ref=''):
    require_project(session,user_id,project_id,allow_archived=True)
    ref=reference({'namespace':'local_insight' if scope=='local' else 'video_insight','id':str(report_id),'version':str(report_version),'storage_scope':scope,'device_ref':device_ref})
    rows=session.exec(select(AnalysisCorrection).where(AnalysisCorrection.user_id==user_id,AnalysisCorrection.project_id==project_id,AnalysisCorrection.source_key==digest(ref)).order_by(AnalysisCorrection.correction_revision.desc())).all()
    return {'rows':[correction_view(session,r) for r in rows]}

def save_correction(session,user_id,project_id,payload):
    require_project(session,user_id,project_id)
    payload={**payload,'projectId':project_id}
    old=_old(session,AnalysisCorrection,user_id,payload)
    if old:return correction_view(session,old)
    ref=reference(payload.get('reportRef'));local=ref['storage_scope']=='local'
    if ref['namespace']!=('local_insight' if local else 'video_insight'):raise HTTPException(422,'此接力仅接收真实对白报告来源')
    if local:
        selection=payload.get('localSelection')
        if not isinstance(selection,dict) or set(selection)-{'text','timeMarkers'}:raise HTTPException(422,'本机接力仅接收明确选定文字和时间，不接收完整报告或路径')
        source={'originalText':_text(selection.get('text'),'本机选段'),'segments':_times(selection.get('timeMarkers',[]),[],local=True),'sourceFingerprint':ref['version'],'trust':'local_reported'}
        if not re.fullmatch(r'sha256:[a-f0-9]{64}',ref['version']):raise HTTPException(422,'请在原设备计算实际报告版本SHA256')
    else:source=read_report(session,user_id,project_id,ref['id'],ref['version'])
    if source['sourceFingerprint']!=payload.get('sourceFingerprint'):raise HTTPException(409,'报告内容或源素材版本已变化，请重新载入后校对')
    asset=payload.get('assetRef') or source.get('assetRef')
    if asset is not None:
        asset=reference(asset);require_source(session,user_id,asset)
        report=session.get(VideoInsightJob,int(ref['id'])) if not local else None
        original_source=json.loads(report.source_json) if report else {}
        saved_ref=original_source.get('asset_ref')
        matches=saved_ref is not None and reference(saved_ref)==asset
        if not matches:raise HTTPException(422,'原报告没有此素材引用证据，不接受仅同账号的任意素材绑定')
    markers=_times(payload.get('timeMarkers',[]),source['segments'],local=local)
    key=digest(ref)
    latest=session.exec(select(AnalysisCorrection).where(AnalysisCorrection.project_id==project_id,AnalysisCorrection.source_key==key).order_by(AnalysisCorrection.correction_revision.desc()).with_for_update()).first()
    current=latest.correction_revision if latest else 0
    if payload.get('expectedRevision')!=current:raise HTTPException(409,{'code':'revision_conflict','currentRev':current})
    row=AnalysisCorrection(user_id=user_id,project_id=project_id,source_key=key,report_ref_json=dump(ref),source_fingerprint=source['sourceFingerprint'],asset_ref_json=dump(asset),original_text=source['originalText'],original_times_json=dump(source['segments']),body=_text(payload.get('body')),times_json=dump(markers),correction_revision=current+1,trust=source['trust'],operation_id=payload['operationId'],payload_fingerprint=digest(payload))
    session.add(row)
    try:session.commit()
    except IntegrityError:
        session.rollback();old=_old(session,AnalysisCorrection,user_id,payload)
        if old:return correction_view(session,old)
        raise HTTPException(409,'校对版本已被其他请求更新，请重新载入后合并')
    session.refresh(row);return correction_view(session,row)

def candidate_view(session,row):
    correction=_row(session,AnalysisCorrection,row.user_id,row.project_id,row.correction_id)
    return {'candidateId':row.id,'projectId':row.project_id,'correctionId':row.correction_id,'goal':row.goal,'selectedRanges':json.loads(row.selected_ranges_json),'selectedText':row.selected_text,'paragraphs':json.loads(row.paragraphs_json),'trust':row.trust,'sourceStatus':source_status(session,correction),'reportRef':json.loads(correction.report_ref_json),'createdAt':row.created_at.isoformat()}

def get_candidate(session,user_id,project_id,candidate_id):return candidate_view(session,_row(session,AnalysisCandidate,user_id,project_id,candidate_id))
def create_candidate(session,user_id,project_id,payload):
    require_project(session,user_id,project_id)
    payload={**payload,'projectId':project_id};old=_old(session,AnalysisCandidate,user_id,payload)
    if old:return candidate_view(session,old)
    correction=_row(session,AnalysisCorrection,user_id,project_id,payload.get('correctionId'))
    status=source_status(session,correction)
    if status in ('changed','missing') and not payload.get('allowHistorical'):raise HTTPException(409,'校对基于旧报告，请明确选择使用旧资料或重新分析')
    ranges=payload.get('selectedRanges');parts=[];last=-1
    if not isinstance(ranges,list) or not ranges:raise HTTPException(422,'请明确选择校对正文片段')
    for r in ranges:
        start,end=r.get('start'),r.get('end')
        if type(start)is not int or type(end)is not int or not 0<=start<end<=len(correction.body) or start<last:raise HTTPException(422,'选段范围无效或重叠')
        parts.append(correction.body[start:end]);last=end
    paragraphs=payload.get('paragraphs')
    if not isinstance(paragraphs,list) or not paragraphs or len(paragraphs)>200:raise HTTPException(422,'候选段落无效')
    for text in paragraphs:_text(text,'候选段落')
    if sum(map(len,paragraphs))>100000:raise HTTPException(422,'候选内容过长')
    row=AnalysisCandidate(user_id=user_id,project_id=project_id,correction_id=correction.id,goal=_text(payload.get('goal'),'新创作目的'),selected_ranges_json=dump(ranges),selected_text='\n\n'.join(parts),paragraphs_json=dump(paragraphs),trust=correction.trust,operation_id=payload['operationId'],payload_fingerprint=digest(payload))
    session.add(row)
    try:session.commit()
    except IntegrityError:
        session.rollback();old=_old(session,AnalysisCandidate,user_id,payload)
        if old:return candidate_view(session,old)
        raise HTTPException(409,'候选保存冲突')
    session.refresh(row);return candidate_view(session,row)

def apply_candidate(session,user_id,project_id,candidate_id,payload):
    require_project(session,user_id,project_id)
    candidate=_row(session,AnalysisCandidate,user_id,project_id,candidate_id)
    correction=_row(session,AnalysisCorrection,user_id,project_id,candidate.correction_id)
    parent=documents.get_version(session,user_id,payload['docId'],payload['parentVersionId'],project_id)
    paragraphs=json.loads(candidate.paragraphs_json);indexes=payload.get('selectedParagraphs')
    if not isinstance(indexes,list) or not indexes or any(type(i)is not int or i<0 or i>=len(paragraphs) for i in indexes) or indexes!=sorted(set(indexes)):raise HTTPException(422,'请按顺序明确选择候选段落')
    body=parent['body']+'\n\n'+'\n\n'.join(paragraphs[i] for i in indexes)
    refs=[reference({'namespace':'analysis_candidate','id':str(candidate.id),'version':'1','storage_scope':'cloud'})]
    # Use ScriptDoc's exact operation payload/replay and only its version writer.
    operation_payload={'docId':payload['docId'],'body':body,'expectedRev':payload['expectedRev'],'parentVersionId':payload['parentVersionId'],'sourceRefs':refs,'operation':'apply_candidate'}
    previous,_=documents.replay(session,user_id,payload['operationId'],'append',operation_payload)
    if previous is not None:return previous
    status=source_status(session,correction)
    if status in ('changed','missing') and not payload.get('allowHistorical'):raise HTTPException(409,'原报告或素材已换版；请明确确认使用旧资料')
    if correction.trust=='local_reported' and payload.get('localVersion')!=json.loads(correction.report_ref_json)['version']:raise HTTPException(409,'本机来源须在原设备核对当前报告版本，不能由云端证明')
    return documents.append_version(session,user_id,payload['docId'],body=body,expected_rev=payload['expectedRev'],operation_id=payload['operationId'],parent_version_id=payload['parentVersionId'],source_refs=refs,operation='apply_candidate')
