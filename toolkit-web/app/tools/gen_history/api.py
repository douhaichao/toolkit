"""生成历史查询接口：GET /api/gen-history（仅本人，新→旧，可按 kind 过滤）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select
from sqlalchemy import func

from app.core.auth import get_current_user
from app.core.i18n import translate
from app.core.db import GenHistory, User, get_session
from app.tools.gen_history import store as gh_store

router = APIRouter(prefix="/api", tags=["gen-history"])


def _row(r: GenHistory) -> dict:
    return {
        "id": r.id, "kind": r.kind, "title": r.title, "status": r.status,
        "task_ref": r.task_ref, "inputs": r.inputs_json, "outputs": r.outputs_json,
        "cost": round(r.cost or 0.0, 2), "error": translate(r.error),
        "created_at": r.created_at.strftime("%Y-%m-%d %H:%M:%S") if r.created_at else "",
    }


@router.get("/gen-history")
def list_gen_history(limit: int = 20, offset: int = 0, kind: str = "",
                     user: User = Depends(get_current_user)):
    """本人生成历史（新→旧）。kind 非空则只返回该类（如 t2v / title-topics）。"""
    limit = min(max(int(limit or 20), 1), 100)
    offset = max(int(offset or 0), 0)
    with get_session() as s:
        cond = [GenHistory.user_id == user.id]
        if kind:
            cond.append(GenHistory.kind == kind)
        total = s.exec(select(func.count(GenHistory.id)).where(*cond)).one()
        rows = s.exec(
            select(GenHistory).where(*cond)
            .order_by(GenHistory.id.desc()).offset(offset).limit(limit)
        ).all()
        return {"rows": [_row(r) for r in rows], "total": int(total),
                "limit": limit, "offset": offset}


class HistoryCreateIn(BaseModel):
    kind: str
    title: str = ""
    task_ref: str = ""
    status: str = "running"
    inputs: str = ""          # 输入摘要（前端已序列化为字符串）
    outputs: str = ""
    cost: float = 0.0


class HistoryUpdateIn(BaseModel):
    status: str | None = None
    outputs: str | None = None
    cost: float | None = None
    error: str | None = None
    task_ref: str | None = None


@router.post("/gen-history")
def create_gen_history(body: HistoryCreateIn, user: User = Depends(get_current_user)):
    """功能页提交时留痕：新建一条本人历史，返回 id（供后续 PATCH 回填终态/产物）。

    历史仅作展示，cost 为冗余留痕；权威账单在 WalletTransaction。
    """
    hid = gh_store.record(user.id, body.kind, title=body.title, task_ref=body.task_ref,
                          status=body.status, inputs=body.inputs, outputs=body.outputs,
                          cost=body.cost)
    return {"id": hid}


@router.patch("/gen-history/{hid}")
def update_gen_history(hid: int, body: HistoryUpdateIn, user: User = Depends(get_current_user)):
    """回填历史终态/产物；仅本人可改，越权 404。"""
    with get_session() as s:
        row = s.get(GenHistory, hid)
        if not row or row.user_id != user.id:
            raise HTTPException(404, "记录不存在")
    gh_store.update(hid, status=body.status, outputs=body.outputs, cost=body.cost,
                    error=body.error, task_ref=body.task_ref)
    return {"ok": True}
