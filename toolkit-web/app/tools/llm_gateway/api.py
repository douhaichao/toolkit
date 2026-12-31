"""Authenticated, task-scoped platform LLM analysis."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from app.core.auth import get_current_user
from app.core.billing import user_level
from app.core.db import User, get_session
from app.tools.llm_gateway import service

router = APIRouter(prefix="/api/llm", tags=["llm"])


class AnalyzeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task: str
    prompt: str = ""
    request: dict | None = None
    # digital_human_prompt 专用：本次图片附件摘要 [{role, note}]，顺序即「图N」编号
    attachments: list[dict] | None = None


@router.post("/analyze")
def analyze(body: AnalyzeIn, user: User = Depends(get_current_user)):
    with get_session() as session:
        if user_level(session, user) not in ("vip", "svip"):
            raise HTTPException(403, "需要有效 VIP 或 SVIP")
    if body.task == "digital_human_prompt":
        try:
            return service.analyze_digital_human(body.prompt, body.attachments)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except service.GatewayError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
    if body.task == "engagement_comments":
        try:
            return service.generate_comments(body.request or {})
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except service.GatewayError as exc:
            raise HTTPException(exc.status, exc.detail) from exc
    raise HTTPException(400, "不支持的大语言模型任务")
