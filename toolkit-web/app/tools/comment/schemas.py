"""评论工具 SaaS 的对外 DTO。

这一层是秘密外泄的最后一道闸门：**任何 response schema 都不得出现**
`ciphertext`、`secret_digest`、设备私钥、邀请明文 secret 或平台 Cookie/Token。
凭据只以「类型 + 版本 + 健康状态 + 时间」的形式对外描述。

匿名邀请页的 DTO 额外受限：不含 `user_id`、用户名、账号列表或任何能反查 SaaS
身份的字段——家人只应看到「哪个平台、要做什么、什么时候过期」。
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

Platform = Literal["toutiao", "xiaohongshu", "douyin"]
DeviceStatus = Literal["pending", "active", "revoked"]


# ---- 设备 -------------------------------------------------------------


class DeviceOut(BaseModel):
    """设备列表项。公钥可以外露（本来就是公开的一半），私钥永远在客户端。"""

    id: int
    device_id: str
    name: str
    status: DeviceStatus
    platform: str = "windows"
    app_version: str = ""
    last_seen_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class DeviceListOut(BaseModel):
    devices: list[DeviceOut] = Field(default_factory=list)


class DeviceRenameIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)


# ---- 平台账号与凭据 ---------------------------------------------------


class PlatformAccountOut(BaseModel):
    """平台账号元数据。

    `credential_version` 只是一个计数：客户端据此判断本地缓存是否落后，
    它不泄露凭据内容本身。
    """

    id: int
    platform: Platform
    platform_account_id: Optional[str] = None
    display_name: str
    avatar_url: str = ""
    note: str = ""
    status: str = "active"
    session_state: str = "unknown"
    credential_version: int = 0
    authorized_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class PlatformAccountListOut(BaseModel):
    accounts: list[PlatformAccountOut] = Field(default_factory=list)


class CredentialStatusOut(BaseModel):
    """凭据的**状态**，不是凭据。管理界面只能看到这些。"""

    credential_type: str
    version: int
    key_version: str = ""
    health: str = "unverified"
    is_current: bool = True
    verified_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


# ---- 匿名邀请（公开端，最小暴露面）-----------------------------------


class InvitationPublicOut(BaseModel):
    """匿名授权者能看到的全部内容。

    刻意不含 user_id、用户名、设备名、账号列表或任务信息——邀请页只是一次性的
    扫码窗口，不是控制台的入口。
    """

    platform: Platform
    status: str
    #: 处理告知的版本号，前端据此展示对应版本的告知文案。
    notice_version: str = ""
    #: 二维码材料版本；刷新后旧材料立即失效，前端据此判断要不要重取。
    material_version: int = 0
    expires_at: Optional[datetime] = None


class InvitationAcceptIn(BaseModel):
    """匿名授权者点「我已阅读并继续」时回传所读告知版本，用于留痕。"""

    notice_version: str = Field(default="", max_length=32)


__all__ = [
    "CredentialStatusOut",
    "DeviceListOut",
    "DeviceOut",
    "DeviceRenameIn",
    "DeviceStatus",
    "InvitationAcceptIn",
    "InvitationPublicOut",
    "Platform",
    "PlatformAccountListOut",
    "PlatformAccountOut",
]
