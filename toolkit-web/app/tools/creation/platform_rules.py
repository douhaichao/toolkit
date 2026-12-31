"""Versioned rule evidence: unsupported numerical limits stay unknown."""
from fastapi import HTTPException

SOURCES={
    'douyin':'https://creator.douyin.com/',
    'xiaohongshu':'https://creator.xiaohongshu.com/',
    'bilibili':'https://member.bilibili.com/studio/convention/',
    'kuaishou':'https://cp.kuaishou.com/',
}
CHECKED_AT='2026-09-16T10:21:14Z'


def platform_rules(platform):
    if platform not in SOURCES: raise HTTPException(422,'不支持的平台')
    return {'platform':platform,'channel':'creator_web','version':f'{platform}-20260916-unverified-v1','checkedAt':CHECKED_AT,
            'sources':[{'url':SOURCES[platform],'kind':'official','finding':'公开页面未提供可核实的完整发布数值限制；发布前须在平台复核'}],
            'hard':[], 'recommendations':[],
            'unknown':['media_type_limits','file_size','duration','dimensions','title_length','body_length','tag_count']}


def check_rules(package,output):
    from .rule_engine import evaluate
    return evaluate(platform_rules(package['platform']),package,output)
