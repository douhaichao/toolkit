"""Authorized exact-byte previews/exports for saved output and cover versions."""
import hashlib
import mimetypes
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from app.core.auth import get_current_user
from app.core.db import User, get_session
from app.core.config import settings
from app.core import public_store
from app.core.billing import user_level
from .models import CreationAsset
from .references import require_source
from .outputs import require_output, verify_cloud_output_source
from .delivery import require_package, bundle_view

router = APIRouter(prefix='/api/v1/creation', tags=['creation-files'])


def read_output_asset(session, user, asset, *, download):
    reference = asset['reference']
    row = require_source(session, user.id, reference)
    while isinstance(row, CreationAsset):
        reference = row.reference
        row = require_source(session, user.id, reference)
    if reference['storage_scope'] == 'local':
        raise HTTPException(409, '这份文件只在原设备，服务器不会读取本机路径')
    if reference['namespace'] == 'creation_template_asset' and download and user_level(session, user) != 'svip':
        raise HTTPException(403, '版式下载需开通会员；当前仍可在线预览')
    evidence = verify_cloud_output_source(session, user.id, reference)
    if evidence['fingerprint'] != asset['fingerprint'] or evidence['mediaKind'] != asset['mediaKind']:
        raise HTTPException(409, '输出文件已变化，请恢复原版本后继续')
    if reference['namespace'] == 'media_asset':
        root = Path(settings.media_dir).resolve()
        path = (root / row.stored_name).resolve()
        if not path.is_relative_to(root) or path == root:
            raise HTTPException(409, '原工具存储位置无效')
        data, filename = path.read_bytes(), f'output-{row.id}{path.suffix.lower()}'
    elif reference['namespace'] == 'dh_asset':
        data, filename = public_store.read_rel(row.oss_path), f'output-{row.id}{Path(row.oss_path).suffix}'
    elif reference['namespace'] == 'creation_template_asset':
        from app.tools.creation_templates.assets import read_template_asset_bytes
        data, filename = read_template_asset_bytes(session, user.id, row.id), f'page-{row.id}.png'
    else:
        raise HTTPException(422, '请在原工具通过下载权限检查后继续')
    if 'sha256:' + hashlib.sha256(data).hexdigest() != asset['fingerprint']:
        raise HTTPException(409, '读取期间文件变化，请重试核对原版本')
    return data, Path(filename).name


def file_response(session, user, asset, download):
    try:
        data, filename = read_output_asset(session, user, asset, download=download)
    except HTTPException:
        raise
    except (OSError, ValueError):
        raise HTTPException(409, '原输出文件暂不可读取') from None
    return Response(data, media_type=mimetypes.guess_type(filename)[0] or 'application/octet-stream', headers={
        'Content-Disposition': f"{'attachment' if download else 'inline'}; filename*=UTF-8''{quote(filename)}",
        'X-Content-SHA256': asset['fingerprint'], 'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, no-store',
    })


@router.get('/projects/{project_id}/outputs/{output_id}/files/{index}')
def output_file(project_id: int, output_id: int, index: int, download: bool = Query(False), user: User = Depends(get_current_user)):
    with get_session() as session:
        output = require_output(session, user.id, project_id, output_id)
        assets = output.snapshot['assets']
        if index < 0 or index >= len(assets):
            raise HTTPException(404, '输出文件不存在')
        return file_response(session, user, assets[index], download)


@router.get('/projects/{project_id}/delivery-packages/{package_id}/cover-file')
def cover_file(project_id: int, package_id: int, download: bool = Query(False), user: User = Depends(get_current_user)):
    with get_session() as session:
        bundle = bundle_view(session, user.id, require_package(session, user.id, project_id, package_id))
        asset = bundle.get('coverAsset')
        if not asset:
            raise HTTPException(404, '该交付版本没有独立封面文件')
        return file_response(session, user, asset, download)
