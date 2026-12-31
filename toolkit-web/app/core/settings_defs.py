"""系统设置（setting 表）的元数据：单一数据源。

同时驱动三处，避免各处硬编码字段：
  - db.seed_settings：首启把 .env 现值播种进库（is_secret 项加密）
  - settings_store：类型转换、.env 兜底、敏感项解解密
  - /api/admin/settings + 前端『系统设置』：分组、标签、控件类型、脱敏

约定：key 与 app/core/config.py 的字段名一致，这样 .env 兜底就是 getattr(settings, key)。
type ∈ {str, bool, float, int}；is_secret=True 的项入库加密、后台只写不回显。
advanced=True 的项在后台默认折叠（算法调参，运营日常不需要动）。

group 即后台『系统设置』的二级 Tab，一组一个 Tab；组的排序见 GROUP_ORDER，
组的说明文案见 GROUP_META。新增配置项时挑一个已有 group，不要随手开新组。
"""
from __future__ import annotations

_DOWNLOAD_CLIENT_LABELS = {
    "web": "网页端", "desktop": "桌面端", "miniapp": "小程序",
    "mobile": "App", "openapi": "OpenAPI",
}
_DOWNLOAD_LEVEL_LABELS = {"anon": "未登录游客", "guest": "已登录普通用户",
                          "vip": "VIP", "svip": "SVIP"}
_DOWNLOAD_LIMIT_DEFS = [
    {
        "key": f"download_daily_{level}_{client}",
        "group": "基础",
        "type": "int",
        "is_secret": False,
        "label": f"下载额度·{_DOWNLOAD_LEVEL_LABELS[level]}·{label}(次/天)",
        "note": "-1=不限次数；0=该等级在该端不能下载；正数=每天成功下载上限。"
                "各端独立计数，UTC 零点重置。",
    }
    for level in ("anon", "guest", "vip", "svip")
    for client, label in _DOWNLOAD_CLIENT_LABELS.items()
]

