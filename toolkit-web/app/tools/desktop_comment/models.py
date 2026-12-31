from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class DesktopCommentExpansion(SQLModel, table=True):
    __tablename__ = "desktop_comment_expansion"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_dc_expansion_user_request"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    request_id: str = Field(max_length=36)
    amount: float = 10.0
    wallet_transaction_id: Optional[int] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class DesktopCommentBinding(SQLModel, table=True):
    __tablename__ = "desktop_comment_binding"
    __table_args__ = (
        UniqueConstraint("user_id", "platform", "binding_key", name="uq_dc_binding_owner_platform_key"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    platform: str = Field(index=True, max_length=24)
    binding_key: str = Field(max_length=64)
    created_at: datetime = Field(default_factory=datetime.utcnow)
