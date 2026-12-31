"""作品广场数据模型（表名 `sc_` 前缀，随 create_all_tables 幂等建表）。"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint


class ShowcaseStatus:
    PENDING = "pending"      # 用户已提交，等运营审核（此时只有本人可见）
    APPROVED = "approved"    # 已上架，广场可见
    REJECTED = "rejected"    # 审核未通过，附 reject_reason
    OFFLINE = "offline"      # 用户撤回或运营下架


class ShowcaseItem(SQLModel, table=True):
    """一条公开作品。

    快照 video_url / cover_url / duration 而不是每次去查渲染任务：作品公开后
    用户可能删掉工程，广场不该跟着塌掉；同时也避免每次列表都去 join 渲染表。
    """
    __tablename__ = "sc_item"
    __table_args__ = (UniqueConstraint("render_job_id", name="uk_sc_render_job"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    render_job_id: int = Field(index=True)          # 来源渲染任务（唯一，防重复发布）
    project_id: Optional[int] = Field(default=None, index=True)
    template_id: Optional[int] = Field(default=None, index=True)  # 用了哪个样板 → 反哺样板示例
    industry_id: Optional[int] = Field(default=None, index=True)

    title: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=1000)
    video_url: str = Field(default="", max_length=2048)
    cover_url: str = Field(default="", max_length=2048)
    duration: float = 0.0

    # 用户主动勾选的授权：没有它一律不公开。撤回时置 False 并转 offline。
    consented: bool = Field(default=False)
    consented_at: Optional[datetime] = None
    author_alias: str = Field(default="", max_length=64)   # 展示名，留空则显示「匿名创作者」

    status: str = Field(default=ShowcaseStatus.PENDING, index=True, max_length=32)
    reject_reason: str = Field(default="", max_length=500)
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None

    views: int = 0
    likes: int = 0
    featured: bool = Field(default=False, index=True)   # 运营加精，广场置顶
    sort: int = 100

    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ShowcaseLike(SQLModel, table=True):
    """点赞去重：同一用户对同一作品只算一次。"""
    __tablename__ = "sc_like"
    __table_args__ = (UniqueConstraint("item_id", "user_id", name="uk_sc_like"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    item_id: int = Field(index=True)
    user_id: int = Field(index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
