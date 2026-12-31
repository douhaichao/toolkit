"""生成历史的读写：helper（record/update）在独立短事务里落库，调用方无需传 session。"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

from app.core.db import GenHistory, get_session


def _dump(v: Any) -> str:
    """把输入/产物摘要序列化为 JSON 字符串；已是字符串则原样返回。"""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    try:
        return json.dumps(v, ensure_ascii=False)[:20000]
    except (TypeError, ValueError):
        return str(v)[:20000]


def record(user_id: int, kind: str, *, title: str = "", task_ref: str = "",
           status: str = "pending", inputs: Any = None, outputs: Any = None,
           cost: float = 0.0) -> int:
    """新建一条生成历史，返回其 id（供后续 update 回填）。"""
    with get_session() as s:
        row = GenHistory(
            user_id=user_id, kind=kind, mode="official", title=title[:255],
            task_ref=task_ref[:255], status=status,
            inputs_json=_dump(inputs), outputs_json=_dump(outputs), cost=cost,
        )
        s.add(row)
        s.commit()
        s.refresh(row)
        return row.id


def update(hid: int, *, status: Optional[str] = None, outputs: Any = None,
           cost: Optional[float] = None, error: Optional[str] = None,
           task_ref: Optional[str] = None) -> None:
    """回填一条历史；hid 不存在则静默跳过（留痕失败不应阻断主流程）。"""
    if not hid:
        return
    with get_session() as s:
        row = s.get(GenHistory, hid)
        if not row:
            return
        if status is not None:
            row.status = status
        if outputs is not None:
            row.outputs_json = _dump(outputs)
        if cost is not None:
            row.cost = cost
        if error is not None:
            row.error = str(error)[:255]
        if task_ref is not None:
            row.task_ref = str(task_ref)[:255]
        row.updated_at = datetime.utcnow()
        s.add(row)
        s.commit()
