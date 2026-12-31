"""Evidence-gated rule comparisons. Fixture numbers never become live rules."""
import math
from urllib.parse import urlsplit

UNITS={'byteLength':'bytes','durationSeconds':'seconds','width':'pixels','height':'pixels','tagCount':'count','mediaCount':'count','mediaKind':'string','format':'string'}


def _measures(rule, package, output):
    field, unit=rule.get('field'),rule.get('unit')
    if field in ('titleLength','bodyLength'):
        value=package.get('title' if field=='titleLength' else 'body','')
        if not isinstance(value,str):return None
        if unit=='unicode_codepoints':return [len(value)]
        if unit=='utf16_codeunits':return [len(value.encode('utf-16-le'))//2]
        if unit=='utf8_bytes':return [len(value.encode())]
        return None
    if UNITS.get(field)!=unit:return None
    if field=='tagCount':return [len(package.get('tags',[]))]
    if field=='mediaCount':return [len(output.get('assets',[]))]
    if field=='mediaKind':return [output.get('mediaKind')]
    values=[]
    for asset in output.get('assets',[]):
        facts=asset.get('mediaFacts',{})
        if facts.get('trust')!='server_bytes' or facts.get('fingerprint')!=asset.get('fingerprint') or field not in facts:return None
        values.append(facts[field])
    return values or None


def _trusted(rule,channel):
    source=urlsplit(rule.get('sourceUrl',''))
    return rule.get('verified') is True and rule.get('channel')==channel and source.scheme=='https' and bool(source.hostname) and bool(rule.get('checkedAt'))


def _compare(actual, op, expected):
    if op in ('max','min'):
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (actual,expected)):return None
        return actual<=expected if op=='max' else actual>=expected
    if op=='in' and isinstance(expected,list):return actual in expected
    if op=='equals' and isinstance(expected,(str,int,float)):return actual==expected
    return None


def differences(before,after):
    result=[]
    if before.get('version')!=after.get('version'):
        result.append({'field':'ruleVersion','before':before.get('version'),'after':after.get('version')})
    for group in ('hard','recommendations'):
        old={v.get('id'):v for v in before.get(group,[]) if v.get('id')}
        new={v.get('id'):v for v in after.get(group,[]) if v.get('id')}
        for key in sorted(old.keys()|new.keys()):
            for field in sorted(set(old.get(key,{}))|set(new.get(key,{}))):
                left,right=old.get(key,{}).get(field),new.get(key,{}).get(field)
                if left!=right:result.append({'field':f'{group}.{key}.{field}','before':left,'after':right})
    return result


def evaluate(rules,package,output):
    unknown=list(rules.get('unknown',[])); failures=[]; recommendations=[];checked=[]
    for group in ('hard','recommendations'):
        for rule in rules.get(group,[]):
            if rule.get('appliesTo') and output.get('mediaKind') not in rule['appliesTo']:continue
            field=rule.get('field','unrecognized_rule')
            values=_measures(rule,package,output) if _trusted(rule,rules.get('channel','creator_web')) else None
            checks=[_compare(v,rule.get('op'),rule.get('value')) for v in values] if values is not None else [None]
            if any(v is None for v in checks):unknown.append(field);continue
            checked.append({'ruleId':rule.get('id'),'field':field,'actual':values,'passed':all(checks)})
            if not all(checks):
                item={'ruleId':rule.get('id'),'field':field,'actual':values,'op':rule.get('op'),'limit':rule.get('value'),'unit':rule.get('unit'),'sourceUrl':rule.get('sourceUrl'),'message':rule.get('message') or f'{field} 未满足已核实规则'}
                (failures if group=='hard' else recommendations).append(item)
    stale=package.get('ruleVersion')!=rules['version']
    previous=package.get('ruleSnapshot') or {'version':package.get('ruleVersion')}
    diff=differences(previous,rules) if stale else []
    unknown=list(dict.fromkeys(unknown))
    status='stale' if stale else 'blocked' if failures else 'unknown' if unknown else 'passed'
    return {'status':status,'passed':status=='passed','ruleVersion':package.get('ruleVersion'),'currentRuleVersion':rules['version'],
            'hardFailures':failures,'recommendations':recommendations,'unknown':unknown,'checked':checked,'differences':diff}
