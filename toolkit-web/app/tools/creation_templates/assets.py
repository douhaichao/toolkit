"""Private image files. Paths are constructed only from server-owned identifiers."""
import base64
import hashlib
import io
import re
import uuid
from pathlib import Path
from PIL import Image,ImageOps,UnidentifiedImageError
from fastapi import HTTPException
from app.core.config import settings
from app.tools.creation.references import Reference,require_source
from .models import TemplateAsset
STORAGE_ROOT=(settings.storage_dir/'creation_templates').resolve()
MAX_UPLOAD_BYTES=6*1024*1024

def asset_path(row):
    if not re.fullmatch(r'[a-f0-9]{32}\.png',row.stored_name): raise HTTPException(409,'素材存储标识损坏')
    root=STORAGE_ROOT.resolve();path=(root/str(row.user_id)/row.stored_name).resolve()
    if not path.is_relative_to(root): raise HTTPException(409,'素材路径无效')
    return path

def require_asset(session,user_id,asset_id):
    row=session.get(TemplateAsset,asset_id)
    if not row or row.user_id!=user_id or row.status!='ready': raise HTTPException(404,'版式图片不存在或不可访问')
    return row

def read_template_asset_bytes(session,user_id,asset_id):
    row=require_asset(session,user_id,asset_id)
    try: data=asset_path(row).read_bytes()
    except OSError: raise HTTPException(409,'原图片文件已不可用，请重新关联后预览')
    if 'sha256:'+hashlib.sha256(data).hexdigest()!=row.fingerprint: raise HTTPException(409,'素材字节已变化，请恢复原文件或登记新版本')
    return data

def read_image_reference(session,user_id,reference):
    ref=Reference.model_validate(reference).model_dump()
    source=require_source(session,user_id,ref)
    if ref['namespace']=='creation_asset': return read_image_reference(session,user_id,source.reference)
    if ref['namespace']!='creation_template_asset': raise HTTPException(422,'该来源尚无受支持的图片字节读取适配器；请明确上传有权使用的图片副本')
    return read_template_asset_bytes(session,user_id,int(ref['id']))

def normalize_upload(encoded):
    try: payload=base64.b64decode(encoded,validate=True)
    except (ValueError,TypeError): raise HTTPException(422,'图片必须是有效的 Base64 字节')
    if not payload or len(payload)>MAX_UPLOAD_BYTES: raise HTTPException(422,'上传图片不能为空且不能超过 6 MiB')
    try:
        image=Image.open(io.BytesIO(payload))
        if image.format not in ('PNG','JPEG','WEBP') or getattr(image,'n_frames',1)!=1: raise HTTPException(422,'仅支持静态 PNG/JPEG/WebP 图片')
        if image.width*image.height>16000000 or max(image.size)>8000: raise HTTPException(422,'图片分辨率超过受支持上限')
        image=ImageOps.exif_transpose(image).convert('RGBA');image.load()
        output=io.BytesIO();image.save(output,format='PNG',compress_level=6)
        result=output.getvalue()
        if len(result)>12*1024*1024: raise HTTPException(422,'规范化图片超过 12 MiB，请缩小后重试')
        return result,image.size
    except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError): raise HTTPException(422,'图片内容无法安全解码')

def store_png(session,user_id,name,data,role,usage_note):
    try:
        image=Image.open(io.BytesIO(data));image.load()
        if image.format!='PNG': raise HTTPException(422,'内部产物必须为真实 PNG')
    except (OSError,ValueError): raise HTTPException(422,'图片无法读取')
    row=TemplateAsset(user_id=user_id,name=name,stored_name=uuid.uuid4().hex+'.png',fingerprint='sha256:'+hashlib.sha256(data).hexdigest(),role=role,width=image.width,height=image.height,size=len(data),usage_note=usage_note)
    session.add(row);session.flush();path=asset_path(row)
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as stream:
            session.info.setdefault('ct_new_files',[]).append(path)
            stream.write(data)
    except OSError: raise HTTPException(503,'版式私有存储目录不可写，请联系管理员修复；没有生成完整产物')
    return row

def asset_reference(row):
    return {'namespace':'creation_template_asset','id':str(row.id),'version':'1','storage_scope':'cloud','device_ref':'','kind':'image','status':'ready'}

def asset_view(row):
    return {'id':row.id,'name':row.name,'role':row.role,'reference':asset_reference(row),'fingerprint':row.fingerprint,'width':row.width,'height':row.height,'size':row.size,'usageNote':row.usage_note,'createdAt':row.created_at.isoformat()}

def cleanup_failed_files(session):
    root=STORAGE_ROOT.resolve()
    for path in session.info.pop('ct_new_files',[]):
        resolved=Path(path).resolve()
        if resolved.is_relative_to(root):
            try: resolved.unlink(missing_ok=True)
            except OSError: pass
