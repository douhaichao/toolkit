"""二创素材存储与管理：落盘 / 从下载历史导入 / 列表 / 删除 / 过期清理。

素材文件落在 settings.media_dir，内部随机命名（hash.ext），不暴露原始路径；
预览走带 token 的接口（见 api.py）。所有查询均按 user_id 隔离，用户只看得到自己的素材。
"""
from __future__ import annotations

import json
import secrets
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from sqlmodel import select

from app.core.config import settings
from app.core.db import CollectTask, MediaAsset, get_session

# 允许上传/导入的视频扩展名（小写）
ALLOWED_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}


def new_stored_name(ext: str) -> str:
    """生成内部落盘文件名（随机 hash + 规范化扩展名）。"""
    ext = (ext or "").lower()
    if ext not in ALLOWED_EXT:
        ext = ".mp4"
    return f"{secrets.token_hex(16)}{ext}"


def target_path(stored_name: str) -> Path:
    return settings.media_dir / stored_name


def probe_duration(path: Path) -> float:
    """用 ffprobe 探测视频时长（秒）；ffprobe 不可用或失败时返回 0（不阻断上传）。"""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        data = json.loads(out.stdout or "{}")
        return round(float(data.get("format", {}).get("duration") or 0.0), 2)
    except Exception:  # noqa: BLE001  ffprobe 缺失/超时/非法输出都视为未知时长
        return 0.0


def user_asset_count(user_id: int) -> int:
    with get_session() as s:
        return len(s.exec(
            select(MediaAsset.id).where(MediaAsset.user_id == user_id,
                                        MediaAsset.status == "ready")
        ).all())


def list_assets(user_id: int, limit: int = 100) -> list[MediaAsset]:
    with get_session() as s:
        return s.exec(
            select(MediaAsset).where(MediaAsset.user_id == user_id,
                                     MediaAsset.status == "ready")
            .order_by(MediaAsset.id.desc()).limit(min(max(limit, 1), 200))
        ).all()


def get_asset(user_id: int, asset_id: int) -> Optional[MediaAsset]:
    with get_session() as s:
        a = s.get(MediaAsset, asset_id)
        if not a or a.user_id != user_id or a.status != "ready":
            return None
        return a


def register_upload(user_id: int, filename: str, stored_name: str,
                    size: int, duration: float) -> MediaAsset:
    with get_session() as s:
        a = MediaAsset(user_id=user_id, source="upload", filename=filename[:255],
                       stored_name=stored_name, size=size, duration=duration)
        s.add(a); s.commit(); s.refresh(a)
        return a


def importable_tasks(user_id: int, limit: int = 50) -> list[CollectTask]:
    """可导入为素材的下载历史：本人、已成功、有成品文件的采集任务。"""
    with get_session() as s:
        rows = s.exec(
            select(CollectTask).where(CollectTask.user_id == user_id,
                                      CollectTask.status == "success")
            .order_by(CollectTask.id.desc()).limit(min(max(limit, 1), 200))
        ).all()
    out = []
    for t in rows:
        p = _task_file_path(t)
        if p and p.exists():
            out.append(t)
    return out


def _task_file_path(t: CollectTask) -> Optional[Path]:
    """CollectTask 成品在 storage_dir/{hash}.mp4（download 形如 /download/{hash}.mp4）。"""
    if not t.download:
        return None
    name = t.download.split("/")[-1]
    if not name:
        return None
    return settings.storage_dir / name


def import_from_task(user_id: int, task_id: int) -> tuple[Optional[MediaAsset], str]:
    """把一条下载历史成品复制为二创素材。返回 (asset, error)；成功时 error 为空。

    复制而非引用：避免下载记录清理/删除后素材失效，代价是多占一份磁盘（有 TTL 清理兜底）。
    """
    with get_session() as s:
        t = s.get(CollectTask, task_id)
        if not t or t.user_id != user_id:
            return None, "下载记录不存在"
        if t.status != "success":
            return None, "该下载任务未成功完成"
        src = _task_file_path(t)
        if not src or not src.exists():
            return None, "成品文件不存在或已被清理"
        ext = src.suffix.lower() or ".mp4"
        stored = new_stored_name(ext)
        dest = target_path(stored)
        try:
            shutil.copyfile(src, dest)
        except OSError as e:
            return None, f"导入失败：{e}"
        size = dest.stat().st_size
        duration = probe_duration(dest)
        a = MediaAsset(user_id=user_id, source="import", origin_task_id=t.id,
                       filename=(t.filename or t.title or src.name)[:255],
                       stored_name=stored, size=size, duration=duration)
        s.add(a); s.commit(); s.refresh(a)
        return a, ""


def delete_asset(user_id: int, asset_id: int) -> bool:
    """软删除素材记录并移除落盘文件；未完成的关联任务由上层判定失效。"""
    with get_session() as s:
        a = s.get(MediaAsset, asset_id)
        if not a or a.user_id != user_id or a.status != "ready":
            return False
        a.status = "deleted"
        s.add(a); s.commit()
        _unlink_quietly(target_path(a.stored_name))
        return True


def cleanup(ttl_hours: Optional[int] = None) -> int:
    """清理超过保留期的素材（删除文件 + 标记 deleted）。返回清理条数。供运维/调度调用。"""
    ttl = settings.media_ttl_hours if ttl_hours is None else ttl_hours
    if ttl <= 0:
        return 0
    cutoff = datetime.utcnow() - timedelta(hours=ttl)
    n = 0
    with get_session() as s:
        rows = s.exec(
            select(MediaAsset).where(MediaAsset.status == "ready",
                                     MediaAsset.created_at < cutoff)
        ).all()
        for a in rows:
            a.status = "deleted"
            s.add(a)
            _unlink_quietly(target_path(a.stored_name))
            n += 1
        s.commit()
    return n


def _unlink_quietly(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
