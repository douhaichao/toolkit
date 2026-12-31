"""Explicit metric definitions and strict platform work identity, without network IO."""
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit
import re
from app.tools.creation.references import Reference
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

LABELS = {'views':'播放','impressions':'曝光','likes':'收到的点赞','comments':'收到的评论','favorites':'收到的收藏','shares':'收到的分享','followers':'账号粉丝数'}
METRICS = [{'metricKey':key,'definitionVersion':'1','label':label,'unit':'count','subjectScope':'account' if key=='followers' else 'content','statisticKinds':['cumulative','interval']} for key,label in LABELS.items()]

class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid',str_strip_whitespace=True)

class Operation(Contract):
    operationId: str = Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')

ROUTES = {
    'douyin': ({'www.douyin.com','douyin.com'},r'/video/(\d{5,30})/?', 'www.douyin.com','/video/'),
    'xiaohongshu': ({'www.xiaohongshu.com','xiaohongshu.com'},r'/(?:explore|discovery/item)/([a-fA-F0-9]{24})/?','www.xiaohongshu.com','/explore/'),
    'bilibili': ({'www.bilibili.com','bilibili.com'},r'/video/(BV[A-Za-z0-9]{10}|av\d+)/?','www.bilibili.com','/video/'),
    'kuaishou': ({'www.kuaishou.com','kuaishou.com'},r'/short-video/([A-Za-z0-9_-]{5,80})/?','www.kuaishou.com','/short-video/'),
}

def canonical_work(platform,url):
    try: parts=urlsplit(url)
    except ValueError: raise ValueError('作品链接无效')
    hosts,pattern,host,prefix=ROUTES[platform]
    if parts.scheme!='https' or parts.hostname not in hosts or parts.username or parts.password or parts.port:
        raise ValueError('请提供对应平台官方 HTTPS 作品链接，不接受短链')
    match=re.fullmatch(pattern,parts.path)
    if not match: raise ValueError('无法确定确切作品，请提供最终规范作品链接')
    content_id=match.group(1)
    return f'https://{host}{prefix}{content_id}',content_id

def time_value(value):
    if value is None or value=='': return None
    if isinstance(value,str):
        try: value=datetime.fromisoformat(value.replace('Z','+00:00'))
        except ValueError: raise ValueError('时间必须是带时区的 ISO 时间')
    if not isinstance(value,datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('时间必须包含时区')
    return value.astimezone(timezone.utc).isoformat()

class Snapshot(Contract):
    platform: Literal['douyin','xiaohongshu','bilibili','kuaishou']
    canonicalUrl: str = Field(min_length=1,max_length=2048)
    outputRevisionId: int | None = Field(default=None,ge=1)
    receiptRef: Reference | None = None
    metricKey: str
    definitionVersion: Literal['1'] = '1'
    unit: Literal['count'] = 'count'
    statisticKind: Literal['cumulative','interval']
    subjectScope: Literal['content','account']
    subjectRef: str = Field(min_length=1,max_length=128,pattern=r'^[A-Za-z0-9_-]+$')
    observedAt: str
    windowStart: str | None = None
    windowEnd: str | None = None
    valueState: Literal['reported','not_collected','unavailable']
    value: StrictInt | None = Field(default=None,ge=0,le=9007199254740991)
    sourceLabel: str = Field(min_length=1,max_length=300)
    note: str = Field(default='',max_length=4000)

    @field_validator('observedAt','windowStart','windowEnd',mode='before')
    @classmethod
    def normalize_time(cls,value): return time_value(value)

    @model_validator(mode='after')
    def validate_snapshot(self):
        self.canonicalUrl,content_id=canonical_work(self.platform,self.canonicalUrl)
        if self.metricKey not in LABELS: raise ValueError('未知指标定义，请选择版本化指标')
        scope='account' if self.metricKey=='followers' else 'content'
        if self.subjectScope!=scope: raise ValueError('指标统计对象不匹配；粉丝数必须绑定稳定平台 UID')
        if scope=='content' and self.subjectRef!=content_id: raise ValueError('作品指标 subjectRef 必须与链接中的作品 ID 一致')
        if self.valueState=='reported' and self.value is None: raise ValueError('已报告状态必须提供数值，真实零可保存')
        if self.valueState!='reported' and self.value is not None: raise ValueError('未获取或不可获取的值必须为 null')
        if self.statisticKind=='interval':
            if not self.windowStart or not self.windowEnd or self.windowStart>=self.windowEnd: raise ValueError('区间指标需要有效的开始和结束时间')
            if self.windowEnd>self.observedAt: raise ValueError('区间结束不能晚于观察时间')
        elif self.windowStart is not None or self.windowEnd is not None: raise ValueError('累计指标不能带区间边界')
        return self

class ObservationCreate(Snapshot,Operation): pass

class ObservationPatch(Operation):
    expectedRev: int = Field(ge=1)
    correctionReason: str = Field(min_length=1,max_length=1000)
    valueState: Literal['reported','not_collected','unavailable'] | None = None
    value: StrictInt | None = Field(default=None,ge=0,le=9007199254740991)
    note: str | None = Field(default=None,max_length=4000)
    outputRevisionId: int | None = Field(default=None,ge=1)
    receiptRef: Reference | None = None
    archived: bool | None = None
