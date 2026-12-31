"""分段产物缓存：段哈希 → 已渲染文件。

用户改第 3 段，只有第 3 段重渲，其余命中缓存 —— 这既省服务器成本，也让
「改一个字重新导出」从难以接受变得可接受（design §4）。

放本地磁盘即可：中间产物只在「同一用户短时间内反复导出」时有复用价值，
跨机共享的收益远不抵引入对象存储往返的开销。容量按 LRU 上限收着。
"""
from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path
from typing import Optional

from app.core.config import settings

log = logging.getLogger("editor.cache")

MAX_BYTES = 8 * 1024 ** 3        # 缓存总量上限 8G，超了按最久未用淘汰
MAX_AGE_SECONDS = 7 * 86400      # 超过 7 天的段直接丢（EDL 早改了，命中率极低）


def cache_dir() -> Path:
    """缓存目录。

    两条硬要求：
    1. **必须落在挂载卷里**（`storage_dir` = ./data/exports，docker-compose 把 ./data 挂了卷）。
       曾经写成 `getattr(settings, "export_dir", "") or "."` —— 而 Settings 里**根本没有
       export_dir 这个字段**，于是静默回落到进程 CWD（容器里就是 /app），
       段缓存/中间产物/成片全写进容器可写层：overlay 撑满后整个容器不可用，
       且每次重新部署缓存全丢、LRU 复用从未生效。**不要再用 getattr 兜底配置名**，
       写错就该在启动时炸出来。
    2. **必须是绝对路径** —— 命中的段路径会进 concat 列表，而 concat demuxer 会按列表
       文件所在目录再解析一次相对路径，不绝对化就找不到文件。
    """
    base = (settings.storage_dir / "_render_cache").resolve()
    base.mkdir(parents=True, exist_ok=True)
    return base


def lookup(key: str) -> Optional[Path]:
    """命中返回文件路径并刷新访问时间（LRU 用），未命中返回 None。"""
    if not key:
        return None
    p = cache_dir() / f"{key}.mp4"
    if not p.exists() or p.stat().st_size == 0:
        return None
    try:
        p.touch()                 # 刷新 mtime = 最近使用
    except OSError:
        pass
    return p


def store(key: str, src: Path) -> Optional[Path]:
    """把段产物复制进缓存。失败只记日志——缓存写不进去不该让渲染失败。"""
    if not key:
        return None
    try:
        dst = cache_dir() / f"{key}.mp4"
        if dst.exists():
            return dst
        tmp = dst.with_suffix(".tmp")
        shutil.copyfile(src, tmp)
        tmp.replace(dst)          # 原子落位，避免读到写了一半的文件
        return dst
    except OSError as e:
        log.warning("段缓存写入失败（不影响渲染）：%s", e)
        return None


def sweep() -> dict:
    """清理：先按年龄丢，再按 LRU 压到容量上限内。供每日维护任务调用。"""
    d = cache_dir()
    files = []
    for p in d.glob("*.mp4"):
        try:
            st = p.stat()
        except OSError:
            continue
        files.append((st.st_mtime, st.st_size, p))

    now = time.time()
    removed = freed = 0
    keep: list[tuple[float, int, Path]] = []
    for mtime, size, p in files:
        if now - mtime > MAX_AGE_SECONDS:
            try:
                p.unlink()
                removed += 1
                freed += size
            except OSError:
                pass
        else:
            keep.append((mtime, size, p))

    keep.sort()                                   # 最久未用排前面
    total = sum(s for _m, s, _p in keep)
    while total > MAX_BYTES and keep:
        mtime, size, p = keep.pop(0)
        try:
            p.unlink()
            removed += 1
            freed += size
            total -= size
        except OSError:
            break
    return {"removed": removed, "freed_mb": round(freed / 1024 ** 2, 1),
            "remaining_mb": round(total / 1024 ** 2, 1)}
