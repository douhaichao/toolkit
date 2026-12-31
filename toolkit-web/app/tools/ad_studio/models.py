"""广告成片工坊数据模型（表名 `ad_` 前缀，随 create_all_tables 幂等建表）。

合规硬约定（PDF 方案第九节）：
- 样板库只存「风格参数 style_dna + 脚本骨架 + 预览封面 + 口播文案文本 + 来源链接留痕」，
  **不存第三方完整视频**；临时下载文件解析后即删。
- style_dna 是结构化 JSON（PDF 接口 1 出参 + 扩展字段），随 prompts.PROMPT_VERSION 版本化。
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Column, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlmodel import Field, SQLModel, select

_LONGTEXT = Text().with_variant(LONGTEXT, "mysql")


class TemplateStatus:
    DRAFT = "draft"          # 已入库待运营校对
    PARSING = "parsing"      # 预解析中
    PUBLISHED = "published"  # 已上架，用户可见
    OFFLINE = "offline"      # 已下架
    FAILED = "failed"        # 预解析失败（error_message 有原因）


class ProjectStatus:
    DRAFT = "draft"            # 脚本/分镜编辑中
    GENERATING = "generating"  # AI 生成中（脚本/分镜/配音）
    COMPOSING = "composing"    # 服务端合成中（阶段二）
    DONE = "done"
    FAILED = "failed"


class AdIndustry(SQLModel, table=True):
    """行业赛道分类（家纺/餐饮/美妆/数码/母婴/好物…），运营后台可增改。"""
    __tablename__ = "ad_industry"
    __table_args__ = (UniqueConstraint("code", name="uk_ad_industry_code"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, max_length=64)
    name: str = Field(max_length=64)
    sort: int = 100
    enabled: bool = Field(default=True, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class AdStyleTemplate(SQLModel, table=True):
    """行业风格样板（PDF 表 1：video_style_template）。

    transcript 存来源视频的口播文案文本（用于 reparse 与脚本骨架提取；属「文案要点」，
    不含视频文件）。source_url 仅作来源留痕，前台不提供原视频下载。

    hotspot_content_id 及其唯一约束仅保留历史数据结构；热点取材已退役，
    新建样板不再写入这个来源 ID。
    """
    __tablename__ = "ad_style_template"
    __table_args__ = (UniqueConstraint("hotspot_content_id",
                                       name="uk_ad_tpl_hotspot_content"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    industry_id: Optional[int] = Field(default=None, index=True)
    style_name: str = Field(default="", max_length=128)
    style_dna: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    script_skeleton: Optional[dict] = Field(default=None, sa_column=Column(JSON))  # 叙事结构/钩子模式/卖点排布要点
    transcript: Optional[str] = Field(default=None, sa_column=Column(_LONGTEXT))
    preview_cover: str = Field(default="", max_length=2048)   # OSS/外链封面帧
    # 示例片：**平台用该样板风格自己生成的原创演示片**，不是采集来的原片
    # （合规红线：不存第三方视频）。用户光看「风格名 + 标签」根本没法判断要不要模仿，
    # 得能直接看片。冷启动靠这条官方 demo，之后可由广场里该样板的优秀作品补充。
    demo_video_url: str = Field(default="", max_length=2048)
    demo_project_id: Optional[int] = None      # 生成该 demo 的剪辑工程，便于重做
    demo_status: str = Field(default="", max_length=32)   # ""/generating/ready/failed
    source_url: str = Field(default="", max_length=2048)      # 来源链接留痕
    source_title: str = Field(default="", max_length=512)
    source_platform: str = Field(default="", max_length=32)
    hotspot_content_id: Optional[int] = Field(default=None, index=True)  # 已退役来源的历史 ID；无外键，不再用于新转入
    duration_seconds: Optional[int] = None
    prompt_version: str = Field(default="", max_length=32)    # 解析该 DNA 用的 prompt 版本
    status: str = Field(default=TemplateStatus.DRAFT, index=True, max_length=32)
    error_message: str = Field(default="", max_length=2000)
    sort: int = 100
    created_by: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class AdProject(SQLModel, table=True):
    """用户 AI 广告工程（PDF 表 2：ai_ad_project）。

    mode：ad_workshop=产品广告成片（产品描述→脚本）；imitate=A 文案 + B 风格仿写。
    dna_snapshot：工程创建时所用 DNA 的快照 —— 样板后续 reparse 不影响既有工程。
    """
    __tablename__ = "ad_project"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    project_name: str = Field(default="", max_length=255)
    mode: str = Field(default="ad_workshop", max_length=32)
    industry_id: Optional[int] = None
    template_id: Optional[int] = Field(default=None, index=True)
    dna_snapshot: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    source_text: Optional[str] = Field(default=None, sa_column=Column(_LONGTEXT))  # 产品描述或 A 视频文案
    script_json: Optional[dict] = Field(default=None, sa_column=Column(JSON))      # 广告脚本（钩子/卖点/分段口播）
    storyboard_json: Optional[list] = Field(default=None, sa_column=Column(JSON))  # 分镜表
    subtitle_json: Optional[list] = Field(default=None, sa_column=Column(JSON))    # 字幕（时间轴）
    audio_url: str = Field(default="", max_length=2048)       # TTS 配音产物（OSS）
    video_url: str = Field(default="", max_length=2048)       # 服务端合成成片（OSS，阶段二）
    project_data: Optional[dict] = Field(default=None, sa_column=Column(JSON))     # 完整工程数据（剪辑器/桌面端）
    duration_seconds: Optional[int] = None
    status: str = Field(default=ProjectStatus.DRAFT, index=True, max_length=32)
    error_message: str = Field(default="", max_length=2000)
    cost: float = 0.0                                          # 本工程累计 AI 花费（元，代理通道）
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------- 种子数据

# 示例片相关列是后加的，既有库靠 db._ensure_additive_columns 幂等补建
AD_TEMPLATE_COLUMNS = [
    ("demo_video_url", "VARCHAR(2048) NOT NULL DEFAULT '' COMMENT '平台原创示例片直链'"),
    ("demo_project_id", "BIGINT NULL COMMENT '生成示例片的剪辑工程 id'"),
    ("demo_status", "VARCHAR(32) NOT NULL DEFAULT '' COMMENT '空/generating/ready/failed'"),
]

SEED_INDUSTRIES = [
    ("home_textile", "家纺"),
    ("food", "餐饮美食"),
    ("goods", "好物带货"),
    ("beauty", "美妆"),
    ("digital", "数码"),
    ("baby", "母婴"),
]


def seed_ad_industries(session) -> None:
    """幂等播种行业赛道（PDF 第一阶段：家纺/餐饮/好物 必备，其余预置停用状态由运营开启）。"""
    existing = {i.code for i in session.exec(select(AdIndustry)).all()}
    first_batch = {"home_textile", "food", "goods"}
    for sort, (code, name) in enumerate(SEED_INDUSTRIES, start=1):
        if code in existing:
            continue
        session.add(AdIndustry(code=code, name=name, sort=sort * 10,
                               enabled=(code in first_batch)))
    session.commit()
