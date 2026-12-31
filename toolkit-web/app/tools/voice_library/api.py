"""音色库接口（/api/voice-library/*）：样本上传(永久 OSS) + CRUD + 复刻(代理扣费)。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlmodel import select, func

from app.core import public_store
from app.core.auth import get_current_user
from app.core.db import User, VoiceProfile, get_session

router = APIRouter(prefix="/api/voice-library", tags=["voice-library"])

# 音色复刻/合成共用模型（须与 TTS 合成端一致，见桌面 modelCatalog TTS_MODEL）
TTS_MODEL = "cosyvoice-v3.5-flash"
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".amr"}
MAX_MB = 30


def _view(v: VoiceProfile) -> dict:
    return {"id": v.id, "name": v.name, "sample_url": v.sample_url,
            "voice_id": v.voice_id, "enrolled": bool(v.voice_id),
            "status": v.status, "error": v.error,
            "created_at": v.created_at.strftime("%Y-%m-%d %H:%M:%S") if v.created_at else ""}


@router.get("")
def list_voices(limit: int = 50, offset: int = 0, user: User = Depends(get_current_user)):
    """本人音色列表（新→旧）。"""
    limit = min(max(int(limit or 50), 1), 100)
    offset = max(int(offset or 0), 0)
    with get_session() as s:
        total = s.exec(select(func.count(VoiceProfile.id))
                       .where(VoiceProfile.user_id == user.id)).one()
        rows = s.exec(select(VoiceProfile).where(VoiceProfile.user_id == user.id)
                      .order_by(VoiceProfile.id.desc()).offset(offset).limit(limit)).all()
        return {"rows": [_view(r) for r in rows], "total": int(total),
                "limit": limit, "offset": offset}


@router.post("/samples")
async def upload_sample(file: UploadFile = File(...), name: str = Form(""),
                        user: User = Depends(get_current_user)):
    """上传音色样本到**永久** OSS（xiats/voice/{user_id}/{id}.ext）并建音色条目。

    不走 24h 临时区（ephemeral-upload）——样本需长期复用于复刻/合成，落临时区会过期失效。
    """
    if not public_store.is_configured():
        raise HTTPException(501, "服务器未配置公网附件存储（download 域名 / OSS），暂无法保存音色样本")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in AUDIO_EXT:
        raise HTTPException(422, f"不支持的音频类型：{ext or '未知'}（支持 {'/'.join(sorted(AUDIO_EXT))}）")
    data = await file.read()
    await file.close()
    if not data:
        raise HTTPException(422, "空文件")
    if len(data) > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"样本超过大小上限（{MAX_MB}MB）")

    nm = (name or Path(file.filename or "").stem or "我的音色").strip()[:80]
    # 先建条目拿 id，再用 id 命名永久对象，回填直链。
    with get_session() as s:
        row = VoiceProfile(user_id=user.id, name=nm, target_model=TTS_MODEL, status="sample_ready")
        s.add(row); s.commit(); s.refresh(row)
        vid = row.id
    try:
        saved = public_store.save_bytes(data, "xiats", "voice", str(user.id), f"{vid}{ext}")
    except Exception as e:  # noqa: BLE001
        with get_session() as s:   # 上传失败：回滚条目，避免留空壳
            r = s.get(VoiceProfile, vid)
            if r:
                s.delete(r); s.commit()
        raise HTTPException(502, f"样本上传失败：{str(e)[:200]}")
    with get_session() as s:
        r = s.get(VoiceProfile, vid)
        r.sample_oss_path = saved["rel"]
        r.sample_url = saved["url"]
        r.updated_at = datetime.utcnow()
        s.add(r); s.commit(); s.refresh(r)
        return _view(r)


@router.post("/{vid}/enroll")
def enroll_voice(vid: int, user: User = Depends(get_current_user)):
    """复刻音色：已缓存 voice_id 则幂等直返（不再复刻、不再计费）；否则走代理声音复刻并缓存。"""
    with get_session() as s:
        row = s.get(VoiceProfile, vid)
        if not row or row.user_id != user.id:
            raise HTTPException(404, "音色不存在")
        if row.voice_id:
            return {"voice_id": row.voice_id, "cached": True, "cost": 0.0}
        if not row.sample_url:
            raise HTTPException(400, "样本未就绪")
        sample_url = row.sample_url

    # 复用已就绪的代理声音复刻端点（含钱包预扣/结算/失败退款）。
    from app.tools.ai_proxy.api import proxy_voice_enroll, EnrollIn
    try:
        res = proxy_voice_enroll(EnrollIn(sample_url=sample_url, target_model=TTS_MODEL), user)
    except HTTPException as e:
        with get_session() as s:
            r = s.get(VoiceProfile, vid)
            if r:
                r.status = "failed"; r.error = str(e.detail)[:255]; r.updated_at = datetime.utcnow()
                s.add(r); s.commit()
        raise
    with get_session() as s:
        r = s.get(VoiceProfile, vid)
        r.voice_id = res.get("voice_id", "")
        r.status = "enrolled"; r.error = ""; r.target_model = TTS_MODEL
        r.updated_at = datetime.utcnow()
        s.add(r); s.commit()
    return {"voice_id": res.get("voice_id", ""), "cached": False,
            "cost": res.get("cost", 0.0), "total_balance": res.get("total_balance")}


@router.delete("/{vid}")
def delete_voice(vid: int, user: User = Depends(get_current_user)):
    """删除音色条目（仅本人）。永久 OSS 样本对象保留（configured storage 无删除 API，成本极低），幂等。"""
    with get_session() as s:
        row = s.get(VoiceProfile, vid)
        if not row or row.user_id != user.id:
            raise HTTPException(404, "音色不存在")
        s.delete(row); s.commit()
    return {"ok": True}
