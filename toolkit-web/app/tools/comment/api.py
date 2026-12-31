"""评论工具 SaaS · 受保护接口，路由前缀 `/api/comment`。

**租户边界**：这个 router 的每个 endpoint 都必须 `Depends(get_current_user)`，
并且只能用 `user.id` 作为过滤条件。绝不接受请求体或查询串里的 `user_id`——
客户端提交的属主一律视为不可信输入。

本任务（Task 1）只建立域边界和只读列表；设备绑定、邀请、凭据仓库和任务租约
分别在后续 Task 2/3/5/7 落地。
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select

from app.core.auth import get_current_user
from app.core.db import User, get_session
from app.tools.comment.models import (
    CommentPlatformAccount,
    CommentPlatformCredential,
    CommentClientDevice,
)
from app.tools.comment.schemas import (
    CredentialStatusOut,
    DeviceListOut,
    DeviceOut,
    PlatformAccountListOut,
    PlatformAccountOut,
)

log = logging.getLogger("comment.api")
router = APIRouter(prefix="/api/comment", tags=["comment"])


def _device_out(row: CommentClientDevice) -> DeviceOut:
    return DeviceOut(
        id=row.id,
        device_id=row.device_id,
        name=row.name,
        status=row.status,
        platform=row.platform,
        app_version=row.app_version,
        last_seen_at=row.last_seen_at,
        created_at=row.created_at,
    )


def _account_out(row: CommentPlatformAccount) -> PlatformAccountOut:
    return PlatformAccountOut(
        id=row.id,
        platform=row.platform,
        platform_account_id=row.platform_account_id,
        display_name=row.display_name,
        avatar_url=row.avatar_url,
        note=row.note,
        status=row.status,
        session_state=row.session_state,
        credential_version=row.credential_version,
        authorized_at=row.authorized_at,
        created_at=row.created_at,
    )


@router.get("/devices", response_model=DeviceListOut)
def list_devices(user: User = Depends(get_current_user)) -> DeviceListOut:
    """当前用户绑定的桌面客户端。已撤销的设备保留在列表里，状态如实显示。"""

    with get_session() as s:
        rows = s.exec(
            select(CommentClientDevice)
            .where(CommentClientDevice.user_id == user.id)
            .order_by(CommentClientDevice.id.desc())
        ).all()
    return DeviceListOut(devices=[_device_out(row) for row in rows])


@router.get("/accounts", response_model=PlatformAccountListOut)
def list_accounts(user: User = Depends(get_current_user)) -> PlatformAccountListOut:
    """当前用户授权过的平台账号。已删除的账号不在列表里。"""

    with get_session() as s:
        rows = s.exec(
            select(CommentPlatformAccount)
            .where(CommentPlatformAccount.user_id == user.id)
            .where(CommentPlatformAccount.status != "deleted")
            .order_by(CommentPlatformAccount.id.desc())
        ).all()
    return PlatformAccountListOut(accounts=[_account_out(row) for row in rows])


@router.get("/accounts/{account_id}/credentials", response_model=list[CredentialStatusOut])
def list_credential_status(
    account_id: int, user: User = Depends(get_current_user)
) -> list[CredentialStatusOut]:
    """凭据的**状态**，不是凭据本身。

    这里永远不会返回密文——管理员也不行。取用密文是设备专属接口的事（Task 5），
    要同时校验用户会话和设备身份。
    """

    with get_session() as s:
        account = s.get(CommentPlatformAccount, account_id)
        # 先确认属主再回答，避免用 404/403 的差异探测别人有没有这个账号。
        if account is None or account.user_id != user.id:
            raise HTTPException(404, "账号不存在")
        rows = s.exec(
            select(CommentPlatformCredential)
            .where(CommentPlatformCredential.account_id == account_id)
            .order_by(CommentPlatformCredential.id.desc())
        ).all()

    return [
        CredentialStatusOut(
            credential_type=row.credential_type,
            version=row.version,
            key_version=row.key_version,
            health=row.health,
            is_current=row.is_current,
            verified_at=row.verified_at,
            created_at=row.created_at,
        )
        for row in rows
    ]