SETTING_DEFS = [
    # 基础
    {"key": "brand",              "group": "基础", "type": "str",   "is_secret": False,
     "label": "平台品牌名",        "note": "显示在标题/页头"},
    {"key": "export_cost",        "group": "基础", "type": "float", "is_secret": False,
     "label": "导出单价(元)",      "note": "按次计费单价 / 前台展示价"},
    {"key": "allow_register",     "group": "基础", "type": "bool",  "is_secret": False,
     "label": "允许自助注册",      "note": "还需启动配置允许。关闭后网页和小程序均拒绝新注册"},
    {"key": "single_session",     "group": "基础", "type": "bool",  "is_secret": False,
     "label": "单点登录(按端顶号)", "note": "开=同一账号在手机端/Web端/Desktop端/小程序端可同时在线，每类端只保留一个会话，同端再次登录挤掉旧会话；"
                                        "关=同端也可多处同时在线。Redis 和数据库登录态模式均生效"},
    {"key": "reg_default_svip", "group": "基础", "type": "bool",  "is_secret": False,
     "label": "注册时授予SVIP", "note": "开=新用户注册即为 SVIP（会员有效时可下载+用开放平台）；关=默认非 SVIP，仍需管理员逐个开通。默认关"},
    # 下载额度矩阵：4 个等级 × 5 个端，后台改完即时生效。
    # anon = 未登录游客（小程序免登录下载，见 app/core/guest.py），其余三档按登录身份。
    *_DOWNLOAD_LIMIT_DEFS,

    {"key": "paid_auto_svip", "group": "基础", "type": "bool",  "is_secret": False,
     "label": "缴费后自动开启SVIP", "note": "开=用户缴费开通/续费会员后自动置为 SVIP；关=缴费只给 VIP，SVIP 仍需管理员逐个开通。默认关（即不开启「充值开启 SVIP」）"},

    # 支付
    {"key": "recharge_test_mode", "group": "支付", "type": "bool",  "is_secret": False,
     "label": "充值测试模式",      "note": "开=测试即时到账（不走支付）；关=走虎皮椒真实支付"},
    {"key": "site_domain",        "group": "支付", "type": "str",   "is_secret": False,
     "label": "站点公网域名",      "note": "支付回调/跳转基址，末尾不加 /，必须公网可达"},
    {"key": "hupijiao_appid",     "group": "支付", "type": "str",   "is_secret": False,
     "label": "虎皮椒 AppID",      "note": ""},
    {"key": "hupijiao_secret",    "group": "支付", "type": "str",   "is_secret": True,
     "label": "虎皮椒 Secret",     "note": "敏感：加密存储、后台只写不回显"},
    {"key": "wx_xpay_enabled",    "group": "支付", "type": "bool",  "is_secret": False,
     "label": "启用小程序虚拟支付", "note": "开启后小程序可请求微信虚拟支付；首期请先用沙箱验收"},
    {"key": "wx_xpay_offer_id",   "group": "支付", "type": "str",   "is_secret": False,
     "label": "虚拟支付 OfferID",  "note": "微信虚拟支付后台配置的 OfferID"},
    {"key": "wx_xpay_sandbox_app_key", "group": "支付", "type": "str", "is_secret": True,
     "label": "虚拟支付沙箱 AppKey", "note": "敏感：仅 env=1 沙箱签名使用，加密存储、后台只写不回显"},
    {"key": "wx_xpay_prod_app_key", "group": "支付", "type": "str", "is_secret": True,
     "label": "虚拟支付现网 AppKey", "note": "敏感：仅 env=0 现网签名使用，加密存储、后台只写不回显"},
    {"key": "wx_xpay_env",        "group": "支付", "type": "int",   "is_secret": False,
     "label": "虚拟支付环境",       "note": "1=沙箱（默认）；0=现网。切换前须完成真机验收"},
    {"key": "wx_xpay_callback_token", "group": "支付", "type": "str", "is_secret": True,
     "label": "虚拟支付回调 Token", "note": "敏感：微信后台消息推送明文模式 Token，仅用于入站 SHA-1 验签"},
    # 微信小程序：登录走 code2session、支付走微信支付 JSAPI（小程序内不能跳 H5 收银台）。
    # 这几项留空时，小程序端的微信登录/支付会明确提示「未配置」，网页与桌面端不受影响。
    {"key": "wxmp_appid",         "group": "支付", "type": "str",   "is_secret": False,
     "label": "小程序 AppID",      "note": "微信公众平台 → 开发管理 → 开发设置"},
    {"key": "wxmp_secret",        "group": "支付", "type": "str",   "is_secret": True,
     "label": "小程序 AppSecret",  "note": "敏感：加密存储、后台只写不回显"},
    {"key": "wxpay_mchid",        "group": "支付", "type": "str",   "is_secret": False,
     "label": "微信支付商户号",     "note": "小程序支付用；需与小程序 AppID 完成绑定"},
    {"key": "wxpay_serial_no",    "group": "支付", "type": "str",   "is_secret": False,
     "label": "商户证书序列号",     "note": "商户平台 → API 安全 → API 证书"},
    {"key": "wxpay_private_key",  "group": "支付", "type": "str",   "is_secret": True,
     "label": "商户 API 私钥",      "note": "敏感：apiclient_key.pem 全文（或服务器上的文件路径）"},
    {"key": "wxpay_apiv3_key",    "group": "支付", "type": "str",   "is_secret": True,
     "label": "APIv3 密钥",        "note": "敏感：32 位，支付回调解密用"},
    {"key": "wxmp_env_version",   "group": "支付", "type": "str",   "is_secret": False,
     "label": "扫码登录·小程序版本", "note": "生成小程序码时用哪个版本：release 正式版 / trial 体验版 / "
                                        "develop 开发版。小程序未提审通过时填 trial，否则扫出来打不开"},

    # 运维
    {"key": "yuanbao_probe_url",  "group": "运维", "type": "str",   "is_secret": False,
     "label": "元宝探针链接",      "note": "一条真实视频号分享链接，用于每日 cookie 探活"},
    {"key": "serverchan_key",     "group": "运维", "type": "str",   "is_secret": True,
     "label": "Server酱 SendKey",  "note": "cookie 失效告警推微信；敏感：加密存储、后台只写不回显"},

    # 采集
    {"key": "xhs_parse_api",      "group": "采集", "type": "str",   "is_secret": True,
     "label": "小红书第三方解析接口", "note": "留空=走自建 Playwright 采集；填了则优先走第三方"},
    {"key": "douyin_parse_api",   "group": "采集", "type": "str",   "is_secret": True,
     "label": "抖音第三方解析接口",   "note": "留空=走自建 Playwright 采集；填了则优先走第三方"},
    {"key": "bilibili_parse_api", "group": "采集", "type": "str",   "is_secret": True,
     "label": "B站第三方解析接口",   "note": "留空=走自建采集(标清≤720P 单文件)；填了则优先第三方(可高清)"},
    {"key": "kuaishou_parse_api", "group": "采集", "type": "str",   "is_secret": True,
     "label": "快手第三方解析接口",   "note": "留空=走自建 Playwright 采集；填了则优先走第三方"},
    {"key": "tiktok_parse_api",   "group": "采集", "type": "str",   "is_secret": True,
     "label": "TikTok 第三方解析接口", "note": "留空=走自建 Playwright 采集；填了则优先走第三方"},
    {"key": "wb_import_daily_limit", "group": "采集", "type": "int", "is_secret": False,
     "label": "链接导入日限/人", "note": "工作台 /api/wb/import/url 的防滥用闸门（网页端菜单已下线，"
                                       "桌面端「爆款工作台」仍在用）。每用户每日 URL 导入解析次数上限，"
                                       "超限 429；0=不限。默认 50"},

    # 存储
    {"key": "download_domain",    "group": "存储", "type": "str",   "is_secret": False,
     "label": "下载公网域名",      "note": "归档视频对外访问基址（CDN/OSS 绑定域名），如 https://site.example.invalid；留空=仅走 app token 下载"},
    {"key": "oss_free_daily",     "group": "存储", "type": "int",   "is_secret": False,
     "label": "附件每日免费次数/人", "note": "所有附件统一存平台 OSS：每人每天前 N 次上传/下载/中转免费，UTC 零点重置。0=一律收费"},
    {"key": "oss_price_per_use",  "group": "存储", "type": "float", "is_secret": False,
     "label": "附件超额单价(元/次)", "note": "超过每日免费次数后，每次附件操作从余额扣的存储费。CYOK/代理模式统一适用"},

    # 应用分发（桌面端版本升级安装包上传的 OSS，服务端专用）
    {"key": "oss_access_key_id",     "group": "应用分发", "type": "str",  "is_secret": False,
     "label": "OSS AccessKeyId",    "note": "阿里云 OSS 访问密钥 ID（服务端用于上传安装包，不下发客户端）"},
    {"key": "oss_access_key_secret", "group": "应用分发", "type": "str",  "is_secret": True,
     "label": "OSS AccessKeySecret","note": "敏感：加密存储、后台只写不回显"},
    {"key": "oss_bucket",            "group": "应用分发", "type": "str",  "is_secret": False,
     "label": "OSS Bucket",         "note": "存储桶名，如 configured storage"},
    {"key": "oss_endpoint",          "group": "应用分发", "type": "str",  "is_secret": False,
     "label": "OSS Endpoint",       "note": "地域节点，如 oss-region.example.invalid（华北2·北京）"},
    {"key": "oss_prefix",            "group": "应用分发", "type": "str",  "is_secret": False,
     "label": "上传目录前缀",        "note": "安装包上传到的目录，如 xiats/"},
    {"key": "oss_public_base",       "group": "应用分发", "type": "str",  "is_secret": False,
     "label": "公网下载基址(可选)",  "note": "留空=用 https://{bucket}.{endpoint}/；填了则用你的 CDN 域名作为 download_url 基址"},

    # 视频超清（720P→1440P 超分中转 OSS + 计费参数；AK/SK 复用「应用分发」的 oss_access_key_*）
    {"key": "video_upscale_enabled",     "group": "视频超清", "type": "bool", "is_secret": False,
     "label": "启用视频超清",       "note": "还需启动配置允许。关闭后 /api/video-upscale/* 明确返回「未启用」"},
    {"key": "resolution_oss_bucket",     "group": "视频超清", "type": "str",  "is_secret": False,
     "label": "超分中转 Bucket",    "note": "上海地域桶（建议设 24h 生命周期自动过期），如 configured storage"},
    {"key": "resolution_oss_endpoint",   "group": "视频超清", "type": "str",  "is_secret": False,
     "label": "超分中转 Endpoint",  "note": "地域节点，如 oss-region.example.invalid（华东2·上海，接口最优适配）"},
    {"key": "resolution_oss_public_base","group": "视频超清", "type": "str",  "is_secret": False,
     "label": "成片公网基址(可选)",  "note": "留空=用 https://{bucket}.{endpoint}/；填了则用你的 CDN 域名"},
    {"key": "video_upscale_free_quota",  "group": "视频超清", "type": "int",  "is_secret": False,
     "label": "每人免费次数",       "note": "终身累计免费超分次数，超出按单价扣费"},
    {"key": "video_upscale_price",       "group": "视频超清", "type": "float","is_secret": False,
     "label": "超出后单价(元/次)",  "note": "免费次数用完后每次超分从平台余额扣费金额"},

    # 所有百炼官方调用共用此配置，不按工具新增独立 Key。
    {"key": "builtin_dashscope_key", "group": "AI 能力", "type": "str", "is_secret": True,
     "label": "内置百炼 Key",  "note": "全平台百炼官方调用统一配置：AI 代理、视频理解（视觉/对白/OCR/融合）、语音转写及数字人百炼能力共用，无需在各工具重复填写。"
                                      "数据库配置优先，环境变量兜底；敏感：加密存储、只写不回显。现有数字人客户端链路仅对有权限会员下发；模型权限及额度需覆盖已启用功能。"},
    {"key": "builtin_deepseek_key", "group": "AI 能力", "type": "str", "is_secret": True,
     "label": "内置 DeepSeek Key", "note": "数字人提示词解析及互动评论的平台模式共用；仅服务端使用，数据库加密存储、只写不回显。有效 VIP/SVIP 免费调用。"},
    {"key": "sk_daily_limit", "group": "AI 能力", "type": "int", "is_secret": False,
     "label": "SK 每日次数上限/人", "note": "每用户每天可动用平台内置 Key 的次数上限（语音识别/配音/复刻/对口型/视频转文本合计）；"
                                        "0=不限。超限当日拒绝；单个用户限制/解除见 后台『SK 消耗』页"},
    {"key": "proxy_enabled", "group": "AI 能力", "type": "bool", "is_secret": False,
     "label": "启用代理模式", "note": "还需启动配置允许。开=用户可选「官方Key（代理模式）」，AI 生成走服务端官方 Key 转发并按价目实时扣余额；"
                                   "关=/api/proxy/* 明确拒绝，用户只能 CYOK 自带 Key"},
    {"key": "dh_upload_per_minute", "group": "AI 能力", "type": "int", "is_secret": False,
     "label": "数字人素材上传频率/人/分钟",
     "note": "图片附件不限张数，这里只防脚本连发：单用户每分钟最多上传次数，超出返回 429；0=不限。默认 30"},
    {"key": "dh_insert_compose_enabled", "group": "AI 能力", "type": "bool", "is_secret": False,
     "label": "数字人画面插入（插图合成）",
     "note": "开=数字人附件可选「画面插入」，成片后把截图等原样合成进画面；"
             "关=附件只能当参考图。**插图合成（add-dh-insert-compose）验收前保持关闭**，"
             "否则用户选了插入、成片里却没有"},
    {"key": "dh_compose_source_hosts", "group": "AI 能力", "type": "str", "is_secret": False,
     "label": "CYOK 插图合成成片域名白名单",
     "note": "CYOK（用户自带百炼 Key）生成的数字人成片在用户自己的账户里，服务端只能按这里列出的主机去取，"
             "逗号分隔，按主机后缀匹配（如 aliyuncs.com）。留空 = CYOK 不提供插图合成。"
             "平台代扣模式不受影响（按生成任务号在服务端定位成片）"},
    {"key": "dh_preset_voices", "group": "AI 能力", "type": "str", "is_secret": False,
     "label": "数字人系统音色(JSON)",
     "note": '**一般不用填。留空 = 用代码内置的 7 个 Qwen-TTS 预置发音人**'
             '（Cherry/Serena/Chelsie/Ethan/Dylan/Jada/Sunny，见 digital_human/api.py '
             'BUILTIN_VOICES），开箱即用、带试听样本。'
             '填了则**整体替换**内置清单，用于临时下线某个音色或换成平台自己复刻的音色。'
             '格式 [{"id":"音色id","name":"展示名","tone":"调性","dialect":"方言",'
             '"model":"TTS模型","sample_url":"试听直链"}]，model 留空按 CosyVoice 处理。'
             '⚠ 填错 id 的后果是用户点合成必失败：CosyVoice 的预置发音人在本账号下一律 418'
             '（2026-08-03 实测 18 个 × 3 个模型版本），只有复刻出来的 voice_id 或'
             ' Qwen-TTS 那 7 个预置名可用'},
    {"key": "proxy_price_json", "group": "AI 能力", "type": "str", "is_secret": False,
     "label": "代理售价覆盖(JSON)", "note": '逐模型覆盖代理模式售价，如 {"wanx2.1-t2v-turbo": 0.5, "qwen-plus": 0.02}；'
                                        "只覆盖价目表已有模型（视频=元/秒、图=元/张、chat=元/千tokens），留空用代码兜底价"},
    # 原「爆款工作台（旧）」分组已取消：那两项并不专属旧工作台，挂在「旧」组下容易被当成死配置误删。
    #   wb_default_chat_model → 本组（风格库蒸馏 + 桌面端工作台都在用）
    #   wb_import_daily_limit → 「采集」组（本质是 URL 解析限频）
    {"key": "wb_default_chat_model", "group": "AI 能力", "type": "str", "is_secret": False,
     "label": "文案改写模型（风格库/工作台）",
     "note": "用于后台『风格库』风格卡蒸馏（/admin/wb-styles）、桌面端「爆款工作台」AI 改写。"
             "广告风格解析、脚本与分镜同样使用此模型。须在代理价目表内，默认 qwen-plus。"},
]

DEF_BY_KEY = {d["key"]: d for d in SETTING_DEFS}
GROUP_ORDER = ["基础", "支付", "运维", "采集", "存储", "应用分发", "视频超清", "AI 能力"]

# 每个分组在后台二级 Tab 上的一句话说明（图标在前端按组名映射，见 web/src/views/Admin.vue）
GROUP_META = {
    "基础":           "平台品牌、注册与登录策略",
    "支付":           "充值通道、回调域名与支付凭证",
    "运维":           "Cookie 探活与失效告警",
    "采集":           "各平台解析通道与导入限频",
    "存储":           "附件 OSS 计费与下载域名",
    "应用分发":       "桌面端安装包上传所用的 OSS",
    "视频超清":       "超分中转桶与超分计费",
    "AI 能力":        "内置 Key、代理模式与文案模型",
}
