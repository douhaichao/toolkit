"""WXV_ENV selects dev, prod or the legacy futurexy profile. Process variables win."""
from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core import secret_guard

_PRIVATE = Path(__file__).resolve().parents[2] / ".private"
_APP_ENV = os.getenv("WXV_ENV", "dev").strip().lower() or "dev"
if _APP_ENV not in secret_guard.POLICY["profiles"]:
    raise RuntimeError("Invalid WXV_ENV")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WXV_",
        env_file=(_PRIVATE / ".env", _PRIVATE / f".env.{_APP_ENV}"),
        env_file_encoding="utf-8", hide_input_in_errors=True,
        extra="ignore",
    )

    # 运行环境：dev（本地/测试）/ prod（生产）
    env: str = _APP_ENV

    # 元宝登录态 cookie（第 1 步链接解析必需）；从 yuanbao.tencent.com 登录后 F12 复制
    yuanbao_cookie: str = ""

    # 元宝 cookie 每日健康检查（app.tasks.check_yuanbao_cookie 用）
    #   probe_url：一条真实的视频号分享链接，仅用于探活（不下载）；失效检测靠接口 401/403。
    #   serverchan_key：Server酱 Turbo 的 SendKey，cookie 失效时推送到微信；留空则只记日志。
    # 注：以上两项及 brand/export_cost/支付/注册开关等「运营配置」现已迁入数据库 setting 表，
    #     由后台『系统设置』维护（DB 优先，此处 .env 仅作首次播种与兜底）。见 app/core/settings_defs.py。
    yuanbao_probe_url: str = ""
    serverchan_key: str = ""

    # 敏感配置加密主密钥：setting 表中标记 is_secret 的项（支付 Secret、Server酱 key）
    # 用它对称加密后落库（Fernet）。必须留在 .env（自举，不能进库）；换库迁移时需一并带走。
    # 留空则敏感项无法加密入库，会回落到 .env 明文值。生产务必设置一个足够随机的长字符串。
    secret_key: str = ""

    # 小红书 / 抖音 / B站 / 快手抓取（可选的第三方解析接口地址；cookie 改由数据库后台维护）
    xhs_parse_api: str = ""
    douyin_parse_api: str = ""
    bilibili_parse_api: str = ""
    kuaishou_parse_api: str = ""
    tiktok_parse_api: str = ""

    # 采集引擎（Playwright 浏览器抓取）
    crawler_headless: bool = True       # 服务器部署保持 True
    crawler_timeout_ms: int = 30000     # 页面导航超时
    crawler_settle_ms: int = 2500       # 页面加载后额外等待接口触发的时间
    # 抖音/快手风控高发：采集「未捕获到任何数据」时的指数退避重试次数（0=关闭）与退避基数(ms)
    crawler_retry: int = 2
    crawler_retry_backoff_ms: int = 1500
    crawler_network_log: bool = False   # True 时把采集过程的请求/响应落盘，便于排查平台接口变化
    log_dir: Path = Path("./data/logs")

    # 存储与清理
    storage_dir: Path = Path("./data/exports")      # 内部成品缓存（哈希命名，带 token 下载）
    download_dir: Path = Path("./data/downloads")   # 组织化附件目录（按 平台/作者 归档）
    #   dev 为本地目录；prod 指向 OSS 挂载点（/mnt/oss）。按环境在 .env.{env} 用 WXV_DOWNLOAD_DIR 覆盖。
    # 归档视频的公网下载基址（download_dir 内文件对外访问域名，CDN/OSS 绑定域名，可带末尾 /）。
    #   留空=不产出公网直链（仅走 app 的 /download token 下载）。此项亦入库、后台『系统设置』可改。
    download_domain: str = ""
    result_ttl_hours: int = 24

    # 挂载目录直传（统一约定）：ECS 上把一块 OSS/持久盘挂到 WXV_DIR，写进去即公网可读，
    #   公网地址 = WXV_DOMAIN + '/' + 落盘相对路径。所有「需要公开下载的附件上传」统一走这套，
    #   经 app/core/public_store.py 落盘并生成直链。详见 docs/挂载目录直传约定.md。
    #   dir：附件上传根目录（dev 本地目录；prod 为挂载点，如 /mnt/oss）。
    #   domain：公网下载域名基址（末尾带不带 / 均可，代码会规整）。
    dir: str = ""
    domain: str = ""

    # 应用分发（桌面端版本升级）：安装包上传的阿里云 OSS —— 服务端专用，密钥绝不下发客户端。
    #   以下均入库、后台『系统设置』可维护；.env 仅兜底。桶设为公共读，download_url 为公开直链。
    oss_access_key_id: str = ""
    oss_access_key_secret: str = ""
    oss_bucket: str = ""
    oss_endpoint: str = ""
    oss_prefix: str = "xiats/"                          # 安装包上传目录前缀
    oss_public_base: str = ""                           # 自定义 CDN/域名基址（留空=用 https://{bucket}.{endpoint}/）

    # 视频文案二创（video-rewrite）：素材上传目录与限制（2 核 3G 服务器，取值偏保守防 OOM/满盘）
    media_dir: Path = Path("./data/media")   # 二创素材落盘目录（内部随机命名，token 预览）
    media_ttl_hours: int = 72                # 素材保留期（小时），超期清理
    media_max_mb: int = 200                  # 单个素材大小上限（MB）
    media_max_seconds: int = 300             # 单条素材时长上限（秒），兼作 ASR 资源保护
    media_max_per_user: int = 20             # 单用户在库素材数量上限

    # 提取文本(ASR)：本地 faster-whisper（CPU, int8）。代码与平台无关，两端只差以下配置值。
    #   dev（纯源码机）可不装 faster-whisper：懒加载 + 开关，未装/未开时转写接口明确返回「未启用」，不影响启动。
    #   生产容器（Ubuntu）在 Dockerfile 装 ffmpeg 并设 HF_ENDPOINT 走国内镜像；模型缓存在挂载卷首下后复用。
    asr_enabled: bool = False
    asr_model: str = "base"                  # tiny/base/small…（2 核 3G 建议 base 或 tiny）
    asr_compute_type: str = "int8"           # CPU 量化，省内存
    asr_cpu_threads: int = 2                 # 转写线程数（贴合 2 核）
    asr_language: str = ""                   # 指定语种（如 zh）可提速；留空自动检测
    asr_beam_size: int = 1                   # 1=贪心最快最省内存；>1 更准更慢
    asr_model_dir: Path = Path("./data/models")  # 模型缓存目录（挂载持久卷，首次下载后复用）
    # 模型下载源：HF 新版 Xet 存储后端偶发 401（cas-server.xethub.hf.co），故默认关闭 Xet 走经典下载；
    #   并默认走国内镜像 hf-mirror.com（可用 WXV_ASR_HF_ENDPOINT 覆盖；已直连 HF 者置空即可）。
    asr_disable_xet: bool = True
    asr_hf_endpoint: str = "https://hf-mirror.com"

    # 百炼视频理解（RunVideoAnalysis，平台提供）：服务器持「平台」阿里云 AK/SK 签名调用，费用由平台账户承担。
    #   与桌面端 BYOK（方舟 / Cowsultants 直连）不同——百炼是 POP（AK/SK 签名）接口，桌面端无法安全签名，故走后端代理。

    #   workspace_id 为百炼「业务空间 ID」（形如 llm-xxxx），RunVideoAnalysis 必填；region 为轻应用所在区域。
    #   依赖官方 SDK alibabacloud_quanmiaolightapp20240801（懒加载：未装/未配时接口明确返回「未启用」，不影响启动）。
    bailian_video_enabled: bool = False
    bailian_access_key_id: str = ""
    bailian_access_key_secret: str = ""
    bailian_workspace_id: str = ""
    bailian_region: str = "cn-hangzhou"
    bailian_video_model: str = ""              # 默认 videoModelId（留空=用百炼侧默认）；前端可传档位/自定义覆盖
    bailian_video_poll_timeout: int = 600      # 异步任务整体轮询超时（秒）
    bailian_video_poll_interval: float = 3.0   # 轮询间隔（秒）

    # 视频超清（video-upscale）：阿里云 SuperResolveVideo 2 倍超分（720P→1440P），BYOK——超分调用用
    #   「用户自己的」阿里云 AK/SK（算力费走用户账户，AK/SK 随请求临时使用、绝不入库）；素材/成片经平台

    #   同一主账号），不下发客户端。计费：每人免费 free_quota 次，超出按 price 元/次从平台余额扣。
    #   依赖官方 SDK alibabacloud_videoenhan20200320（懒加载：未装/未配时接口明确返回「未启用」，不影响启动）。
    video_upscale_enabled: bool = False
    resolution_oss_bucket: str = ""
    resolution_oss_endpoint: str = ""
    resolution_oss_public_base: str = ""                           # 自定义 CDN 基址（留空=用 https://{bucket}.{endpoint}/）
    video_upscale_region: str = "cn-shanghai"                      # SuperResolveVideo 固定上海
    video_upscale_bitrate: int = 10                                # 输出码率 1-20Mbps，高清场景固定 10
    video_upscale_poll_timeout: int = 900                          # 异步超分任务整体轮询超时（秒）
    video_upscale_poll_interval: float = 3.0                       # 轮询间隔（秒）
    video_upscale_max_mb: int = 1024                               # 单视频大小上限（MB），接口限 ≤1GB
    video_upscale_max_seconds: int = 300                           # 单视频时长上限（秒），防超长任务
    video_upscale_free_quota: int = 10                             # 每人免费次数（终身累计）
    video_upscale_price: float = 1.0                               # 超出免费后按次单价（元/次，从平台余额扣）

    # 平台百炼(DashScope)官方调用共用 Key：AI代理、视频理解、语音及数字人百炼能力。
    # 各工具只配置模型/预算/开关，不再配置独立 Key；后台数据库优先，环境变量兜底。
    # Server-only provider credentials.
    # 敏感：只进 .env / 后台加密入库，模型授权范围需覆盖所有已启用的百炼功能。
    builtin_dashscope_key: str = ""
    builtin_deepseek_key: str = ""  # 仅服务端 LLM 网关使用；客户端不得接收
    wan3_workspace_id: str = ""  # Wan3 北京业务空间；与内置百炼 Key 同地域
    wan3_api_host: str = ""  # 可选北京业务空间 Host；DB 优先，运行时须与 workspace_id 完全匹配
    # 平台 SK 风控：每用户每日 SK 类调用次数上限（0=不限）。超限当天拒绝，后台『系统设置』可调。
    sk_daily_limit: int = 0

    # 代理模式（官方 Key 代理调用 + 实时扣费，见 app/tools/ai_proxy/）：
    #   proxy_enabled 总开关；proxy_price_json 为 JSON 价目覆盖（{"model_id": 单价}，

    proxy_enabled: bool = False
    proxy_price_json: str = ""

    # 内容工作台（/api/wb/*）：URL 导入限频与文案模型。
    wb_import_daily_limit: int = 50     # 每用户每日 URL 导入解析上限（0=不限）；后台在「采集」组
    wb_default_chat_model: str = "qwen-plus"   # 风格库蒸馏 + 桌面端工作台的 chat 模型（须在代理价目表内）

    # OSS 附件存储计费（统一，不分 CYOK / 代理，见 app/core/oss_billing.py）：
    #   每人每天前 oss_free_daily 次免费，超出后每次 oss_price_per_use 元从钱包扣、UTC 零点重置。
    oss_free_daily: int = 50
    oss_price_per_use: float = 0.1

    # 下载额度矩阵：3 个等级 × 5 个端，每日上限（见 app/core/free_download.py）。
    #   取值：-1 不限次数 / 0 该等级在该端不能下载 / N 每天 N 次，UTC 零点重置。
    #   日常运维在后台『系统设置 → 下载额度』里改，这里只是代码兜底默认值。
    #   覆盖顺序：后台设置 > WXV_DOWNLOAD_DAILY_<等级>_<端> 环境变量 > 这里。
    #
    #   guest（免费用户，含会员过期）：小程序端默认 50，其余端默认 0。
    #     给默认值而不是一律 0 等人去后台点，是因为忘了点的表现是「入口整个不显示」，
    #     排查时会以为前端坏了（和下面 is_prod 漏掉 futurexy 是同一类坑）。
    #   vip / svip：默认 -1 不限，维持「开通后不限次数」的既有承诺；要限流去后台改。
    # anon = 未登录游客：只有小程序放开（每天 10 次），其余端不开放免登录下载。
    download_daily_anon_miniapp: int = 10
    download_daily_anon_web: int = 0
    download_daily_anon_desktop: int = 0
    download_daily_anon_mobile: int = 0
    download_daily_anon_openapi: int = 0
    # 小程序「登录即不限次」（2026-09 免费开放）；其余端下载仍是会员功能。
    download_daily_guest_miniapp: int = -1
    download_daily_guest_web: int = 0
    download_daily_guest_desktop: int = 0
    download_daily_guest_mobile: int = 0
    download_daily_guest_openapi: int = 0
    download_daily_vip_miniapp: int = -1
    download_daily_vip_web: int = -1
    download_daily_vip_desktop: int = -1
    download_daily_vip_mobile: int = -1
    download_daily_vip_openapi: int = -1
    download_daily_svip_miniapp: int = -1
    download_daily_svip_web: int = -1
    download_daily_svip_desktop: int = -1
    download_daily_svip_mobile: int = -1
    download_daily_svip_openapi: int = -1

    # 数字人合成（video-rewrite 的合成步骤）：BYOK 第三方云（火山方舟等），费用由用户自己的 Key 承担。
    #   合成走"提交任务→轮询"：素材视频需第三方云可公网拉取，故用 site_domain 拼预览直链——
    #   dev(localhost) 云端拉不到，合成须在 prod(公网 site_domain) 才能跑通。
    synth_enabled: bool = False
    synth_default_provider: str = "volc_ark"   # 默认合成服务商（volc_ark=火山方舟）
    synth_poll_timeout: int = 600              # 单个合成任务整体轮询超时（秒），超时判失败
    synth_poll_interval: float = 3.0           # 轮询第三方任务状态的间隔（秒）

    # 下载
    download_timeout: int = 120
    download_retries: int = 3

    # 限流（每分钟每来源请求数）
    rate_limit_per_min: int = 20

    # 数据库：仅支持 MySQL（dev / prod / futurexy 各连自己的阿里云 RDS 实例）。必须在 .env.{env} 配置
    # Supply a MySQL URL only through private configuration.
    # 应用启动会幂等建表（CREATE TABLE IF NOT EXISTS，非破坏、只补建缺失表），无需先手动跑 SQL；
    # docs/scripts/01-mysql.sql 仅作参考/手动初始化备选。**不支持 SQLite**：未配或非 mysql 直接报错。
    database_url: str = ""

    # Redis：登录态（会话 token → user_id，带 TTL）存这里。dev / prod 各连自己的实例，在

    # 留空则回落到 MySQL 的 UserSession 表（无 TTL、无滑动续期），同样按端管理会话。
    redis_url: str = ""
    # 登录态有效期（天）；活跃访问自动滑动续期，仅在 Redis 模式生效。
    session_ttl_days: int = 30

    # 平台品牌
    brand: str = "Toolkit"

    # 计费：视频号导出单价（元）
    export_cost: float = 0.5

    # 前后端分离开发期允许的 CORS 来源（逗号分隔）；生产同源可留空
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 管理员引导账号（首次启动自动创建；请在生产改掉）
    admin_username: str = "admin"
    admin_password: str = ""

    # 是否允许用户自助注册
    allow_register: bool = False

    # 按端顶号：开=四类端可同时在线，同端新登录挤掉旧会话；关=同端也可多处在线。
    # 后台『系统设置』可调，Redis 与 DB 模式均生效。
    single_session: bool = True

    # Extra entitlements must be separately configured.
    reg_default_svip: bool = False
    paid_auto_svip: bool = False

    # 充值测试模式：True 时自助充值立即到账（仅测试用，不走支付）。
    # 默认 False（生产安全）：走虎皮椒真实支付；本地开发可用 .env.dev 的 WXV_RECHARGE_TEST_MODE=true 打开。
    recharge_test_mode: bool = False

    # 虎皮椒（xunhupay V3）支付
    hupijiao_appid: str = ""
    hupijiao_secret: str = ""

    # 微信小程序虚拟支付（XPay）：env=1 使用沙箱 AppKey；env=0 使用现网 AppKey。
    # 两把 AppKey 仅在服务端参与 HMAC 签名，绝不返回客户端或写日志。
    wx_xpay_enabled: bool = False
    wx_xpay_offer_id: str = ""
    wx_xpay_sandbox_app_key: str = ""
    wx_xpay_prod_app_key: str = ""
    wx_xpay_env: int = 1
    # 微信小程序「消息推送」明文模式 Token，只用于入站 SHA-1 验签。
    # 它与出站 XPay AppKey 是两套独立凭证，均不得返回客户端或写日志。
    wx_xpay_callback_token: str = ""
    # 站点公网域名（回调/跳转用），如 https://yourdomain.com（末尾不加 /）
    site_domain: str = "http://127.0.0.1:8000"

    # 多套部署共用一个数据库时，把「每套各不相同」的配置 key 列在这里（逗号分隔），
    # 这些 key 改为 .env 优先、不受 DB 值影响。典型场景：两套实例连同一个库，
    # 各自的 site_domain 必须不同，否则支付回调会打到对方域名上。
    # 例：WXV_ENV_PINNED_KEYS=site_domain
    # 留空 = 保持原行为（DB 优先）。当前是单实例双域名部署，用不到这个。
    env_pinned_keys: str = ""

    # Only the explicitly selected primary runs scheduled jobs.
    primary_instance: bool = False

    # ---- 微信小程序（toolkit-miniapp）----
    # 小程序内不能跳虎皮椒的 H5 收银台，也没有扫码，所以支付必须走自有商户的
    # 微信支付 JSAPI；登录也走 code2session 而非账号密码。两套配置互不影响：
    # 不填这些，小程序端的微信登录/支付会明确报「未配置」，网页与桌面端照常工作。
    wxmp_appid: str = ""            # 小程序 AppID
    wxmp_secret: str = ""           # 小程序 AppSecret
    wxpay_mchid: str = ""           # 微信支付商户号
    wxpay_serial_no: str = ""       # 商户 API 证书序列号
    wxpay_private_key: str = ""     # 商户 API 私钥：PEM 全文，或 apiclient_key.pem 的路径
    wxpay_apiv3_key: str = ""       # APIv3 密钥（32 位），回调解密用
    # 扫码登录：生成小程序码时用哪个版本的小程序（release 正式版 / trial 体验版 / develop 开发版）。
    # 小程序还没提审通过时填 trial，否则扫出来的码打不开。
    wxmp_env_version: str = "release"
    # 扫码登录确认页在小程序里的路径。改了小程序目录结构才需要动它。
    wxmp_scan_login_page: str = "pages/scan-login/scan-login"

    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        # 「生产语义」而非「叫 prod」：futurexy 同样跑在公网服务器上，也挂了 OSS
        # （WXV_DIR=/mnt/oss），必须和 prod 一样走挂载目录直传、并允许云端拉取预览直链。
        # 漏掉它会让 futurexy 静默退化成 dev 行为：附件不落 OSS、拿不到公网直链，
        # 视频合成/二创这类依赖公网可拉取素材的链路会直接不可用。
        return self.env in ("prod", "futurexy")


try:
    settings = Settings(env=_APP_ENV)
except Exception:
    raise RuntimeError("Invalid server configuration") from None
secret_guard.initialize(settings)
# 本地必需目录：建不出来就该尽早失败（磁盘/权限问题）
settings.storage_dir.mkdir(parents=True, exist_ok=True)
settings.log_dir.mkdir(parents=True, exist_ok=True)
settings.media_dir.mkdir(parents=True, exist_ok=True)
settings.asr_model_dir.mkdir(parents=True, exist_ok=True)
# 归档目录：prod 为 OSS 挂载点（ossfs），可能启动早于挂载就绪或临时不可写。
# 归档本身是非致命步骤（见 api.main._do_export 的 try/except），故这里建目录失败仅告警，
# 不阻断应用启动与视频导出（导出只依赖上面的 storage_dir）。
try:
    settings.download_dir.mkdir(parents=True, exist_ok=True)
except OSError as e:
    import logging
    logging.getLogger("config").warning(
        "download_dir 创建失败（OSS 挂载未就绪或不可写？）：%s — 归档将降级，不影响导出", e)
