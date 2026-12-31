"""评论工具 SaaS · 匿名邀请公开接口，路由前缀 `/api/public/comment-invitations`。

这是整个产品里唯一不需要登录的入口，因此规则最严：

1. **只认邀请 secret。** 路径参数是随机 bearer secret，服务端比对其 SHA-256 摘要。
   不接受、不返回、也不推断任何 `user_id`。
2. **最小暴露面。** 只回平台、状态、告知版本、材料版本和过期时间。绝不回用户名、
   设备名、账号列表、任务或凭据。
3. **不泄露存在性差异。** 邀请不存在、已过期、已撤销、已完成，对外都是同一种
   「不可继续」的回答，避免把 secret 当枚举探针。

家人在这里能做的只有一件事：完成这一次指定平台的扫码。
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException
from sqlmodel import select

from app.core.db import get_session
from app.tools.comment.models import CommentLoginInvitation
from app.tools.comment.schemas import InvitationAcceptIn, InvitationPublicOut

log = logging.getLogger("comment.public")
router = APIRouter(prefix="/api/public/comment-invitations", tags=["comment-public"])

#: 邀请链接至少 128 位熵，编码后长度远大于此；太短的一律直接拒，不去查库。
MIN_SECRET_LENGTH = 32

#: 对外统一的「不能继续」回答。不区分不存在 / 过期 / 撤销 / 已完成。
_GONE = "邀请无效或已结束"


def digest_of(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _usable(invitation: CommentLoginInvitation) -> bool:
    if invitation.status not in ("created", "waiting_for_device", "waiting_for_scan"):
        return False
    if invitation.expires_at is not None and invitation.expires_at <= datetime.utcnow():
        return False
    return True


def _load(secret: str) -> CommentLoginInvitation:
    if len(secret) < MIN_SECRET_LENGTH:
        raise HTTPException(404, _GONE)
    with get_session() as s:
        invitation = s.exec(
            select(CommentLoginInvitation).where(
                CommentLoginInvitation.secret_digest == digest_of(secret)
            )
        ).first()
    if invitation is None or not _usable(invitation):
        raise HTTPException(404, _GONE)
    return invitation


def _public_out(invitation: CommentLoginInvitation) -> InvitationPublicOut:
    return InvitationPublicOut(
        platform=invitation.platform,
        status=invitation.status,
        notice_version=invitation.notice_version,
        material_version=invitation.material_version,
        expires_at=invitation.expires_at,
    )


@router.get("/{secret}", response_model=InvitationPublicOut)
def read_invitation(secret: str) -> InvitationPublicOut:
    """匿名授权者打开邀请链接看到的内容。"""

    return _public_out(_load(secret))


@router.post("/{secret}/accept", response_model=InvitationPublicOut)
def accept_invitation(secret: str, payload: InvitationAcceptIn) -> InvitationPublicOut:
    """匿名授权者阅读处理告知后点「继续」。

    这里只留痕「读到的是哪个版本的告知」，不改变授权范围，也不返回更多信息。
    真正的二维码材料下发在 Task 3 接入。
    """

    invitation = _load(secret)
    log.info(
        "comment invitation accepted invitation_id=%s notice_version=%s",
        invitation.id,
        payload.notice_version or invitation.notice_version,
    )
    return _public_out(invitation)
