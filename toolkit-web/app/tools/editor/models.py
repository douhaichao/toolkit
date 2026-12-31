"""剪辑工程与渲染任务（表名 `edit_` 前缀，随 create_all_tables 幂等建表）。

两张表的分工：
  · `EditProject` —— 工程 = EDL + 元信息。`rev` 是乐观锁，多端同时编辑时后到者被拒（409），
    首版不做自动合并（合并时间轴是个大坑，见 design §9）。
  · `EditRenderJob` —— 一次渲染 = **提交那一刻的 EDL 快照** + 目标规格 + 产物。
    快照不是为了「能重渲」，而是**AIGC 创作日志**：合规留存靠它证明这条片子是怎么来的，
    所以工程后续怎么改都不能回头动它。

本机渲染（桌面 CYOK）也回报一条 `where=LOCAL` 的记录：作品库与统计要三端统一，
只是不计费。
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Column, Text
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlmodel import Field, SQLModel

_LONGTEXT = Text().with_variant(LONGTEXT, "mysql")


class ProjectStatus:
    DRAFT = "DRAFT"
    RENDERING = "RENDERING"
    DONE = "DONE"


class RenderStatus:
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"


class RenderWhere:
    CLOUD = "CLOUD"
    LOCAL = "LOCAL"


class EditProject(SQLModel, table=True):
    """剪辑工程。edl 存 EDL JSON 全文；cover_url/duration 从 EDL 派生，
    保存时顺手更新，列表页据此展示，不必每次解析 EDL。"""
    __tablename__ = "edit_project"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    title: str = Field(default="未命名工程", max_length=255)
    edl: Optional[str] = Field(default=None, sa_column=Column(_LONGTEXT))
    rev: int = Field(default=1)                 # 乐观锁：每次保存 +1
    script_id: Optional[int] = Field(default=None, index=True)   # 来源脚本/广告工程
    source: str = Field(default="", max_length=32)               # ad_studio / manual / one_tap
    cover_url: str = Field(default="", max_length=2048)
    duration: float = 0.0
    status: str = Field(default=ProjectStatus.DRAFT, index=True, max_length=32)
    deleted_at: Optional[datetime] = None       # 软删
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class EditRenderJob(SQLModel, table=True):
    """一次渲染任务。edl_snapshot 同时是 AIGC 创作日志，落库后不再修改。"""
    __tablename__ = "edit_render_job"

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(index=True)
    user_id: int = Field(index=True)
    edl_snapshot: Optional[str] = Field(default=None, sa_column=Column(_LONGTEXT))
    target: Optional[dict] = Field(default=None, sa_column=Column(JSON))  # {w,h,fps,bitrate,format}
    where: str = Field(default=RenderWhere.CLOUD, index=True, max_length=16)
    status: str = Field(default=RenderStatus.PENDING, index=True, max_length=32)
    progress: float = 0.0                       # 0~1 真实进度，不做假进度
    stage: str = Field(default="", max_length=128)   # 人话阶段：「正在合成第 3 段」
    output_url: str = Field(default="", max_length=2048)
    cover_url: str = Field(default="", max_length=2048)
    output_size: int = 0
    duration: float = 0.0
    cost: float = 0.0
    billed: bool = False
    txn_id: Optional[int] = Field(default=None, index=True)   # 钱包预扣流水，失败据此退款
    error: str = Field(default="", max_length=2000)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------- MediaAsset 扩列

# design §2：素材库要能按标签/分类/来源检索，并标注授权。这些列加在既有 mediaasset 表上，
# 走 db._ensure_additive_columns 幂等补建（MySQL 无 ADD COLUMN IF NOT EXISTS）。
MEDIA_ASSET_COLUMNS = [
    ("tags", "JSON NULL COMMENT '标签数组'"),
    ("category", "VARCHAR(64) NOT NULL DEFAULT '' COMMENT '分类'"),
    ("kind", "VARCHAR(16) NOT NULL DEFAULT 'video' COMMENT 'video/audio/image/font/bgm'"),
    ("source_platform", "VARCHAR(32) NOT NULL DEFAULT '' COMMENT '来源平台'"),
    ("origin_url", "VARCHAR(2048) NOT NULL DEFAULT '' COMMENT '来源链接留痕'"),
    ("license", "VARCHAR(16) NOT NULL DEFAULT 'user' COMMENT 'user 用户自有 / commercial 已授权商用'"),
    ("oss_key", "VARCHAR(1024) NOT NULL DEFAULT '' COMMENT 'OSS 对象键（云渲染取素材用）'"),
    ("version", "VARCHAR(64) NOT NULL DEFAULT '' COMMENT '素材版本，换文件即变——段缓存据此失效'"),
]
