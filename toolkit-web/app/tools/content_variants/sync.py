"""Pure three-way diff: media and cover are atomic to preserve evidence links."""
from copy import deepcopy
from fastapi import HTTPException

def grouped(fields):
    return {**{k:deepcopy(fields[k]) for k in ('title','body','tags')},
            'cover':{'reference':fields['coverRef'],'outputRevisionId':fields['coverOutputRevisionId']},
            'media':{'outputRevisionId':fields['outputRevisionId'],'imageOrder':fields['imageOrder']}}

def ungrouped(values):
    return {**{k:values[k] for k in ('title','body','tags')},'coverRef':values['cover']['reference'],
            'coverOutputRevisionId':values['cover']['outputRevisionId'],**values['media']}

def compare(baseline,local,incoming):
    before,current,after=map(grouped,(baseline,local,incoming))
    rows=[]
    for field in before:
        changed=current[field]!=before[field];upstream=after[field]!=before[field]
        rows.append({'field':field,'baseline':before[field],'local':current[field],'incoming':after[field],
                     'localChanged':changed,'sourceChanged':upstream,'conflict':changed and upstream and current[field]!=after[field],
                     'defaultChoice':'local' if changed or not upstream else 'source'})
    return rows

def merge(rows,choices):
    if set(choices)-{row['field'] for row in rows}:raise HTTPException(422,'同步字段不受支持')
    if any(row['conflict'] and row['field'] not in choices for row in rows):raise HTTPException(422,'冲突字段需要明确选择保留平台稿或采用来源')
    return ungrouped({row['field']:deepcopy(row['incoming'] if choices.get(row['field'],row['defaultChoice'])=='source' else row['local']) for row in rows})
