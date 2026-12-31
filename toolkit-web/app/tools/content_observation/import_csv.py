"""Bounded UTF-8 CSV, preview rows and safe spreadsheet export. Never evaluates cells."""
import csv
import io
import hashlib
from fastapi import HTTPException
from .metrics import Snapshot
from .service import validate_snapshot, classify_snapshot, duplicate_status, snapshot_key
MAX_BYTES=1048576
MAX_ROWS=1000
COLUMNS=['templateVersion','platform','canonicalUrl','outputRevisionId','metricKey','definitionVersion','unit','statisticKind','subjectScope','subjectRef','observedAt','windowStart','windowEnd','valueState','value','sourceLabel','note']

def template():
    stream=io.StringIO();csv.writer(stream).writerow(COLUMNS)
    return stream.getvalue()

def safe_cell(value):
    if value is None: return ''
    text=str(value)
    if text.lstrip().startswith(('=','+','-','@','\t','\r','\n')) or text.startswith(('\t','\r','\n')): return "'"+text
    return text

def export_csv(rows):
    stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=COLUMNS);writer.writeheader()
    for row in rows:
        writer.writerow({column:safe_cell('1' if column=='templateVersion' else row.get(column)) for column in COLUMNS})
    return stream.getvalue()

def preview_csv(session,user_id,project_id,text):
    if len(text.encode('utf-8'))>MAX_BYTES: raise HTTPException(422,'CSV 超过 1 MiB 上限')
    stream=io.StringIO(text.lstrip('\ufeff'))
    try:
        reader=csv.DictReader(stream,strict=True)
        if reader.fieldnames!=COLUMNS: raise HTTPException(422,'CSV 列与版本化模板不一致，请下载当前模板')
        raw_rows=[]
        for raw in reader:
            raw_rows.append(raw)
            if len(raw_rows)>MAX_ROWS: raise HTTPException(422,'CSV 超过 1000 行上限')
    except csv.Error as exc: raise HTTPException(422,f'CSV 解析错误：{exc}')
    if not raw_rows: raise HTTPException(422,'CSV 没有数据行')
    rows=[];seen={}
    for number,raw in enumerate(raw_rows,start=2):
        try:
            if None in raw or any(v is None for v in raw.values()): raise ValueError('列数与模板不一致')
            if raw.pop('templateVersion')!='1': raise ValueError('未知 templateVersion')
            for key in ('outputRevisionId','value'):
                if raw[key]=='': raw[key]=None
                elif not raw[key].isdigit(): raise ValueError(f'{key} 必须是非负整数或空值')
                else: raw[key]=int(raw[key])
            for key in ('windowStart','windowEnd'): raw[key]=raw[key] or None
            snapshot=validate_snapshot(session,user_id,project_id,raw)
            status,existing=classify_snapshot(session,user_id,project_id,snapshot)
            key=snapshot_key(user_id,project_id,snapshot)
            if key in seen: status=duplicate_status(seen[key],snapshot)
            else: seen[key]=snapshot
            row={'row':number,'status':status,'snapshot':snapshot}
            if existing: row['observationId']=existing.id
            if status=='conflict': row['error']='同一快照已有不同数值或关联，请明确纠正'
        except (ValueError,HTTPException) as exc:
            row={'row':number,'status':'error','error':str(exc.detail if isinstance(exc,HTTPException) else exc)}
        rows.append(row)
    return hashlib.sha256(text.encode('utf-8')).hexdigest(),rows
