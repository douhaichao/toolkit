"""数据层：用户 / 充值记录 / 使用记录 / 分销佣金（SQLModel + MySQL，仅 MySQL）。"""
from __future__ import annotations

import logging
import secrets
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel, Session, create_engine, select
from sqlalchemy import Column, Text, UniqueConstraint

from app.core.config import settings
from app.core.settings_defs import SETTING_DEFS

logger = logging.getLogger(__name__)

# Tests that use isolated SQLite do not run init_db; production startup does.
# _ensure_additive_columns sets this false before migration and true only after
# the schema-backed XPay transaction uniqueness guarantee is present.
_xpay_transaction_uniqueness_ready = True


def xpay_transaction_uniqueness_ready() -> bool:
    return _xpay_transaction_uniqueness_ready


# 本项目仅支持 MySQL：启动即校验连接串，禁止回落 SQLite（未配或非 mysql 直接报错）。
_DB_URL = (settings.database_url or "").strip()
if not _DB_URL.startswith(("mysql://", "mysql+pymysql://", "mysql+mysqldb://")):
    raise RuntimeError("Set WXV_DATABASE_URL to a private MySQL connection URL")
if len(settings.secret_key.strip()) < 32:
    raise RuntimeError("WXV_SECRET_KEY must contain at least 32 characters")
# 连接前 ping + 定时回收，避免 RDS 空闲断连导致查询报 500。
engine = create_engine(_DB_URL, hide_parameters=True, pool_pre_ping=True, pool_recycle=3600)

COMMISSION_RATE = 0.10  # 一层分销：下线充值给上线 10% 佣金（进不可提现的分销余额）


# PayOrder 的兼容加列注册表：既有 MySQL 实例由 _ensure_additive_columns 幂等补齐。
PAY_ORDER_COLUMNS = {
    "product_id": "VARCHAR(64) NOT NULL DEFAULT '' COMMENT '微信虚拟支付商品ID'",
    "xpay_env": "INT NULL DEFAULT NULL COMMENT '微信虚拟支付环境 0现网/1沙箱'",
    "delivered_at": "DATETIME NULL DEFAULT NULL COMMENT '虚拟商品发货时间'",
    "refunded_at": "DATETIME NULL DEFAULT NULL COMMENT '虚拟商品退款时间'",
    "entitlement_start_at": "DATETIME NULL DEFAULT NULL COMMENT '本订单权益贡献起点'",
    "entitlement_expire_at": "DATETIME NULL DEFAULT NULL COMMENT '本订单权益贡献终点'",
    "xpay_transaction_id": "VARCHAR(128) NULL DEFAULT NULL COMMENT '微信虚拟支付交易唯一标识'",
}


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str = ""
    salt: str = ""
    balance: float = 0.0             # 真实余额（充值来的）
    commission_balance: float = 0.0  # 分销余额（佣金，不可提现，可消费）
    is_admin: bool = False
    is_svip: bool = False            # 是否开启 SVIP（默认关）：会员有效时，SVIP 才可下载 + 用开放平台
                                     # （合并原 allow_download / allow_openapi 两开关，简化判定）
    token: Optional[str] = Field(default=None, index=True)
    referrer_id: Optional[int] = Field(default=None, index=True)  # 上线（谁拉的我）
    referral_code: Optional[str] = Field(default=None, index=True, unique=True)  # 我的推广码
    created_at: datetime = Field(default_factory=datetime.utcnow)


class UserSession(SQLModel, table=True):
    """无 Redis 时的登录会话；通过用户行锁串行化同用户登录/全部注销。"""
    token: str = Field(primary_key=True, max_length=64)
    user_id: int = Field(index=True)
    channel: str = Field(max_length=16)


class WxMpUser(SQLModel, table=True):
    """微信小程序用户绑定：openid ↔ 平台账号。

    小程序侧登录不走用户名密码，而是 code2session 拿 openid 后在这张表里找账号；
    找不到就用手机号快速验证建一个新账号（username 取手机号）。
    openid 是「小程序 + 用户」维度的，unionid 才是跨应用同一人 —— 日后接公众号/App
    要认人，靠 unionid。支付下单也需要 openid，故一并存这里，避免每次再 code2session。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    openid: str = Field(index=True, unique=True)
    unionid: Optional[str] = Field(default=None, index=True)
    user_id: int = Field(index=True)
    phone: str = ""                  # 手机号快速验证拿到的号码（纯号码，不含区号）
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_login_at: Optional[datetime] = None


class GuestDevice(SQLModel, table=True):
    """未登录游客：一个微信 openid = 一台「设备」，只用来发免费额度，不建 User 账号。

    2026-09 小程序对游客开放：不登录也能保存视频，每天 N 次（额度矩阵的 anon 档，
    见 app/core/free_download.py）。身份取自 wx.login 的 code2session —— 前端伪造不了、
    清缓存也换不掉，比自己发的 uuid 靠谱。

    为什么不复用 User：游客只是「路过的人」，不该进用户表污染运营口径（用户数、分销、
    会员统计全按 User 算）。代价是下载链路要走一条不带 user_id 的分支
    （/api/guest/export），额度与流水记在本表和 GuestUsage 上。

    额度按 UTC 日重置：quota_day 与今天不一致时把 quota_used 归零（惰性重置，
    不需要定时任务）。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    openid: str = Field(index=True, unique=True)
    unionid: Optional[str] = Field(default=None, index=True)
    token: str = Field(index=True, unique=True)   # 游客令牌，随 X-Guest-Token 上行
    client: str = "miniapp"                       # 端（额度矩阵的列），目前只有小程序
    quota_day: str = ""                           # 计数所属日期 YYYY-MM-DD（UTC）
    quota_used: int = 0                           # 当日已成功下载次数
    total_downloads: int = 0                      # 累计成功下载（运营看转化用）
    user_id: Optional[int] = Field(default=None, index=True)  # 后来注册/登录成了谁（仅存档）
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_seen_at: datetime = Field(default_factory=datetime.utcnow)


class GuestUsage(SQLModel, table=True):
    """游客下载流水：UsageRecord 的无账号版（user_id 换成 guest_id）。

    只为运营可查（游客量、失败率、哪个平台被解析得最多），不参与计费。

    ⚠️ link/title/detail 必须显式给 max_length：不写的话 SQLModel 建出来是 VARCHAR(255)，
    而分享口令和解析报错都轻松超过 255 —— 写流水时 MySQL 抛 `Data too long`，
    本该返回的「解析失败：具体原因」就被换成了 500（2026-09 真踩过）。
    长度对齐 usagerecord（那张表是手写 SQL 建的，尺寸经过实际数据检验）。
    既有库的加宽见 _ensure_additive_columns 的 GUEST_USAGE_WIDEN。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    guest_id: int = Field(index=True)
    tool: str = Field(default="", index=True, max_length=64)
    link: str = Field(default="", max_length=1024)
    title: str = Field(default="", max_length=512)
    size: int = 0
    status: str = Field(default="success", max_length=32)   # success / failed
    detail: str = Field(default="", max_length=512)
    client: str = Field(default="miniapp", max_length=16)
    created_at: datetime = Field(default_factory=datetime.utcnow)


# guestusage 的加宽清单：早于本次修复建出来的表是 VARCHAR(255)，逐列比对后 MODIFY。
# (列名, 目标长度, DDL) —— 只加宽不缩窄，重复执行安全。
GUEST_USAGE_WIDEN = (
    ("link", 1024, "VARCHAR(1024) NOT NULL DEFAULT ''"),
    ("title", 512, "VARCHAR(512) NOT NULL DEFAULT ''"),
    ("detail", 512, "VARCHAR(512) NOT NULL DEFAULT ''"),
)


class RechargeRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    amount: float = 0.0
    method: str = "manual"
    note: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)


class UsageRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    tool: str = Field(default="video-download", index=True)  # 工具标识
    link: str = ""
    title: str = ""
    size: int = 0
    cost: float = 0.0
    status: str = "success"
    detail: str = ""
    billing: str = Field(default="per_use", index=True)  # per_use / free / subscription
    channel: str = "web"                                  # web / openapi
    created_at: datetime = Field(default_factory=datetime.utcnow)


class CommissionRecord(SQLModel, table=True):
    """分销佣金：user_id 是收佣的上线，from_user_id 是充值的下线。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)          # 收佣人（上线）
    from_user_id: int = Field(index=True)     # 触发的下线
    from_username: str = ""
    recharge_amount: float = 0.0              # 下线充值额
    amount: float = 0.0                       # 佣金 = recharge_amount * rate
    created_at: datetime = Field(default_factory=datetime.utcnow)


