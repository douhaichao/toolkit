"""MediaManager：把导出的成品组织化归档（设计方案 §3.8）。

目录结构：downloads/{platform}/{author}/{safe_title}-{shorthash}.mp4
职责：文件命名、按平台/作者分类、MD5 去重、返回相对路径与友好文件名。
内部仍保留 storage_dir 的哈希缓存（带 token 的安全下载）；本模块额外产出
一份「人类可读、按作者归类」的附件，便于批量管理与后台下载。
"""
from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

from app.core.config import settings

# 平台目录用英文（避免 OSS 对象名含中文导致的编码/乱码困扰）
_PLATFORM_DIR = {
    "video-download": "shipinhao",
    "xhs": "xiaohongshu",
    "douyin": "douyin",
    "bilibili": "bilibili",
    "kuaishou": "kuaishou",
    "tiktok": "tiktok",
}

try:  # 汉字转拼音；未安装时降级为「哈希兜底」，仍保证纯 ASCII、不产生乱码
    from pypinyin import lazy_pinyin as _lazy_pinyin
except ImportError:  # pragma: no cover
    _lazy_pinyin = None


def _slug(name: str, fallback: str, limit: int = 60) -> str:
    """把任意文本清洗成纯 ASCII 的路径片段（[a-z0-9-]）。

    中文 → 拼音（如「小红书」→ xiao-hong-shu）；英文/数字原样保留并转小写；
    emoji 等无法转写的字符被丢弃。全丢空时用原文哈希兜底，保证唯一且可用作对象名。
    """
    raw = (name or "").strip()
    if not raw:
        return fallback
    tokens = _lazy_pinyin(raw) if _lazy_pinyin else [raw]
    text = "-".join(tokens).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)       # 非字母数字统一成连字符
    text = re.sub(r"-{2,}", "-", text).strip("-")
    if not text:                                   # 纯 emoji / 无库时的中文 → 哈希兜底
        text = "x" + hashlib.md5(raw.encode("utf-8")).hexdigest()[:8]
    return text[:limit].strip("-") or fallback


def _md5_file(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def archive(platform: str, src_path: Path, *, title: str = "", author: str = "",
            ext: str = "mp4") -> dict:
    """把 src_path 复制/归档到组织化目录，MD5 去重。

    返回 {rel_path, filename, abs_path, dedup}。
    """
    plat_dir = _PLATFORM_DIR.get(platform, platform or "other")
    author_dir = _slug(author, "unknown", 40)
    base = settings.download_dir / plat_dir / author_dir
    base.mkdir(parents=True, exist_ok=True)

    digest = _md5_file(src_path)
    short = digest[:8]
    filename = f"{_slug(title, platform)}-{short}.{ext}"
    dst = base / filename

    dedup = False
    if dst.exists() and dst.stat().st_size == src_path.stat().st_size:
        dedup = True  # 已归档，跳过复制
    else:
        # 同作者下若已存在相同 MD5 的文件则去重
        existing = next((p for p in base.glob(f"*-{short}.{ext}") if p.exists()), None)
        if existing:
            dst = existing
            filename = existing.name
            dedup = True
        else:
            shutil.copy2(src_path, dst)

    rel = dst.relative_to(settings.download_dir).as_posix()

    # dev（无 OSS 挂载）：把归档文件直传到 configured storage 桶的 file/{rel}，让公网直链可解析。
    #   prod 的 download_dir 本身就是 /mnt/oss/file 挂载，复制进去即公网可读，无需再传。
    #   download_domain 已含 /file，故对象 key 也带 file/ 前缀，二者拼出的 URL 与 prod 一致。
    #   非致命：失败仅令 archived_url 暂不可用，本地仍可经 app 的 /download token 下载。
    if not settings.is_prod and not dedup:
        try:
            from app.core import oss
            if oss.is_configured():
                oss.upload_file(dst, f"file/{rel}")
        except Exception:  # noqa: BLE001
            pass

    return {"rel_path": rel, "filename": filename, "abs_path": str(dst), "dedup": dedup}
