"""Asset catalog metadata and validation; never uploads/downloads or opens paths."""
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit
import ipaddress
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .references import Reference, require_source, reference_view


class AssetCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    reference: Reference
    name: str = Field(min_length=1, max_length=200)
    kind: Literal['video', 'audio', 'image', 'text', 'voice']
    purpose: Literal['reference', 'production']
    order: int = Field(default=0, ge=0, le=10000)
    fingerprint: str = Field(default='', max_length=160, pattern=r'^[A-Za-z0-9:_-]*$')
    source_url: str = Field(default='', max_length=2048)
    source_author: str = Field(default='', max_length=200)
    usage_note: str = Field(default='', max_length=2000)
    expires_at: datetime | None = None

    @field_validator('source_url')
    @classmethod
    def provenance_only(cls, value):
        if not value:
            return value
        url = urlsplit(value)
        if url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError('仅接受不含凭据或查询参数的公开来源页面链接')
        host = url.hostname.lower().rstrip('.')
        if '.' not in host or any(host == suffix or host.endswith('.' + suffix) for suffix in ('localhost', 'local', 'lan', 'internal')):
            raise ValueError('来源必须为公开页面链接')
        try:
            if not ipaddress.ip_address(host).is_global:
                raise ValueError('来源必须为公开页面链接')
        except ValueError as exc:
            if ':' in host or all(c in '0123456789.' for c in host):
                raise ValueError('来源必须为公开页面链接') from exc
        return value

    @field_validator('expires_at')
    @classmethod
    def utc_expiry(cls, value):
        if value and value.tzinfo:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value


class AssetPatch(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    expected_rev: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    purpose: Literal['reference', 'production'] | None = None
    order: int | None = Field(default=None, ge=0, le=10000)
    usage_note: str | None = Field(default=None, max_length=2000)
    source_url: str | None = Field(default=None, max_length=2048)
    source_author: str | None = Field(default=None, max_length=200)
    archived: bool | None = None

    @field_validator('source_url')
    @classmethod
    def provenance_only(cls, value):
        return AssetCreate.provenance_only(value) if value is not None else None


def validate_asset_source(session, user_id, body):
    ref = body.reference.model_dump()
    if ref['namespace'] not in {'media_asset', 'dh_asset', 'voice_profile', 'local_media', 'local_generation', 'local_insight', 'creation_template_asset'}:
        raise HTTPException(422, '该来源不能登记为素材')
    source = require_source(session, user_id, ref)
    if source is not None:
        expected = {'media_asset': 'video', 'voice_profile': 'voice', 'creation_template_asset': 'image'}.get(ref['namespace'])
        if ref['namespace'] == 'dh_asset':
            expected = {'portrait': 'image', 'product': 'image', 'audio': 'audio', 'actor': 'video', 'reference': 'video'}.get(source.kind)
        if body.kind != expected:
            raise HTTPException(422, '素材类型与原始记录不一致')
    return ref


def asset_view(session, row):
    view = row.model_dump(exclude={'reference_key'})
    ref = reference_view(session, row.user_id, row.reference)
    view.update(reference=ref, version=row.reference['version'], availability=ref['availability'], trust=ref['trust'])
    # An expired provenance URL does not invalidate an existing saved domain copy.
    view['source_link_expired'] = bool(row.expires_at and row.expires_at <= datetime.utcnow())
    view['recovery'] = '请在原设备重新定位并核对内容指纹；工具仍需检查格式、权限和文件可用性' if row.reference['storage_scope'] == 'local' else '请在原素材工具重新检查该版本的格式、权限及实际文件可用性'
    return view
