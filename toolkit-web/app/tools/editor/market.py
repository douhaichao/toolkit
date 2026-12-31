"""一键成片的过程数据归档 —— 落到仓库根的 `market/`，供官网素材与宣传片复用。

分两层（理由见 market/README.md）：
  - `market/runs/<时间>-<jobId>.json`：纯文本过程记录，几 KB，**入库**
  - `market/assets/<jobId>/`：产物副本，几十 MB，**不入库**（market/.gitignore 排除）

设计约束：
  1. **归档失败绝不能影响出片**。所有写盘都吞异常只记日志 —— 用户花钱是为了拿成片，
     不是为了我们攒素材。
  2. 只写文本，不下载产物。下载 mp4 是可选的运营动作（见 [copy_asset]），
     默认不做，免得每单都多占几十 MB 磁盘和一次带宽。
"""

from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger(__name__)

# app/tools/editor/market.py → 上溯四级到仓库根
_REPO_ROOT = Path(__file__).resolve().parents[3]
RUNS_DIR = _REPO_ROOT / "market" / "runs"
ASSETS_DIR = _REPO_ROOT / "market" / "assets"


def _safe_mkdir(p: Path) -> bool:
    try:
        p.mkdir(parents=True, exist_ok=True)
        return True
    except OSError as e:
        log.warning("market: 建目录失败 %s：%s", p, e)
        return False


def archive_run(job_id: int, record: dict[str, Any]) -> Optional[Path]:
    """把一单的过程记录写成 JSON。返回落盘路径；失败返回 None（不抛）。"""
    if not _safe_mkdir(RUNS_DIR):
        return None
    # 文件名带时间戳，翻目录时按时间排序就是创作顺序
    stamp = datetime.now().strftime("%Y-%m-%dT%H%M")
    path = RUNS_DIR / f"{stamp}-{job_id}.json"
    try:
        payload = {"jobId": job_id, "createdAt": datetime.now().isoformat(timespec="seconds"), **record}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
    except (OSError, TypeError, ValueError) as e:
        # TypeError/ValueError：record 里混进了不可序列化的对象，属于我们自己的 bug，
        # 记日志但不能让它把出片流程带崩
        log.warning("market: 写过程记录失败 job=%s：%s", job_id, e)
        return None


def copy_asset(job_id: int, src: Path, name: str) -> Optional[Path]:
    """把本机已有的产物拷一份到 market/assets/<jobId>/。

    只在运营明确要留物料时调用（默认不调）。src 必须是本机已存在的文件 ——
    这里**不做网络下载**，避免把归档变成一个会失败、会超时、会计费的环节。
    """
    if not src.exists() or not _safe_mkdir(ASSETS_DIR / str(job_id)):
        return None
    dest = ASSETS_DIR / str(job_id) / name
    try:
        shutil.copy2(src, dest)
        return dest
    except OSError as e:
        log.warning("market: 拷贝产物失败 job=%s %s：%s", job_id, name, e)
        return None
