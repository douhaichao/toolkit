"""Small allowlisted references. No arbitrary paths, credentials or executable URLs."""
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .models import CreationProject, CreationAsset

LOCAL_NAMESPACES = {'local_media', 'local_generation', 'local_insight', 'local_output', 'local_receipt'}
CLOUD_NAMESPACES = {'gen_history', 'video_insight', 'edit_project', 'ad_project', 'media_asset', 'dh_asset', 'voice_profile', 'creation_asset', 'analysis_correction', 'analysis_candidate', 'creation_template_asset'}


class Reference(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    namespace: str
    id: str = Field(min_length=1, max_length=100, pattern=r'^[A-Za-z0-9_-]+$')
    version: str = Field(min_length=1, max_length=100, pattern=r'^[A-Za-z0-9_.:-]+$')
    storage_scope: Literal['cloud', 'local']
    device_ref: str = Field(default='', max_length=100, pattern=r'^[A-Za-z0-9_-]*$')
    kind: str = Field(default='', max_length=40, pattern=r'^[A-Za-z0-9_-]*$')
    status: str = Field(default='', max_length=40, pattern=r'^[A-Za-z0-9_-]*$')

    @model_validator(mode='after')
    def allowed_domain(self):
        if self.storage_scope == 'local':
            if self.namespace not in LOCAL_NAMESPACES or not self.device_ref:
                raise ValueError('本机引用必须提供允许的本机来源和设备标识')
        elif self.namespace not in CLOUD_NAMESPACES or self.device_ref or not self.id.isdecimal() or int(self.id) < 1:
            raise ValueError('云端引用必须使用允许的来源和规范记录标识')
        else:
            self.id = str(int(self.id))
        return self


def identity(ref):
    source_id = str(int(ref['id'])) if ref['storage_scope'] == 'cloud' else ref['id']
    return (ref['namespace'], source_id, ref['version'], ref['storage_scope'], ref['device_ref'])


def require_project(session, user_id, project_id, allow_archived=False, current_read=False):
    row = session.get(CreationProject, project_id, with_for_update={'read': True} if current_read else None)
    if row is None or row.user_id != user_id:
        raise HTTPException(404, '作品不存在')
    if row.archived_at is not None and not allow_archived:
        raise HTTPException(409, '作品已归档')
    return row


def require_source(session, user_id, ref):
    if ref['storage_scope'] == 'local':
        return None
    from app.core.db import GenHistory, VideoInsightJob, MediaAsset, DhAsset, VoiceProfile
    from app.tools.editor.models import EditProject
    from app.tools.ad_studio.models import AdProject
    classes = {'gen_history': GenHistory, 'video_insight': VideoInsightJob, 'media_asset': MediaAsset, 'dh_asset': DhAsset, 'voice_profile': VoiceProfile, 'edit_project': EditProject, 'ad_project': AdProject, 'creation_asset': CreationAsset}
    if ref['namespace'] in {'analysis_correction', 'analysis_candidate'}:
        from .analysis_models import AnalysisCorrection, AnalysisCandidate
        classes.update(analysis_correction=AnalysisCorrection, analysis_candidate=AnalysisCandidate)
    if ref['namespace'] == 'creation_template_asset':
        from app.tools.creation_templates.models import TemplateAsset
        classes['creation_template_asset'] = TemplateAsset
    row = session.get(classes[ref['namespace']], int(ref['id']))
    if row is None or row.user_id != user_id or getattr(row, 'deleted_at', None) or getattr(row, 'archived_at', None) or getattr(row, 'status', '') == 'deleted':
        raise HTTPException(404, '来源不存在或不可访问')
    # Source tables without immutable version IDs only expose their current record.
    version = '1'
    if ref['namespace'] == 'edit_project':
        version = str(row.rev)
    elif ref['namespace'] == 'video_insight':
        version = str(row.attempt_no)
    elif ref['namespace'] == 'creation_asset':
        version = row.reference['version']
    if ref['version'] != version:
        raise HTTPException(409, '来源版本已变化，请重新选择')
    if ref['namespace'] == 'creation_asset':
        require_source(session, user_id, row.reference)
    return row


def validate_references(session, user_id, refs, selected=None):
    keys = [identity(ref) for ref in refs]
    if len(set(keys)) != len(keys):
        raise HTTPException(422, '重复的来源引用')
    if selected is not None and identity(selected) not in keys:
        raise HTTPException(422, '选定版本必须属于作品引用')
    for ref in refs:
        require_source(session, user_id, ref)


def reference_view(session, user_id, ref):
    local = ref['storage_scope'] == 'local'
    availability = 'device_required' if local else 'available'
    source_reference = None
    reported_trust = None
    source_status = ref.get('status', '') if local else 'unknown'
    source_kind = ref.get('kind', '') if local else ''
    if ref['namespace'] == 'creation_asset':
        asset = session.get(CreationAsset, int(ref['id']))
        if asset is not None and asset.user_id == user_id:
            source_view = reference_view(session, user_id, asset.reference)
            # Keep the existing Reference shape for handoff, but never return
            # client-supplied cloud kind/status as authoritative source metadata.
            source_reference = {key: source_view[key] for key in Reference.model_fields}
            local = asset.reference['storage_scope'] == 'local'
            source_status = source_view['status']
            source_kind = asset.kind
    if ref['storage_scope'] == 'cloud':
        try:
            row = require_source(session, user_id, ref)
            if source_reference is None:
                source_status = getattr(row, 'status', '')
                source_kind = getattr(row, 'kind', '')
                if ref['namespace'] in {'analysis_correction', 'analysis_candidate'}:
                    source_kind, source_status = 'text', 'saved'
                    reported_trust = getattr(row, 'trust', 'source_record')
            if local:
                availability = 'device_required'
        except HTTPException as exc:
            availability = 'changed' if exc.status_code == 409 else 'missing'
    result = {**ref, 'kind': source_kind, 'status': source_status, 'availability': availability, 'trust': reported_trust or ('local_reported' if local else 'source_record')}
    if source_reference:
        result['source_reference'] = source_reference
    return result
