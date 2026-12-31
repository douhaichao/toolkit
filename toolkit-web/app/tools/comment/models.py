"""评论工具 SaaS 域模型（`comment_*` 七张表）。

对应 OpenSpec change：connect-comment-saas-identity / add-platform-login-invitations /
add-remote-platform-credential-vault / add-desktop-credential-sync /
add-remote-interaction-orchestration，总设计见
`toolkit-comment/docs/superpowers/specs/2026-09-05-hybrid-saas-platform-accounts-design.md`。

安全约定（写在最前面，改这个文件时先读）：

1. **租户边界只能来自认证上下文。** 所有查询按当前登录用户的 `user_id` 过滤；
   绝不接受请求体里的 `user_id` 作为授权依据。
2. **不落明文秘密。** 平台 Cookie/Token 只以 AES-256-GCM 信封密文存在
   `comment_platform_credentials.ciphertext`；邀请链接只存 SHA-256 摘要；
   设备只存公钥。数据库、日志、备份、普通 DTO 都不得出现明文。
3. **不按昵称合并账号。** 取不到平台稳定 ID 时 `platform_account_id` 存 NULL，
   允许同一用户同平台存在多个待命名槽位——昵称重名不代表是同一个人。

表名统一 `comment_` 前缀，避免与 toolkit-web 既有的用户、订单和其他工具表冲突。
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlmodel import Field, SQLModel

# 长文本：MySQL 用 LONGTEXT（凭据信封 base64 后可能超 64KB），其它方言回落 TEXT。
_LONGTEXT = Text().with_variant(LONGTEXT, "mysql")

#: 接入顺序固定：今日头条 → 小红书 → 抖音。
PLATFORMS = ("toutiao", "xiaohongshu", "douyin")

DEVICE_STATUSES = ("pending", "active", "revoked")
INVITATION_STATUSES = (
    "created",
    "waiting_for_device",
    "waiting_for_scan",
    "completed",
    "expired",
    "revoked",
    "failed",
)
BATCH_STATUSES = ("draft", "confirmed", "running", "completed", "cancelled")
TASK_STATUSES = (
    "draft",
    "ready",
    "leased",
    "running",
    "waiting_for_user",
    "submitted",
    "succeeded",
    "failed",
    "skipped",
    "cancelled",
    "unknown",
)
#: 提交之后失联一律是 unknown，不得重新派发（见总设计「远程任务执行」）。
NON_REDISPATCHABLE_STATUSES = ("submitted", "succeeded", "unknown")


class CommentClientDevice(SQLModel, table=True):
    """已绑定的桌面客户端。

    只保存 Ed25519 **公钥**；私钥留在客户端的系统安全凭据存储里，服务端永远拿不到。
    撤销后立即拒绝新的敏感请求，客户端下次心跳收到撤销并清理本地远程凭据缓存。
    """

    __tablename__ = "comment_client_devices"
    __table_args__ = (
        UniqueConstraint("device_id", name="uk_comment_device_id"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    device_id: str = Field(max_length=64)
    public_key: str = Field(default="", max_length=128)  # base64 Ed25519 公钥
    name: str = Field(default="", max_length=128)
    status: str = Field(default="pending", max_length=16, index=True)
    platform: str = Field(default="windows", max_length=16)
    app_version: str = Field(default="", max_length=32)
    last_seen_at: Optional[datetime] = Field(default=None)
    revoked_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class CommentPlatformAccount(SQLModel, table=True):
    """平台账号元数据（非敏感）。凭据本体在 `comment_platform_credentials`。"""

    __tablename__ = "comment_platform_accounts"
    __table_args__ = (
        # 取不到稳定 ID 时 platform_account_id 为 NULL；SQL 的 NULL 互不相等，
        # 因此多个待命名槽位可以共存，正是我们要的语义。
        UniqueConstraint(
            "user_id", "platform", "platform_account_id",
            name="uk_comment_account_owner_platform_id",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    platform: str = Field(max_length=32, index=True)
    platform_account_id: Optional[str] = Field(default=None, max_length=128)
    display_name: str = Field(default="", max_length=128)
    avatar_url: str = Field(default="", max_length=1024)
    note: str = Field(default="", max_length=255)
    status: str = Field(default="active", max_length=16, index=True)  # active/paused/deleted
    session_state: str = Field(default="unknown", max_length=24)
    #: 当前有效凭据版本；0 表示还没有任何凭据入库。
    credential_version: int = Field(default=0)
    authorized_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class CommentPlatformCredential(SQLModel, table=True):
    """版本化的凭据信封。

    每行是一个 AES-256-GCM 密文；附加认证数据固定包含用户 ID、账号 ID、凭据类型、
    凭据版本和信封版本，防止把密文从一个用户/账号搬到另一个下面解密。
    """

    __tablename__ = "comment_platform_credentials"
    __table_args__ = (
        UniqueConstraint(
            "account_id", "credential_type", "version",
            name="uk_comment_credential_account_type_version",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    account_id: int = Field(index=True)
    credential_type: str = Field(max_length=32)  # cookie / token
    version: int = Field(default=1)
    #: base64(nonce || ciphertext || tag)。绝不存明文。
    ciphertext: str = Field(default="", sa_column=Column(_LONGTEXT))
    envelope_version: int = Field(default=1)
    key_version: str = Field(default="", max_length=32)
    #: valid / invalid / unverified / quarantined
    health: str = Field(default="unverified", max_length=16, index=True)
    is_current: bool = Field(default=True, index=True)
    verified_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class CommentLoginInvitation(SQLModel, table=True):
    """匿名扫码授权邀请。

    公开链接只携带随机 bearer secret，服务端**只保存摘要**；单次使用、默认十分钟过期，
    并绑定用户、目标设备、平台和本地登录会话。二维码材料本身不落库（只走 Redis）。
    """

    __tablename__ = "comment_login_invitations"
    __table_args__ = (
        UniqueConstraint("secret_digest", name="uk_comment_invitation_digest"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    device_id: str = Field(max_length=64, index=True)
    platform: str = Field(max_length=32)
    #: SHA-256(邀请 secret)，十六进制。明文 secret 只在创建响应里出现一次。
    secret_digest: str = Field(max_length=64)
    status: str = Field(default="created", max_length=24, index=True)
    #: 本地 Playwright 登录会话 ID，由桌面客户端上报。
    login_session_id: str = Field(default="", max_length=64)
    #: 二维码材料版本；刷新时递增，旧材料立即失效。
    material_version: int = Field(default=0)
    notice_version: str = Field(default="", max_length=32)
    #: 完成后落到哪个平台账号上。
    completed_account_id: Optional[int] = Field(default=None)
    failure_reason: str = Field(default="", max_length=255)
    expires_at: Optional[datetime] = Field(default=None, index=True)
    completed_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class CommentInteractionBatch(SQLModel, table=True):
    """远程互动批次。确认之后生成不可变执行快照，任务才允许被领取。"""

    __tablename__ = "comment_interaction_batches"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    platform: str = Field(max_length=32, index=True)
    action: str = Field(max_length=16)  # comment / like / share
    target_url: str = Field(default="", max_length=1024)
    target_summary: str = Field(default="", max_length=512)
    status: str = Field(default="draft", max_length=16, index=True)
    #: 确认这一刻的用户与时间。审计要能回答「谁批准了这批操作」。
    confirmed_by_user_id: Optional[int] = Field(default=None)
    confirmed_at: Optional[datetime] = Field(default=None)
    total_operations: int = Field(default=0)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class CommentInteractionTask(SQLModel, table=True):
    """逐账号任务与租约。

    同一任务同一时刻只能有一个有效租约：`lease_token` 全局唯一，领取用条件更新
    实现，双设备并发只有一个能成功。进入 `submitted` 后失联一律成为 `unknown`，
    不得重新派发。
    """

    __tablename__ = "comment_interaction_tasks"
    __table_args__ = (
        UniqueConstraint("lease_token", name="uk_comment_task_lease_token"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    batch_id: int = Field(index=True)
    account_id: int = Field(index=True)
    comment_text: str = Field(default="", sa_column=Column(Text))
    status: str = Field(default="draft", max_length=24, index=True)
    #: 领取时写入；未领取为 NULL（NULL 之间互不冲突，允许大量未领取任务共存）。
    lease_token: Optional[str] = Field(default=None, max_length=64)
    lease_device_id: Optional[str] = Field(default=None, max_length=64, index=True)
    lease_expires_at: Optional[datetime] = Field(default=None, index=True)
    #: 执行时使用的凭据版本；与远程当前版本不符要拒绝执行并触发同步。
    credential_version: int = Field(default=0)
    result_code: str = Field(default="", max_length=64)
    result_detail: str = Field(default="", sa_column=Column(Text))
    started_at: Optional[datetime] = Field(default=None)
    finished_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class CommentOperationAudit(SQLModel, table=True):
    """跨端不可变审计。只追加，不更新、不删除。

    `detail` 是脱敏后的诊断文本；任何情况下都不得写入 Cookie、Token、设备私钥
    或邀请明文 secret。
    """

    __tablename__ = "comment_operation_audits"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    #: device / account / credential / invitation / batch / task
    subject_type: str = Field(default="", max_length=32, index=True)
    subject_ref: str = Field(default="", max_length=128)
    event: str = Field(default="", max_length=64, index=True)
    result: str = Field(default="", max_length=32)
    device_id: Optional[str] = Field(default=None, max_length=64)
    detail: str = Field(default="", sa_column=Column(Text))
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


__all__ = [
    "BATCH_STATUSES",
    "CommentClientDevice",
    "CommentInteractionBatch",
    "CommentInteractionTask",
    "CommentLoginInvitation",
    "CommentOperationAudit",
    "CommentPlatformAccount",
    "CommentPlatformCredential",
    "DEVICE_STATUSES",
    "INVITATION_STATUSES",
    "NON_REDISPATCHABLE_STATUSES",
    "PLATFORMS",
    "TASK_STATUSES",
]