class PayOrder(SQLModel, table=True):
    """支付订单：kind=recharge 加余额；kind=subscription 开通/升级套餐。"""
    __table_args__ = (
        UniqueConstraint("xpay_transaction_id", name="uk_payorder_xpay_transaction"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    order_no: str = Field(index=True, unique=True)
    user_id: int = Field(index=True)
    amount: float = 0.0
    method: str = "wechat"           # wechat / alipay / wx_xpay
    status: str = "pending"          # pending / paid / refunded
    provider_id: str = ""            # 虎皮椒 openid
    kind: str = Field(default="recharge", index=True)  # recharge / subscription
    tool: str = ""                   # 订阅：目标工具
    plan_code: str = ""              # 订阅：套餐档位
    period: str = "monthly"          # 订阅：monthly / yearly
    created_at: datetime = Field(default_factory=datetime.utcnow)
    paid_at: Optional[datetime] = None
    product_id: str = ""             # 微信虚拟支付商品 ID
    xpay_env: Optional[int] = None    # 0 现网 / 1 沙箱
    delivered_at: Optional[datetime] = None
    refunded_at: Optional[datetime] = None
    entitlement_start_at: Optional[datetime] = None
    entitlement_expire_at: Optional[datetime] = None
    xpay_transaction_id: Optional[str] = None


class XPayCallbackReplay(SQLModel, table=True):
    """Durable callback query/body binding and replay state."""

    __tablename__ = "xpaycallbackreplay"
    __table_args__ = (
        UniqueConstraint(
            "signature", "timestamp", "nonce", "method",
            name="uk_xpay_callback_replay_request",
        ),
        # A signed GET verification triple cannot be reused as a POST callback
        # (or vice versa), including when the two requests arrive concurrently.
        UniqueConstraint(
            "signature", "timestamp", "nonce",
            name="uk_xpay_callback_replay_triple",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    signature: str = Field(max_length=40)
    timestamp: str = Field(max_length=20)
    nonce: str = Field(max_length=128)
    method: str = Field(max_length=8)
    body_sha256: str = Field(max_length=64)
    status: str = Field(default="processing", max_length=16)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class Plan(SQLModel, table=True):
    """套餐等级定义（后台可编辑；check 时实时读取，改动即时生效）。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)   # free / junior / mid / premium
    name_en: str = ""
    name: str = ""
    monthly_price: float = 0.0
    monthly_quota: int = 0            # 每月调用次数；-1 或 is_unlimited=True 表示不限
    is_unlimited: bool = False
    annual_discount: float = 0.8      # 年付价 = monthly_price * 12 * annual_discount
    sort: int = 0                     # 展示/等级顺序（越大越高）
    enabled: bool = True


class Entitlement(SQLModel, table=True):
    """用户在某工具上的开通状态（每个 user+tool 唯一；首次使用惰性创建为 free）。"""
    __table_args__ = (
        UniqueConstraint("user_id", "tool", name="uk_entitlement_user_tool"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    tool: str = Field(index=True)
    plan_code: str = "free"
    period: str = "monthly"           # monthly / yearly
    cycle_start: datetime = Field(default_factory=datetime.utcnow)  # 当前计数周期起点
    used: int = 0                     # 本周期已用（free 为终身累计）
    expire_at: Optional[datetime] = None  # free 为 None（永久）
    status: str = "active"            # active / expired
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class MembershipRecord(SQLModel, table=True):
    """会员开通记录（流水）：每次开通/续费落一条不可变历史，含本次起止时间。

    与 Entitlement 的区别：Entitlement 是「每个 user+tool 一行、续费即覆盖」的当前状态；
    本表是逐笔留痕，用于审计与「某笔会员从何时到何时」的追溯。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    username: str = ""                # 用户名快照，便于直接展示/对账
    tool: str = Field(index=True)
    plan_code: str = ""
    plan_name: str = ""              # 套餐名快照
    period: str = "monthly"          # monthly / yearly
    action: str = "open"             # open 新开 / renew 续费
    source: str = Field(default="paid", index=True)  # paid 线上支付 / balance 余额 / test 测试 / admin 后台 / backfill 历史回填
    amount: float = 0.0              # 本次支付金额（test/admin/backfill 记 0）
    order_no: str = ""               # 关联支付订单号（如有）
    start_at: datetime = Field(default_factory=datetime.utcnow)  # 本次开通生效起点
    expire_at: Optional[datetime] = None                        # 本次开通后到期时间
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ApiKey(SQLModel, table=True):
    """开放平台密钥：用于 /openapi/* 鉴权，消耗对应用户在该工具的配额。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    key: str = Field(index=True, unique=True)
    secret: str = ""
    name: str = ""
    enabled: bool = True
    calls: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_used_at: Optional[datetime] = None


class CollectTask(SQLModel, table=True):
    """采集任务（P6 异步）：创建 → 后台执行 → 查询状态 / 下载 / 历史。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    tool: str = Field(index=True)
    url: str = ""
    status: str = Field(default="pending", index=True)  # pending/running/success/failed
    title: str = ""
    nickname: str = ""
    size: int = 0
    download: str = ""        # 内部下载路径 /download/{hash}.mp4
    filename: str = ""        # 友好文件名
    archived: str = ""        # 组织化归档相对路径
    error: str = ""
    channel: str = "web"      # web / openapi
    created_at: datetime = Field(default_factory=datetime.utcnow)
    finished_at: Optional[datetime] = None


class PlatformCookie(SQLModel, table=True):
    """平台登录凭证（后台手动维护）：供采集时注入浏览器/请求。

    platform 取值：yuanbao(视频号解析) / xhs(小红书) / douyin(抖音) …
    cookie：整段 Cookie 头字符串；storage_state：Playwright storage_state JSON（可选，优先级更高）。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    platform: str = Field(index=True, unique=True)
    name: str = ""                    # 展示名
    cookie: str = ""                  # Cookie 头字符串
    storage_state: str = ""           # Playwright storage_state JSON 文本（可选）
    enabled: bool = True
    note: str = ""
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class Setting(SQLModel, table=True):
    """系统配置键值表（后台『系统设置』维护，DB 优先、.env 兜底）。

    key 与 config.py 字段同名；value 统一存字符串（读取时按 settings_defs 的 type 转型）；
    is_secret 的项 value 存 Fernet 密文（crypto 模块加解密）。value 用 TEXT 防长值截断。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)
    value: str = Field(default="", sa_column=Column(Text))
    group: str = "general"
    is_secret: bool = False
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class Feedback(SQLModel, table=True):
    """用户问题反馈（桌面端/网页端提交，后台查看与处理）。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, index=True)  # 可匿名（未登录）
    username: str = ""                       # 提交时用户名快照
    content: str = Field(default="", sa_column=Column(Text))
    contact: str = ""                        # 可选联系方式（微信/邮箱/电话）
    source: str = Field(default="desktop", index=True)   # desktop / web
    app_version: str = ""                    # 客户端版本
    platform: str = ""                       # windows / mac-M / android …
    status: str = Field(default="open", index=True)      # open 待处理 / resolved 已处理
    admin_note: str = Field(default="", sa_column=Column(Text))  # 后台处理备注
    created_at: datetime = Field(default_factory=datetime.utcnow)


class AppContent(SQLModel, table=True):
    """后台可维护的内容页（关于 / 帮助等），按 slug 唯一；content 存 Markdown/纯文本。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    slug: str = Field(index=True, unique=True)   # about / help
    title: str = ""
    title_en: str = ""
    content_en: str = Field(default="", sa_column=Column(Text))
    content: str = Field(default="", sa_column=Column(Text))
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class AppVersion(SQLModel, table=True):
    """桌面端应用版本（后台维护，客户端检查更新）。表名对齐既有 DDL：app_version。"""
    __tablename__ = "app_version"
    id: Optional[int] = Field(default=None, primary_key=True)
    channel: str = Field(default="production", index=True)   # production / latest / alpha / beta
    platform: str = Field(index=True)                        # windows / mac-M / android
    version: str = ""                                        # 语义化版本号
    version_code: int = Field(default=0, index=True)         # 数值版本（越大越新）
    file_name: str = ""                                      # 安装包文件名
    file_path: str = ""                                      # 服务端本地路径（走 OSS 时留空）
    download_url: str = Field(default="", sa_column=Column(Text))    # 客户端下载地址（OSS 公开直链）
    sha256: str = ""
    file_size: int = 0                                       # 文件大小（字节）
    release_notes: str = Field(default="", sa_column=Column(Text))   # 更新说明，JSON {en,zh,fr,ar}
    force_update: bool = False                               # 1=强制更新
    is_active: bool = Field(default=False, index=True)       # 每个 channel+platform 仅一条激活
    is_deleted: bool = Field(default=False, index=True)
    gmt_create: datetime = Field(default_factory=datetime.utcnow)
    gmt_modified: datetime = Field(default_factory=datetime.utcnow)


class WatermarkJob(SQLModel, table=True):
    """视频去水印任务：阿里云 IMS 智能擦除（去字幕 VideoDetext / 去图标 VideoDelogo）。

    ⚠️ 与视频超清不同，本功能**没有 CYOK 通道**：IMS 是平台 AK/SK 签名的 POP 接口、且走平台
    采购的资源包，只能代理模式。算力费按视频时长向上取整到分钟从钱包扣（见 ai_proxy.pricing
    的 video-watermark，1 元/分钟），预扣→成功结算→失败原路退回。
    素材/成片经平台上海 OSS（与超清同桶，24h 自动过期）中转。
    """
    __tablename__ = "watermark_job"
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    filename: str = ""            # 原始文件名（展示用）
    size: int = 0
    duration: float = 0.0         # 秒（ffprobe 探测，计费依据）
    minutes: int = 0              # 实际计费分钟数（向上取整）
    mode: str = "text"            # text=去字幕/文字 · logo=去图标/水印
    regions: str = Field(default="", sa_column=Column(Text))  # JSON：归一化框选区域 [[x,y,w,h],…]，空=用默认检测区
    status: str = Field(default="pending", index=True)        # pending/running/success/failed
    stage: str = "uploaded"       # uploaded/erasing/transferring/done
    source_key: str = ""          # 上海 OSS 源视频对象名
    job_ref: str = ""             # IMS 任务 JobId（供轮询）
    video_url: str = Field(default="", sa_column=Column(Text))  # 成片签名直链
    txn_id: int = 0               # 钱包预扣流水 id（结算/退款用）
    cost: float = 0.0
    error: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class OpsTask(SQLModel, table=True):
    """运维动作执行记录（后台运维面板触发或调度器自动触发）。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    action: str = Field(index=True)          # init_db / payment_check / cookie_check / health_check / cleanup_exports
    status: str = "success"                  # success / failed / running
    trigger: str = "manual"                  # manual / cron
    operator: str = ""                       # 触发的管理员用户名（cron 为空）
    result: str = Field(default="", sa_column=Column(Text))  # 结果摘要 / 失败原因
    created_at: datetime = Field(default_factory=datetime.utcnow)
    finished_at: Optional[datetime] = None


# ---------- 视频文案二创工作台（工具 id: video-rewrite） ----------
class MediaAsset(SQLModel, table=True):
    """二创素材：用户本地上传或从下载中心/历史导入的视频，供提取文本/改写/（未来）合成使用。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    source: str = Field(default="upload", index=True)   # upload 本地上传 / import 从下载历史导入
    origin_task_id: Optional[int] = Field(default=None, index=True)  # source=import 时来源 CollectTask.id
    filename: str = ""            # 原始/友好文件名（展示用）
    stored_name: str = ""         # 落盘文件名（内部随机 hash.ext，不含路径）
    size: int = 0
    duration: float = 0.0         # 秒；未探测到则 0
    status: str = Field(default="ready", index=True)    # ready / deleted
    created_at: datetime = Field(default_factory=datetime.utcnow)


class RewriteJob(SQLModel, table=True):
    """二创任务：对一条素材做提取文本 / 改写 /（未来）合成，逐条留存产物与状态。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    asset_id: int = Field(index=True)   # 0 = 链接直提文本（无素材）
    source_url: str = Field(default="")  # 链接直提时的来源视频链接（素材提取则为空）
    status: str = Field(default="pending", index=True)  # pending/running/success/failed（转写+改写主流程）
    transcript: str = Field(default="", sa_column=Column(Text))   # 提取出的原文
    rewritten: str = Field(default="", sa_column=Column(Text))    # 改写后的文案
    synth_status: str = Field(default="not_started", index=True)  # 合成汇总状态：以最近 SynthTask 为准回填
    error: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class SynthTask(SQLModel, table=True):
    """数字人合成任务：把一条素材(露脸视频)+改写文案送第三方云(火山方舟等)合成新视频。

    与 RewriteJob 解耦成独立表——启动幂等建表即自动补建，无需对现有表做 ALTER。
    task_ref 存第三方返回的任务 id（供轮询），video_url 存成片直链（第三方产出）。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    job_id: int = Field(index=True)          # 关联 RewriteJob（取改写文案）
    asset_id: int = Field(index=True)        # 关联 MediaAsset（取素材视频）
    provider: str = Field(default="volc_ark", index=True)
    task_ref: str = ""                       # 第三方返回的任务 id（供轮询）
    status: str = Field(default="pending", index=True)  # pending/running/success/failed
    video_url: str = Field(default="", sa_column=Column(Text))  # 成片 URL（第三方产出）
    error: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class VoiceProfile(SQLModel, table=True):
    """音色库（web 端）：用户上传的音色样本 + 复刻后的 voice_id，按 user_id 隔离、账号级持久化。

    与桌面端「纯本地音频文件库」不同：web 无本地文件，样本落**永不过期** OSS 目录
    （configured storage 桶 xiats/voice/{user_id}/{id}.ext，绝不放 24h 临时区，否则复刻/复用会失效）。
    复刻走 /api/proxy/voice-enroll（CosyVoice，按次代理扣费）；成功后缓存 voice_id，
    再次合成直接复用不重复计费。删除音色时一并清 OSS 对象。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    name: str = ""                       # 音色名（展示用）
    sample_oss_path: str = ""            # 永久 OSS 相对路径（xiats/voice/{user_id}/{id}.ext）
    sample_url: str = Field(default="", sa_column=Column(Text))  # 永久公网直链（试听/复刻用）
    voice_id: str = Field(default="", index=True)  # 复刻后缓存的 voice_id（空=未复刻）
    target_model: str = ""               # 复刻目标模型（cosyvoice-v*）
    status: str = Field(default="sample_ready", index=True)  # sample_ready/enrolling/enrolled/failed
    error: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class DhAsset(SQLModel, table=True):
    """数字人素材台：用户手上「可以拿来组装成一条口播视频」的东西，按 user_id 隔离、长期复用。

    五个 kind 对应三个数据维度（见 openspec rework-digital-human-material-studio）：
      图片 · portrait   人物图（AI 模特 / 用户本人）—— 出镜形象来源
      图片 · product    产品图 —— 讲什么产品（写文案 + 拼进画面提示词）
      声音 · audio      现成录音 —— 直接当配音用，可省一次 TTS 扣费
      视频 · actor      出镜小视频 —— 出镜形象来源，保真度最高
      视频 · reference  参考视频 —— 学它的风格/节奏

    「声音」维度的另一半是音色库的 VoiceProfile（已复刻的 voice_id），不重复存在这张表里；
    两者由 GET /api/dh/sources 合并成一份「可用来源」下发。

    存储走**永久** OSS（xiats/dh/{user_id}/{id}.ext），与音色库同一口径 —— 素材的价值就是复用，
    落 24h 临时区等于每次都得重传。删除只删条目、不删对象（public_store 无删除 API，
    且正在跑的合成任务可能还在拉这个直链）。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    kind: str = Field(default="portrait", index=True)  # portrait/product/audio/actor/reference
    name: str = ""                       # 素材名（展示用，默认取原文件名）
    oss_path: str = ""                   # 永久 OSS 相对路径（xiats/dh/{user_id}/{id}.ext）
    url: str = Field(default="", sa_column=Column(Text))  # 永久公网直链
    mime: str = ""
    size: int = 0
    # 探测到的元信息（图/视频的 w/h、音视频时长秒）。JSON 文本，取不到就是空 dict——
    # 编排时用它判断出镜视频分辨率是否满足对口型要求，判不了就交给服务端探测。
    meta_json: str = Field(default="", sa_column=Column(Text))
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# ---------- 视频超清（720P→1440P 超分，工具 id: video-upscale） ----------
class UpscaleJob(SQLModel, table=True):
    """视频超清任务：把用户上传的 720P 视频送阿里云 SuperResolveVideo 2 倍超分为 1440P。

    BYOK：超分调用用用户自己的阿里云 AK/SK（算力费走用户账户），AK/SK 仅随请求临时使用、
    绝不入库。素材/成片经平台上海 OSS（configured storage，24h 自动过期）中转，desktop 下载成片。
    平台计费：每人免费 free_quota 次，超出按 price 元/次从余额扣（见 video_upscale/billing.py）。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    filename: str = ""            # 原始/友好文件名（展示用）
    stored_name: str = ""         # 本机临时落盘文件名（超分提交后即删）
    size: int = 0
    duration: float = 0.0         # 秒；未探测到则 0
    status: str = Field(default="pending", index=True)  # pending/running/success/failed
    stage: str = "uploaded"       # uploaded/uploading_oss/super_resolving/transferring/done（进度细分）
    source_key: str = ""          # 上海 OSS 源视频对象名（video/source/xxx.mp4）
    job_ref: str = ""             # SuperResolveVideo 返回的 RequestId（供轮询）
    video_url: str = Field(default="", sa_column=Column(Text))  # 成片直链（平台 OSS，供 desktop 下载）
    billing: str = Field(default="free", index=True)   # free / per_use
    cost: float = 0.0             # 本次计费金额（free 为 0）
    error: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class SkUsage(SQLModel, table=True):
    """平台 SK（内置 DashScope Key / 平台阿里云 AK）消耗记录：谁、什么功能、用了多少。

    只记「烧平台自己 Key」的调用（在线语音识别 / TTS 配音 / 声音复刻 / 对口型合成 /
    服务器百炼视频转文本 / 内置 Key 下发），BYOK（用户自己的 Key）不记。
    桌面直连类由客户端**事前上报**（POST /api/sk-usage/report，服务端记账并回是否放行——
    被风控/超日限则拒绝，客户端不再发起云调用）；服务端调用类在接口内直接记。
    用途：运营后台按用户聚合展示用量与估算成本，发现异常用户一键限制（见 SkBan）。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    username: str = ""                 # 冗余存展示名，后台列表免 join
    feature: str = Field(default="", index=True)  # asr_cloud / tts / voice_enroll / retalk / video_analysis / key_fetch
    model: str = ""                    # 具体模型（fun-asr / cosyvoice-v3.5-flash / videoretalk…）
    units: float = 0.0                 # 用量数值（秒 / 字符 / 次，见 unit_type）
    unit_type: str = ""                # seconds / chars / times
    est_cost: float = 0.0              # 估算成本（元，按 sk_usage.PRICE 估价，仅供风控排序参考）
    status: str = "used"               # used（事前记账）/ denied（被风控拒绝，留痕便于观察撞墙行为）
    note: str = ""                     # 补充（素材名/文本摘要等，截断）
    channel: str = "desktop"           # desktop / server
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class SkBan(SQLModel, table=True):
    """平台 SK 使用限制（风控开关）：命中者不再下发内置 Key、所有 SK 类调用一律拒绝。

    不改 User 表列（改列需手动 ALTER），独立小表按 user_id 唯一存在即生效；解除=删行。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    reason: str = ""
    created_by: int = 0                # 操作的管理员
    created_at: datetime = Field(default_factory=datetime.utcnow)


class UserLock(SQLModel, table=True):
    """账号锁定（当前状态表）：存在一行 = 该账号被锁，解锁 = 删行。

    与 SkBan 同一套路 —— 不给 User 表加列（改列要手动 ALTER，见 CLAUDE.md），
    独立小表按 user_id 唯一。SkBan 只挡平台 SK 调用，本表挡的是**整个账号**：
    登录签发不了 token、已签发的会话当场作废、开放平台凭证同时失效。

    锁定时会把两个口袋（真实余额 / 分销余额）清零，清零前的金额存在这里，
    解锁时可一键还回去。**流水永远在 UserLockLog 里**，本表只是「现在锁没锁」，
    别拿它当账查 —— 反复锁/解会覆盖这里的快照。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True)
    reason: str = ""                   # 锁定原因（运营填，会出现在日志里）
    balance_cleared: float = 0.0       # 锁定时清掉的真实余额
    commission_cleared: float = 0.0    # 锁定时清掉的分销余额
    created_by: int = 0                # 操作的管理员 user_id
    created_by_name: str = ""          # 冗余管理员用户名，后台列表免 join
    created_at: datetime = Field(default_factory=datetime.utcnow)


class UserLockLog(SQLModel, table=True):
    """账号锁定/解锁审计流水：**只追加、不修改、不删除**。

    存在的意义就是「以后有人来找」时能查：谁、什么时候、因为什么锁的这个号，
    当时账上有多少钱、清掉了多少、后来有没有还回去。所以每个字段都存的是
    **当时的快照**（用户名、余额都冗余存一份），事后改名或再充值都不影响回溯。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    username: str = ""                 # 冗余存操作当时的用户名
    action: str = Field(default="", index=True)   # lock / unlock
    reason: str = ""                   # 运营填写的原因
    balance_before: float = 0.0        # 操作前真实余额
    commission_before: float = 0.0     # 操作前分销余额
    balance_after: float = 0.0         # 操作后真实余额
    commission_after: float = 0.0      # 操作后分销余额
    restored: bool = False             # 解锁时是否把清掉的余额还了回去
    operator_id: int = 0               # 操作的管理员 user_id
    operator_name: str = ""            # 冗余管理员用户名
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class OssUsage(SQLModel, table=True):
    """OSS 附件存储计费流水：每次走平台 OSS 的附件操作（上传/下载/中转）落一行。

    统一规则（不分 CYOK / 代理模式，见 app/core/oss_billing.py）：每人每天前 oss_free_daily
    次免费，超出后每次 oss_price_per_use 元从钱包扣（复用 WalletTransaction 预扣→结算/退款）。
    按 UTC 日界零点重置——当日计数只统计 status='used' 的行。
    生命周期：创建即 status='used'（占当日额度）；操作成功→ settle 关联 txn；操作失败→ void
    （退回已扣存储费 + 置 'void'，不占当日免费额度）。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    username: str = ""                 # 冗余存展示名，后台列表免 join
    kind: str = Field(default="", index=True)     # upscale / ephemeral / transcribe-link / ...
    title: str = ""                    # 附件/任务名（截断），便于对账
    billed: bool = False               # 本次是否收了存储费（超过当日免费额度）
    amount: float = 0.0                # 本次存储费（元；免费为 0）
    txn_id: Optional[int] = Field(default=None, index=True)  # 收费时关联的 WalletTransaction.id
    status: str = "used"               # used（占额度）/ void（操作失败已退款、不占额度）
    channel: str = "desktop"           # desktop / web / server
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class WalletTransaction(SQLModel, table=True):
    """代理模式钱包流水：官方 Key 代理调用的每笔实时扣费/退款（仿 New API 预扣→结算）。

    生命周期：pending（提交云任务时预扣，钱已从余额划走）→ settled（任务成功，结算）
    / refunded（任务失败/提交失败，原路退回）。amount_comm/amount_real 记录预扣时分别
    从分销余额/真实余额扣了多少，退款按此原路退，保证两口袋对得上。
    balance_after 是本笔最近一次变动后的「合计余额」快照，账单页直接展示无需回算。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    username: str = ""                 # 冗余展示名，后台/账单免 join
    biz: str = Field(default="", index=True)   # t2v / i2v / t2i / imageedit / video_extend / chat
    model: str = ""                    # 具体模型（wanx2.1-t2v-turbo / qwen-plus …）
    title: str = ""                    # 人话账单标题（如「文生视频 · 5秒」），个人中心直接展示
    amount: float = 0.0                # 预扣金额（元，正数）
    final_cost: float = 0.0            # 结算金额（settled 时落定；refunded 恒 0）
    amount_comm: float = 0.0           # 预扣中来自分销余额的部分
    amount_real: float = 0.0           # 预扣中来自真实余额的部分
    status: str = Field(default="pending", index=True)  # pending / settled / refunded
    task_ref: str = Field(default="", index=True)       # 云侧异步任务 id（chat 类为空）
    balance_after: float = 0.0         # 本笔最近一次变动后的合计余额快照
    channel: str = "desktop"           # desktop / web
    note: str = ""                     # 提示词摘要等补充（截断）
    error: str = ""                    # 失败原因（refunded 时）
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class GenHistory(SQLModel, table=True):
    """账号级 AI 生成历史（web 端）：取代桌面端 localStorage genHistory，按 user_id 隔离。

    记录每次生成/转写/合成任务，供功能页展示历史、恢复轮询、重看产物。web 端固定代理模式
    （mode 恒为 official）。权威账单在 WalletTransaction；本表偏「产物与展示」，cost 冗余留痕。
    task_ref 与 WalletTransaction.task_ref / 云侧异步任务 id 对齐，用于恢复轮询。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    kind: str = Field(default="", index=True)   # t2v/i2v/t2i/imageedit/video_extend/vl-prompt/chat/title-topics/asr/voice_enroll/tts/retalk/upscale/synth
    mode: str = "official"               # web 端固定代理模式
    title: str = ""                      # 人话标题（如「文生视频 · 5秒」）
    task_ref: str = Field(default="", index=True)   # 云侧异步任务 id / 关联 WalletTransaction.task_ref
    status: str = Field(default="pending", index=True)  # pending/running/success/failed
    inputs_json: str = Field(default="", sa_column=Column(Text))   # 输入摘要（提示词/参数，JSON）
    outputs_json: str = Field(default="", sa_column=Column(Text))  # 产物（直链数组/文本，JSON）
    cost: float = 0.0                    # 本次实际扣费（元，展示用；权威在 WalletTransaction）
    error: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class RedemptionBatch(SQLModel, table=True):
    """兑换码批次：一次批量生成的元数据（囤货/企业批量采购），便于统计与追溯。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    plan_code: str = ""                # 套餐档位（all / video-download / ...）
    tool: str = ""                     # 目标工具（多数=plan_code；全平台传 "all"）
    period: str = "monthly"            # monthly / yearly
    count: int = 0                     # 本批生成数量
    redeem_deadline: Optional[datetime] = None  # 兑换截止时间（过此不可再兑换）；None=不限
    note: str = ""
    created_by: int = 0                # 生成者（管理员 user_id）
    created_at: datetime = Field(default_factory=datetime.utcnow)


class RedemptionCode(SQLModel, table=True):
    """兑换码：兑换即按 plan_code+period 开通/续期套餐（复用 billing.activate_subscription）。

    redeem_deadline 是「码本身能否被兑换」的截止时间，不等于会员到期；会员时长由 period 滚动授予。
    一码一次：status 由 unused → used（并发下用条件更新影响行数兜底，见 /api/redeem）。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    plan_code: str = ""
    tool: str = ""                     # 目标工具（多数=plan_code；全平台传 "all"）
    period: str = "monthly"            # monthly / yearly
    status: str = Field(default="unused", index=True)  # unused / used / disabled
    used_by: Optional[int] = Field(default=None, index=True)
    used_at: Optional[datetime] = None
    redeem_deadline: Optional[datetime] = None  # 兑换截止时间；None=不限
    batch_id: Optional[int] = Field(default=None, index=True)
    note: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ---------- AI 爆款内容工作台（工具 id: content-workbench，路由 /api/wb/*） ----------
class WbItem(SQLModel, table=True):
    """工作台素材（内容池条目）——合规锚点：user_id 必有属主，全部查询按属主过滤。

    只存元数据与文案文本：不存平台视频直链（时效性）、不落视频文件（留存最小化）。
    source_channel 标记来路（合规审计）：user_import 链接导入 / manual 手动粘贴 / hot_ref 热点引用。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    platform: str = Field(default="manual", index=True)  # wxvideo/xhs/douyin/bilibili/kuaishou/news/manual
    source_url: str = Field(default="", max_length=1024)  # manual 为空；同 user+url 幂等去重
    title: str = Field(default="", max_length=512)
    author_name: str = ""
    cover_url: str = Field(default="", max_length=1024)
    content_text: str = Field(default="", sa_column=Column(Text))  # 文案：粘贴 / ASR 转写 / 热点摘要
    text_status: str = Field(default="none", index=True)  # none/extracting/done/failed
    text_error: str = ""                                  # 提取失败原因（展示用）
    source_channel: str = Field(default="user_import", index=True)  # user_import/manual/hot_ref
    duration_sec: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)


class WbTemplate(SQLModel, table=True):
    """体裁模板（6 内置 seed，后台可编辑文本/启停）。template_text 不下发普通用户前端。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    key: str = Field(index=True, unique=True)   # xhs/douyin_script/wxvideo/wxgzh/seo/video_script
    name: str = ""
    template_text: str = Field(default="", sa_column=Column(Text))
    output_rules_json: str = Field(default="", sa_column=Column(Text))  # 前端校验提示用（字数/标签数）
    status: str = Field(default="on", index=True)   # on / off
    sort: int = 0


class WbCreation(SQLModel, table=True):
    """创作任务：素材集 + 模式的容器。素材创建时转快照（items_snapshot_json），删素材不伤追溯。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    items_snapshot_json: str = Field(default="", sa_column=Column(Text))  # [{title,content,platform},...]
    mode: str = "single"              # single 单条改写 / fusion 多条融合 / imitate 仿写（首条=风格骨架）
    topic: str = Field(default="", max_length=200)   # imitate 的「我的新主题」；其余模式为空
    extra_instruction: str = Field(default="", max_length=1000)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class WbCreationVersion(SQLModel, table=True):
    """生成版本（版本链）：微调/转体裁挂 parent_id；content_json 为 {title,body,tags[]}（解析失败降级 {body}）。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    creation_id: int = Field(index=True)
    parent_id: Optional[int] = Field(default=None)   # NULL=首版
    template_key: str = Field(default="", index=True)
    style_id: Optional[int] = Field(default=None)    # M2 风格库预留，M1 恒 NULL
    instruction: str = Field(default="", max_length=500)  # 微调指令；首版为空
    content_json: str = Field(default="", sa_column=Column(Text))
    model: str = ""
    total_tokens: int = 0
    cost: float = 0.0
    status: str = Field(default="done", index=True)  # done / failed
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ---------- 爆款工作台 M2：风格库（分类 / 博主 / 样本 / 风格卡） ----------
class WbCategory(SQLModel, table=True):
    """垂类分类（douyin/xhs 各自维护）；(platform,name) 唯一，运营可增改停用。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    platform: str = Field(index=True)          # douyin / xhs
    name: str = ""
    sort: int = 0
    status: str = Field(default="on", index=True)   # on / off


class WbBlogger(SQLModel, table=True):
    """博主库（❗运营内部资产：仅 admin 路由可查，任何用户侧接口不下发）。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    category_id: int = Field(index=True)
    platform: str = Field(index=True)          # douyin / xhs
    name: str = ""                             # 博主内部展示名（绝不出现在用户侧）
    home_url: str = Field(default="", max_length=1024)
    note: str = ""
    status: str = Field(default="active", index=True)  # active / off
    created_at: datetime = Field(default_factory=datetime.utcnow)


class WbStyleSample(SQLModel, table=True):
    """风格样本（文本快照独立留存——来源内容池条目被删不影响样本）。"""
    id: Optional[int] = Field(default=None, primary_key=True)
    blogger_id: int = Field(index=True)
    title: str = Field(default="", max_length=512)
    content: str = Field(default="", sa_column=Column(Text))
    source: str = "manual"                     # manual 手动粘贴 / item 从内容池带入
    created_at: datetime = Field(default_factory=datetime.utcnow)


class WbStyleCard(SQLModel, table=True):
    """风格卡（平台资产）：匿名风格名对用户展示；blogger_id 仅内部溯源。

    style_card_json 为蒸馏产出的结构化卡片；skill_prompt 由卡片模板化渲染（编辑保存即重渲染），
    生成时注入 system。状态机 draft → published ↔ off；每博主一张卡（M2 约定 1:1）。
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    blogger_id: int = Field(index=True)
    category_id: int = Field(index=True)
    platform: str = Field(index=True)
    name: str = ""                             # 匿名风格名（人工保证不含真人姓名/账号名）
    style_card_json: str = Field(default="", sa_column=Column(Text))
    skill_prompt: str = Field(default="", sa_column=Column(Text))
    status: str = Field(default="draft", index=True)   # draft / published / off
    sort: int = 0
    sample_count: int = 0
    model: str = ""
    cost: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# 默认垂类分类（init_db 首次播种；之后以数据库为准，运营后台可改）
DEFAULT_WB_CATEGORIES = [
    {"platform": "douyin", "name": "剧情搞笑", "sort": 10},
    {"platform": "douyin", "name": "知识科普", "sort": 20},
    {"platform": "douyin", "name": "美食", "sort": 30},
    {"platform": "douyin", "name": "母婴亲子", "sort": 40},
    {"platform": "douyin", "name": "三农", "sort": 50},
    {"platform": "douyin", "name": "好物测评", "sort": 60},
    {"platform": "xhs", "name": "美妆护肤", "sort": 10},
    {"platform": "xhs", "name": "穿搭", "sort": 20},
    {"platform": "xhs", "name": "家居生活", "sort": 30},
    {"platform": "xhs", "name": "母婴", "sort": 40},
    {"platform": "xhs", "name": "美食教程", "sort": 50},
    {"platform": "xhs", "name": "旅行攻略", "sort": 60},
]


def seed_wb_categories(session: Session) -> None:
    """首次播种垂类分类；已存在的 (platform,name) 不覆盖（保留后台改动）。"""
    for c in DEFAULT_WB_CATEGORIES:
        if not session.exec(select(WbCategory).where(
                WbCategory.platform == c["platform"], WbCategory.name == c["name"])).first():
            session.add(WbCategory(**c))
    session.commit()


# 默认凭证槽位（init_db 首次播种空记录，供后台填写）
DEFAULT_COOKIES = [
    {"platform": "yuanbao", "name": "腾讯元宝（视频号解析）", "note": "登录 yuanbao.tencent.com 后复制整段 Cookie"},
    {"platform": "xhs",     "name": "小红书",                "note": "登录 xiaohongshu.com 后复制整段 Cookie 或 storage_state"},
    {"platform": "douyin",  "name": "抖音",                  "note": "登录 douyin.com 后复制整段 Cookie 或 storage_state"},
    {"platform": "bilibili","name": "哔哩哔哩",              "note": "登录 bilibili.com 后复制整段 Cookie（含 SESSDATA 可解锁更高清晰度）"},
    {"platform": "kuaishou","name": "快手",                  "note": "登录 kuaishou.com 后复制整段 Cookie（含 did 等；风控较轻）"},
    {"platform": "tiktok",  "name": "TikTok",                "note": "登录 tiktok.com 后复制整段 Cookie 或 storage_state（海外站点，需能访问 tiktok.com 的网络环境）"},
]


# 默认套餐（init_db 首次播种；之后以数据库为准，可在后台修改）
# 计费模型（2026-07 统一）：全平台只有两种付费方式，不再按单平台/按功能分别计费。
#   - free：免费版，仅「文本导出」（视频下载需全平台VIP + 后台开通下载权限）。
#   - all：全平台VIP，一价解锁全部平台全部功能，不限次数。月付 ¥39.9 / 年付 ¥399。
#   - 年付价用 annual_discount 精确落到目标价（39.9→399）：年付 = round(monthly_price*12*annual_discount, 2)。
#   - 旧的单平台档位（video-download/xhs/douyin/kuaishou/bilibili）已下线；seed_plans 会自动停用，
#     历史已购用户的 Entitlement 仍以其档位有效至到期（get_plan 不按 enabled 过滤），不受影响。
DEFAULT_PLANS = [
    {"code": "free",           "name": "免费版", "name_en": "Free",     "monthly_price": 0.0,  "monthly_quota": 0, "is_unlimited": False, "sort": 0},
    {"code": "all",            "name": "全平台VIP", "name_en": "All-platform VIP",  "monthly_price": 39.9, "monthly_quota": -1, "is_unlimited": True, "annual_discount": round(399 / 478.8, 6), "sort": 20},
]

# 全平台VIP 的「原价」（划线价，仅营销展示，不入库、不参与计费）。
PLAN_ORIGINAL_PRICE = {
    "all": {"monthly": 59.9, "yearly": 599.0},
}


# ---------- Video insight jobs: account reports, media ownership and resumable stages ----------
from sqlalchemy.dialects.mysql import LONGTEXT as _ViLongText

_VI_TEXT = Text().with_variant(_ViLongText(), "mysql")

class EphemeralMediaRef(SQLModel, table=True):
    __tablename__ = "vi_media_ref"
    file_id: str = Field(primary_key=True, max_length=64)
    user_id: int = Field(index=True)
    object_key: str = Field(max_length=255)
    media_url: str = Field(sa_column=Column(_VI_TEXT))
    storage_kind: str = "mount"
    size: int = 0
    duration_ms: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: datetime = Field(index=True)
    deleted: bool = False

class VideoInsightJob(SQLModel, table=True):
    __tablename__ = "vi_job"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_vi_job_request"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    request_id: str = Field(max_length=80)
    task_kind: str = Field(default="full_prompt_legacy", max_length=24, index=True)
    source_json: str = Field(default="{}", sa_column=Column(_VI_TEXT))
    status: str = Field(default="pending", index=True)
    attempt_no: int = 1
    visual_status: str = "pending"
    asr_status: str = "pending"
    ocr_status: str = "pending"
    analysis_status: str = "pending"
    visual_json: str = Field(default="{}", sa_column=Column(_VI_TEXT))
    transcript_json: str = Field(default="{}", sa_column=Column(_VI_TEXT))
    ocr_json: str = Field(default="{}", sa_column=Column(_VI_TEXT))
    analysis_json: str = Field(default="{}", sa_column=Column(_VI_TEXT))
    media_url: str = Field(default="", sa_column=Column(_VI_TEXT))
    duration_ms: int = 0
    title: str = Field(default="", max_length=255)
    error: str = Field(default="", max_length=300)
    cost: float = 0
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None

class VideoInsightAttempt(SQLModel, table=True):
    __tablename__ = "vi_attempt"
    __table_args__ = (UniqueConstraint("job_id", "attempt_no", name="uq_vi_attempt"),
                      UniqueConstraint("user_id", "request_id", name="uq_vi_attempt_request"))
    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(index=True)
    user_id: int = Field(index=True)
    attempt_no: int
    request_id: str = Field(max_length=80)
    source_json: str = Field(sa_column=Column(_VI_TEXT))
    created_at: datetime = Field(default_factory=datetime.utcnow)

class VideoInsightStage(SQLModel, table=True):
    __tablename__ = "vi_stage"
    __table_args__ = (UniqueConstraint("job_id", "attempt_no", "stage", name="uq_vi_stage"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(index=True)
    attempt_no: int
    stage: str = Field(max_length=20)
    status: str = "pending"
    wallet_txn_id: Optional[int] = None
    provider_task_id: str = Field(default="", max_length=150)
    result_json: str = Field(default="{}", sa_column=Column(_VI_TEXT))
    usage_json: str = Field(default="{}", sa_column=Column(_VI_TEXT))
    model: str = Field(default="", max_length=100)
    error: str = Field(default="", max_length=300)
    cost: float = 0
    started_at: datetime = Field(default_factory=datetime.utcnow)
    finished_at: Optional[datetime] = None

class VideoInsightQuote(SQLModel, table=True):
    __tablename__ = "vi_quote"
    quote_id: str = Field(primary_key=True, max_length=64)
    user_id: int = Field(index=True)
    kind: str = "model"
    task_kind: str = Field(default="full_prompt_legacy", max_length=24, index=True)
    fingerprint: str = Field(max_length=64)
    snapshot_json: str = Field(sa_column=Column(_VI_TEXT))
    expires_at: datetime = Field(index=True)


class VideoInsightArtifactSession(SQLModel, table=True):
    __tablename__ = "vi_artifact_session"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="uq_vi_artifact_request"),
    )
    id: str = Field(primary_key=True, max_length=64)
    user_id: int = Field(index=True)
    request_id: str = Field(max_length=80)
    source_fingerprint: str = Field(index=True, max_length=64)
    analysis_depth: str = Field(max_length=16)
    purpose: str = Field(default="official_full", index=True, max_length=20)
    status: str = Field(default="issued", index=True, max_length=16)
    manifest_json: str = Field(sa_column=Column(_VI_TEXT))
    manifest_fingerprint: str = Field(index=True, max_length=64)
    reused_from_session_id: str = Field(default="", max_length=64)
    consumed_job_id: Optional[int] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: datetime = Field(index=True)
    completed_at: Optional[datetime] = None
    consumed_at: Optional[datetime] = None


class VideoInsightArtifact(SQLModel, table=True):
    __tablename__ = "vi_artifact"
    __table_args__ = (
        UniqueConstraint("session_id", "client_id", name="uq_vi_artifact_client"),
    )
    id: str = Field(primary_key=True, max_length=64)
    session_id: str = Field(index=True, max_length=64)
    client_id: str = Field(max_length=32)
    role: str = Field(index=True, max_length=24)
    object_key: str = Field(max_length=255)
    content_type: str = Field(max_length=64)
    size_bytes: int
    sha256: str = Field(max_length=64)
    timestamp_ms: Optional[int] = None

class VideoInsightMediaPreparation(SQLModel, table=True):
    __tablename__ = "vi_preparation"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_vi_prep_request"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    request_id: str = Field(max_length=80)
    source_json: str = Field(sa_column=Column(_VI_TEXT))
    status: str = Field(default="pending", index=True)
    result_json: str = Field(default="{}", sa_column=Column(_VI_TEXT))
    attachment_id: Optional[int] = None
    error: str = Field(default="", max_length=300)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


def get_session() -> Session:
    return Session(engine)


def gen_referral_code(session: Session) -> str:
    for _ in range(20):
        code = secrets.token_hex(4)  # 8 位十六进制
        if not session.exec(select(User).where(User.referral_code == code)).first():
            return code
    return secrets.token_hex(6)


def gen_redemption_code(session: Session) -> str:
    """生成全局唯一兑换码（16 位大写十六进制，查重）。"""
    for _ in range(20):
        code = secrets.token_hex(8).upper()  # 16 位
        if not session.exec(select(RedemptionCode).where(RedemptionCode.code == code)).first():
            return code
    return secrets.token_hex(12).upper()


def seed_plans(session: Session) -> None:
    """播种默认套餐：新增缺失的 code（不覆盖已存在的，保留后台改动）；
    并停用不在当前套餐目录里的旧档位（如 junior/mid/premium），避免旧价继续展示。"""
    managed = {p["code"] for p in DEFAULT_PLANS}
    for p in DEFAULT_PLANS:
        if not session.exec(select(Plan).where(Plan.code == p["code"])).first():
            session.add(Plan(**p))
    # 停用旧的等级套餐（免费保留；其余非目录内的一律 disabled）
    for pl in session.exec(select(Plan)).all():
        if pl.code not in managed and pl.enabled:
            pl.enabled = False
            session.add(pl)
    session.commit()


def get_plan(session: Session, code: str) -> Optional["Plan"]:
    return session.exec(select(Plan).where(Plan.code == code)).first()


def seed_cookies(session: Session) -> None:
    """首次播种平台凭证槽位（空值，供后台填写）；已存在的不覆盖。"""
    for c in DEFAULT_COOKIES:
        if not session.exec(select(PlatformCookie).where(PlatformCookie.platform == c["platform"])).first():
            session.add(PlatformCookie(**c))
    session.commit()


DEFAULT_CONTENTS = [
    {"slug": "about", "title": "关于 ToolKit", "title_en": "About ToolKit",
     "content_en": "ToolKit is a desktop tool for collecting and downloading content from supported platforms, including Xiaohongshu, Douyin, Bilibili and Kuaishou. Paste a share link to parse and download supported videos.\n\nAdministrators can edit this page under About / Help.",
     "content": ("ToolKit 是一款多平台内容采集与下载的桌面工具，支持小红书、抖音、"
                 "B站、快手等平台的分享链接一键解析与下载。\n\n本页内容可在管理后台「关于/帮助」中维护。")},
    {"slug": "help", "title": "帮助中心", "title_en": "Help Center",
     "content_en": "## Frequently asked questions\n\n**How do I download a video?**\nOpen Video Download & Transcription and paste a share link. The platform is detected automatically. Save the video or extract its spoken text.\n\n**Where are downloaded files saved?**\nThe desktop app saves files to your system Downloads folder by default. Check or change the location in Settings > Download folder.\n\n**How do I report a problem?**\nSubmit feedback under Settings > Feedback.\n\nAdministrators can edit this page under About / Help.",
     "content": ("## 常见问题\n\n**如何下载视频？**\n打开「视频下载与转文本」，粘贴分享链接自动识别平台，即可保存视频到本地或提取口播文案。\n\n"
                 "**下载文件保存到哪里？**\n默认保存到系统「下载」文件夹，可在「设置 → 下载目录」查看或更改。\n\n"
                 "**遇到问题怎么办？**\n在「设置 → 问题反馈」提交，我们会尽快处理。\n\n本页内容可在管理后台「关于/帮助」中维护。")},
]


def seed_contents(session: Session) -> None:
    """首次播种关于/帮助内容页；已存在的 slug 不覆盖（保留后台改动）。"""
    for c in DEFAULT_CONTENTS:
        if not session.exec(select(AppContent).where(AppContent.slug == c["slug"])).first():
            session.add(AppContent(**c))
    session.commit()


# 工作台体裁模板（init_db 首次播种；之后以数据库为准，后台可编辑文本/启停）。
# template_text 只描述体裁要求；JSON 输出结构约定与合规底线统一放 system（见 content_workbench/prompts.py）。
DEFAULT_WB_TEMPLATES = [
    {"key": "xhs", "name": "小红书文案", "sort": 10,
     "output_rules_json": '{"title_max": 20, "body_max": 1000, "tags_min": 3, "tags_max": 8}',
     "template_text": (
         "体裁：小红书图文笔记文案。\n"
         "- 标题 ≤20 字，有钩子（悬念/数字/反差/痛点），可用 1 个贴合的 emoji。\n"
         "- 正文 300~800 字，口语化、姐妹分享感；分 3~5 个小段，每段可用 emoji 开头；"
         "多用短句与换行，痛点共鸣开场，干货分点，结尾引导收藏/评论互动。\n"
         "- 话题标签 3~8 个，贴合内容与人群，不堆无关热词。")},
    {"key": "douyin_script", "name": "抖音口播稿", "sort": 20,
     "output_rules_json": '{"title_max": 20, "body_max": 600, "tags_min": 2, "tags_max": 6}',
     "template_text": (
         "体裁：抖音短视频口播稿（45~60 秒，约 250~400 字）。\n"
         "- 前 3 秒必须是强钩子（悬念/冲突/反常识/直击痛点），第一句抓住注意力。\n"
         "- 全程口语，短句、有节奏，像对着镜头跟一个人说话；每 10~15 秒一个信息点或情绪点防划走。\n"
         "- 结尾 1 句引导（关注/评论/转发），自然不生硬。\n"
         "- title 字段给视频标题（≤20 字），body 为完整口播稿，可用（停顿）（转场）标注节奏。")},
    {"key": "wxvideo", "name": "视频号文案", "sort": 30,
     "output_rules_json": '{"title_max": 22, "body_max": 800, "tags_min": 2, "tags_max": 6}',
     "template_text": (
         "体裁：微信视频号文案（面向 30+ 微信生态用户，语气可信、克制、有温度）。\n"
         "- 标题 ≤22 字，价值感/共鸣型钩子，少用夸张词。\n"
         "- 正文 200~600 字，观点清晰、叙述真诚，适合转发到朋友圈的口吻；结尾可轻引导点赞/转发。\n"
         "- 话题标签 2~6 个（#话题 形式的关键词即可）。")},
    {"key": "wxgzh", "name": "公众号文章", "sort": 40,
     "output_rules_json": '{"title_max": 30, "body_max": 3000, "tags_min": 0, "tags_max": 5}',
     "template_text": (
         "体裁：微信公众号文章（800~2000 字深度图文）。\n"
         "- 标题 ≤30 字，信息量与好奇心兼顾，避免标题党过度承诺。\n"
         "- 结构：开头 2~3 段建立共鸣或抛出问题 → 主体 3~5 个小节（每节一个小标题，用【】或数字标注）"
         "层层展开 → 结尾总结升华 + 引导在看/关注。\n"
         "- 语言书面但不僵硬，观点有支撑；段落短、多留白，适合手机阅读。\n"
         "- tags 给 0~5 个文末关键词。")},
    {"key": "seo", "name": "SEO 文案", "sort": 50,
     "output_rules_json": '{"title_max": 30, "body_max": 2500, "tags_min": 3, "tags_max": 8}',
     "template_text": (
         "体裁：SEO 搜索优化文章（目标：搜索引擎收录与长尾词覆盖）。\n"
         "- 标题 ≤30 字，包含核心关键词，前置重要词。\n"
         "- 正文 800~2000 字：首段 100 字内点题并自然带出核心关键词；主体用小标题分节"
         "（覆盖 3~5 个相关长尾问题，模拟「用户会搜什么」）；关键词自然融入，密度适中不堆砌；"
         "结尾给行动建议或总结。\n"
         "- tags 给 3~8 个目标关键词（核心词 + 长尾词）。")},
    {"key": "video_script", "name": "视频脚本", "sort": 60,
     "output_rules_json": '{"title_max": 24, "body_max": 2000, "tags_min": 0, "tags_max": 6}',
     "template_text": (
         "体裁：短视频分镜脚本（60~120 秒成片）。\n"
         "- title 给视频主题名（≤24 字）。\n"
         "- body 按分镜表输出，每个镜头一行，格式：「镜头N｜画面：…｜口播/字幕：…｜时长：约X秒」。\n"
         "- 镜头 1 必须是 3 秒内的强钩子画面+台词；中段每个镜头承载一个信息点；"
         "结尾镜头带互动引导；总时长控制在目标范围。\n"
         "- 画面描述具体可拍（场景/景别/动作），不写无法执行的抽象描述。")},
]


def seed_wb_templates(session: Session) -> None:
    """首次播种工作台体裁模板；已存在的 key 不覆盖（保留后台改动）。"""
    for t in DEFAULT_WB_TEMPLATES:
        if not session.exec(select(WbTemplate).where(WbTemplate.key == t["key"])).first():
            session.add(WbTemplate(**t))
    session.commit()


def get_platform_cookie(session: Session, platform: str) -> Optional["PlatformCookie"]:
    row = session.exec(select(PlatformCookie).where(PlatformCookie.platform == platform)).first()
    return row if (row and row.enabled) else None


def _setting_to_str(val) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val)


def seed_settings(session: Session) -> None:
    """首次把 .env 现值播种进 setting 表；已存在的 key 不覆盖（保留后台改动）。

    is_secret 的项若已配置主密钥则加密入库，否则留空（读取时回落 .env）。
    这样『迁库即迁配置』：首启后 DB 即为唯一可信源，.env 仅兜底。
    """
    from app.core import crypto
    for d in SETTING_DEFS:
        key = d["key"]
        if session.exec(select(Setting).where(Setting.key == key)).first():
            continue
        env_val = getattr(settings, key, None)
        sval = ""
        if env_val is not None and env_val != "":
            raw = _setting_to_str(env_val)
            if d["is_secret"] or key in {"oss_access_key_id", "allow_register", "proxy_enabled", "video_upscale_enabled"}:
                sval = ""  # Do not copy environment secrets into the database.
            else:
                sval = raw
        session.add(Setting(key=key, value=sval, group=d["group"], is_secret=d["is_secret"]))
    session.commit()


def create_all_tables() -> None:
    """幂等建表（CREATE TABLE IF NOT EXISTS，MySQL，不删数据、不改结构）。

    供运维面板『初始化/校验数据库』按钮调用：新增的 setting/opstask 等缺失表会被补建。
    """
    # 广告成片工坊的 ad_* 表同理（OpenSpec change: add-ad-studio）。
    import app.tools.ad_studio.models  # noqa: F401
    # 剪辑器的 edit_* 表同理（OpenSpec change: add-edit-project-edl）。
    import app.tools.editor.models  # noqa: F401
    # 作品广场的 sc_* 表同理。
    import app.tools.showcase.models  # noqa: F401
    # 评论工具 SaaS 的 comment_* 表同理（混合 SaaS 架构五个 change）。
    import app.tools.comment.models  # noqa: F401
    # Desktop 评论工作台的会员扩容与匿名账号占位。
    import app.tools.desktop_comment.models  # noqa: F401
    import app.tools.creation.models  # noqa: F401
    import app.tools.creation.output_models  # noqa: F401
    import app.tools.creation_templates.models  # noqa: F401
    import app.tools.content_variants.models  # noqa: F401
    import app.tools.script.models  # noqa: F401
    import app.tools.creation.analysis_models  # noqa: F401
    import app.tools.content_observation.models  # noqa: F401
    SQLModel.metadata.create_all(engine)


def _ensure_additive_columns() -> None:
    """幂等补建「新增列」（MySQL 无 ADD COLUMN IF NOT EXISTS，先查 information_schema 再 ALTER）。

    仅做非破坏的加列，不改类型/不删列。`user.is_svip`（SVIP 开关，合并原
    allow_download/allow_openapi）默认 0——历史数据不迁移，一律按「未开启 SVIP」起步，
    需管理员后台逐个开通或由「缴费自动开 SVIP」置真。旧列 allow_download/allow_openapi
    的删除见 docs/scripts 的手动迁移脚本（本函数不再补建它们）。
    """
    global _xpay_transaction_uniqueness_ready
    _xpay_transaction_uniqueness_ready = False
    from sqlalchemy import text
    with engine.begin() as conn:
        # Compatibility with an early closed-loop development schema. This only
        # adds provenance; old rows remain unknown rather than picking latest.
        co_sources = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() "
            "AND table_name = 'co_derivation' AND column_name = 'selected_sources'"
        )).scalar()
        if not co_sources:
            conn.execute(text("ALTER TABLE co_derivation ADD COLUMN selected_sources JSON NULL"))
            conn.execute(text("UPDATE co_derivation SET selected_sources = JSON_OBJECT() WHERE selected_sources IS NULL"))
        # create_all_tables normally creates new tables. Keep an explicit,
        # idempotent additive path for older deployments whose metadata create
        # step was skipped or partially applied.
        has_xpay_callback_replay = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema = DATABASE() AND table_name = 'xpaycallbackreplay'"
        )).scalar()
        if not has_xpay_callback_replay:
            conn.execute(text(
                "CREATE TABLE `xpaycallbackreplay` ("
                "`id` INT NOT NULL AUTO_INCREMENT, "
                "`signature` VARCHAR(40) NOT NULL, "
                "`timestamp` VARCHAR(20) NOT NULL, "
                "`nonce` VARCHAR(128) NOT NULL, "
                "`method` VARCHAR(8) NOT NULL, "
                "`body_sha256` VARCHAR(64) NOT NULL, "
                "`status` VARCHAR(16) NOT NULL DEFAULT 'processing', "
                "`created_at` DATETIME NOT NULL, "
                "PRIMARY KEY (`id`), "
                "UNIQUE KEY `uk_xpay_callback_replay_request` "
                "(`signature`, `timestamp`, `nonce`, `method`), "
                "UNIQUE KEY `uk_xpay_callback_replay_triple` "
                "(`signature`, `timestamp`, `nonce`), "
                "KEY `ix_xpaycallbackreplay_created_at` (`created_at`)"
                ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
            ))

        exists_svip = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = 'user' "
            "AND column_name = 'is_svip'"
        )).scalar()
        if not exists_svip:
            conn.execute(text(
                "ALTER TABLE `user` ADD COLUMN `is_svip` TINYINT(1) "
                "NOT NULL DEFAULT 0 COMMENT '是否开启SVIP 1/0（会员有效时可下载+开放平台）'"
            ))
            # 历史数据不迁移：全部按未开启 SVIP 起步（不回填）。

        # 保留 ad_style_template 历史来源 ID 的唯一索引，与当前模型结构一致。
        # 热点取材已退役，新样板不再写入该 ID；这里仅兼容既有数据库结构。
        # MySQL 唯一索引允许多个 NULL，手工建的样板（该列为 NULL）不受影响。
        has_ad_tpl = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema = DATABASE() AND table_name = 'ad_style_template'"
        )).scalar()
        if has_ad_tpl:
            exists_uk = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.statistics "
                "WHERE table_schema = DATABASE() AND table_name = 'ad_style_template' "
                "AND index_name = 'uk_ad_tpl_hotspot_content'"
            )).scalar()
            if not exists_uk:
                conn.execute(text(
                    "ALTER TABLE `ad_style_template` "
                    "ADD UNIQUE KEY `uk_ad_tpl_hotspot_content` (`hotspot_content_id`)"
                ))

        # guestusage：本表 2026-09 由 create_all 建出，早期版本没写 max_length，
        # 三列都是 VARCHAR(255)，装不下分享口令与解析报错（写流水时 1406 → 接口 500）。
        # 只加宽、不缩窄，重复执行安全。
        has_guest_usage = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema = DATABASE() AND table_name = 'guestusage'"
        )).scalar()
        if has_guest_usage:
            for col, want, ddl in GUEST_USAGE_WIDEN:
                cur = conn.execute(text(
                    "SELECT character_maximum_length FROM information_schema.columns "
                    "WHERE table_schema = DATABASE() AND table_name = 'guestusage' "
                    "AND column_name = :c"
                ), {"c": col}).scalar()
                if cur is not None and int(cur) < want:
                    conn.execute(text(f"ALTER TABLE `guestusage` MODIFY COLUMN `{col}` {ddl}"))

        # 逐列查 information_schema 再 ALTER，非破坏、可重复执行。
        from app.tools.ad_studio.models import AD_TEMPLATE_COLUMNS
        from app.tools.editor.models import MEDIA_ASSET_COLUMNS
        for table, cols in (("mediaasset", MEDIA_ASSET_COLUMNS),
                            ("ad_style_template", AD_TEMPLATE_COLUMNS)):
            has_table = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema = DATABASE() AND table_name = :t"
            ), {"t": table}).scalar()
            if not has_table:
                continue
            for col, ddl in cols:
                exists_col = conn.execute(text(
                    "SELECT COUNT(*) FROM information_schema.columns "
                    "WHERE table_schema = DATABASE() AND table_name = :t "
                    "AND column_name = :c"
                ), {"t": table, "c": col}).scalar()
                if not exists_col:
                    conn.execute(text(f"ALTER TABLE `{table}` ADD COLUMN `{col}` {ddl}"))

        # 视频理解任务拆为对白提取与完整提示词。历史记录保留旧任务类型，
        # 以便新版客户端继续只读旧的 schema v2 报告。
        for table in ("vi_job", "vi_quote"):
            has_table = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema = DATABASE() AND table_name = :t"
            ), {"t": table}).scalar()
            if not has_table:
                continue
            exists_task_kind = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t "
                "AND column_name = 'task_kind'"
            ), {"t": table}).scalar()
            if not exists_task_kind:
                conn.execute(text(
                    f"ALTER TABLE `{table}` ADD COLUMN `task_kind` VARCHAR(24) "
                    "NOT NULL DEFAULT 'full_prompt_legacy'"
                ))
                conn.execute(text(
                    f"CREATE INDEX `ix_{table}_task_kind` "
                    f"ON `{table}` (`task_kind`)"
                ))

        # 支付订单新增字段必须自动兼容既有实例；表由 create_all_tables 保证存在。
        for col, ddl in PAY_ORDER_COLUMNS.items():
            exists_col = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = 'payorder' "
                "AND column_name = :c"
            ), {"c": col}).scalar()
            if not exists_col:
                conn.execute(text(f"ALTER TABLE `payorder` ADD COLUMN `{col}` {ddl}"))

        # 新列自身必须先保持唯一；否则数据库无法提供并发抢占保护，支付发放保持禁用。
        duplicate_new_xpay_ids = conn.execute(text(
            "SELECT COUNT(*) FROM ("
            "SELECT `xpay_transaction_id` FROM `payorder` "
            "WHERE `xpay_transaction_id` IS NOT NULL AND `xpay_transaction_id` <> '' "
            "GROUP BY `xpay_transaction_id` HAVING COUNT(*) > 1"
            ") AS `duplicate_non_null_xpay_transaction_ids`"
        )).scalar()
        if duplicate_new_xpay_ids:
            logger.critical(
                "XPay settlement disabled: duplicate non-null xpay_transaction_id "
                "values require operator reconciliation"
            )
        else:
            exists_xpay_tx_uk = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.statistics "
                "WHERE table_schema = DATABASE() AND table_name = 'payorder' "
                "AND index_name = 'uk_payorder_xpay_transaction'"
            )).scalar()

            duplicate_legacy_provider_ids = conn.execute(text(
                "SELECT COUNT(*) FROM ("
                "SELECT `provider_id` FROM `payorder` "
                "WHERE `method` = 'wx_xpay' AND `xpay_transaction_id` IS NULL "
                "AND `provider_id` <> '' "
                "GROUP BY `provider_id` HAVING COUNT(*) > 1"
                ") AS `duplicate_legacy_provider_ids`"
            )).scalar()
            if duplicate_legacy_provider_ids:
                logger.error(
                    "XPay legacy provider_id duplicates were left unbackfilled; "
                    "the new transaction unique index remains enforced"
                )

            backfill_legacy_xpay = text(
                "UPDATE `payorder` AS `legacy` "
                "LEFT JOIN ("
                "SELECT `provider_id` FROM `payorder` "
                "WHERE `method` = 'wx_xpay' AND `xpay_transaction_id` IS NULL "
                "AND `provider_id` <> '' "
                "GROUP BY `provider_id` HAVING COUNT(*) > 1"
                ") AS `ambiguous` ON `ambiguous`.`provider_id` = `legacy`.`provider_id` "
                "LEFT JOIN `payorder` AS `claimed` "
                "ON `claimed`.`xpay_transaction_id` = `legacy`.`provider_id` "
                "AND `claimed`.`id` <> `legacy`.`id` "
                "SET `legacy`.`xpay_transaction_id` = `legacy`.`provider_id` "
                "WHERE `legacy`.`method` = 'wx_xpay' "
                "AND `legacy`.`status` IN ('paid', 'refunded') "
                "AND `legacy`.`xpay_transaction_id` IS NULL "
                "AND `legacy`.`provider_id` <> '' "
                "AND `ambiguous`.`provider_id` IS NULL AND `claimed`.`id` IS NULL"
            )

            # 无歧义时保留升级顺序（先回填、后建索引）；有歧义时先保护新交易，
            # 再仅回填不在 ambiguous 集合内的安全值。
            if not duplicate_legacy_provider_ids:
                conn.execute(backfill_legacy_xpay)
            if not exists_xpay_tx_uk:
                conn.execute(text(
                    "ALTER TABLE `payorder` ADD UNIQUE KEY "
                    "`uk_payorder_xpay_transaction` (`xpay_transaction_id`)"
                ))
            _xpay_transaction_uniqueness_ready = True
            if duplicate_legacy_provider_ids:
                conn.execute(backfill_legacy_xpay)

        # 干净实例补强 user+tool 唯一性；若历史库已有重复行，不自动删改权益数据。
        exists_entitlement_uk = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.statistics "
            "WHERE table_schema = DATABASE() AND table_name = 'entitlement' "
            "AND index_name = 'uk_entitlement_user_tool'"
        )).scalar()
        if not exists_entitlement_uk:
            duplicate_entitlements = conn.execute(text(
                "SELECT COUNT(*) FROM ("
                "SELECT 1 FROM `entitlement` GROUP BY `user_id`, `tool` "
                "HAVING COUNT(*) > 1"
                ") AS duplicate_entitlement_keys"
            )).scalar()
            if not duplicate_entitlements:
                conn.execute(text(
                    "ALTER TABLE `entitlement` ADD UNIQUE KEY "
                    "`uk_entitlement_user_tool` (`user_id`, `tool`)"
                ))

        exists_su = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = 'rewritejob' "
            "AND column_name = 'source_url'"
        )).scalar()
        if not exists_su:
            conn.execute(text(
                "ALTER TABLE `rewritejob` ADD COLUMN `source_url` VARCHAR(1024) "
                "NOT NULL DEFAULT '' COMMENT '链接直提文本的来源视频链接'"
            ))


def init_db() -> None:
    # 幂等建表（CREATE TABLE IF NOT EXISTS）：非破坏、只补建缺失表。
    # 首启即自建缺失表（含新增的 setting/opstask），MySQL 无需先手动跑 SQL；
    # docs/scripts/01-mysql.sql 仅作参考/手动初始化备选。
    create_all_tables()
    # 幂等补建新增列（如 user.is_svip）——容错跳过不影响启动。
    try:
        _ensure_additive_columns()
    except Exception:  # noqa: BLE001
        pass
    from app.core.auth import hash_password
    with get_session() as s:
        seed_plans(s)
        seed_cookies(s)
        seed_contents(s)
        seed_wb_templates(s)
        seed_wb_categories(s)
        from app.tools.ad_studio.models import seed_ad_industries
        seed_ad_industries(s)
        # 回填缺失的推广码
        for u in s.exec(select(User).where(User.referral_code == None)).all():  # noqa: E711
            u.referral_code = gen_referral_code(s)
            s.add(u)
        s.commit()
        # 引导管理员
        admin = s.exec(select(User).where(User.username == settings.admin_username)).first()
        if not admin:
            if len(settings.admin_password.strip()) < 8:
                raise RuntimeError("Set WXV_ADMIN_PASSWORD before creating an administrator")
            ph, salt = hash_password(settings.admin_password)
            s.add(User(username=settings.admin_username, password_hash=ph, salt=salt,
                       is_admin=True, is_svip=True,
                       referral_code=gen_referral_code(s)))
            s.commit()
        elif not admin.is_svip:
            admin.is_svip = True   # 管理员恒为 SVIP（可下载 + 开放平台）
            s.add(admin); s.commit()
    # setting 表播种：表已由上面的 create_all_tables() 建好；此处仅兜底
    # （如 create_all 因权限失败、或首次加密缺 WXV_SECRET_KEY 等异常），容错跳过不影响启动。
    try:
        with get_session() as s:
            seed_settings(s)
    except Exception:  # noqa: BLE001
        pass
