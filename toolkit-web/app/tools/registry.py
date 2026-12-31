"""工具注册表：平台工具的统一登记，便于扩展多工具。

新增工具只需在 TOOLS 里加一项，并在 RESOLVERS 里登记其解析函数。
账户/扣费/使用记录等通用流程无需改动。

字段说明：
  billing_mode: "subscription"（按开通等级计费）或 "per_use"（按次扣余额）。
  price: 仅 per_use 有意义（元/次）。
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from app.core.config import settings

TOOLS = [
    {
        "id": "video-download",
        "name": "视频号下载",
        "icon": "VideoCamera",
        "desc": "粘贴微信视频号分享链接，导出可播放视频",
        "billing_mode": "subscription",
        "price": settings.export_cost,
        "path": "/tool/video-download",
        "enabled": False,   # 保持对外下线：游客/VIP 的 /api/tools 里没有它，官网、登录页、
                            # 帮助中心、开放平台工具列表也一概不出现——规避视频号(微信)版权/法务风险。
        "svip_only": True,  # 元数据供有效 SVIP 的个人中心专用页使用；普通入口仍须过滤。
                            # 聚合下载不分发此工具，公开物料与通用历史不得展示。
        "free_quota": 0,    # 视频号采集：不提供免费试用（愿者上钩，仅付费用户），恒为 0
    },
    {
        "id": "xhs",
        "name": "小红书下载",
        "icon": "Picture",
        "desc": "粘贴小红书笔记分享链接，导出无水印视频",
        "billing_mode": "subscription",
        "price": settings.export_cost,
        "path": "/tool/xhs",
        "enabled": True,
    },
    {
        "id": "douyin",
        "name": "抖音下载",
        "icon": "VideoPlay",
        "desc": "粘贴抖音分享链接，导出无水印视频",
        "billing_mode": "subscription",
        "price": settings.export_cost,
        "path": "/tool/douyin",
        "enabled": True,
    },
    {
        "id": "bilibili",
        "name": "B站下载",
        "icon": "VideoCamera",
        "desc": "粘贴哔哩哔哩视频链接，导出可播放视频（标清）",
        "billing_mode": "subscription",
        "price": settings.export_cost,
        "path": "/tool/bilibili",
        "enabled": True,
    },
    {
        "id": "kuaishou",
        "name": "快手下载",
        "icon": "VideoPlay",
        "desc": "粘贴快手分享链接，导出无水印视频",
        "billing_mode": "subscription",
        "price": settings.export_cost,
        "path": "/tool/kuaishou",
        "enabled": True,
    },
    {
        "id": "tiktok",
        "name": "TikTok 下载",
        "icon": "VideoPlay",
        "desc": "粘贴 TikTok 分享链接，导出无水印视频",
        "billing_mode": "subscription",
        "price": settings.export_cost,
        "path": "/tool/tiktok",
        "enabled": False,   # 已下线：不在 /api/tools 展示（解析代码保留，便于日后恢复）
    },
    {
        "id": "video-rewrite",
        "name": "视频文案二创",
        "icon": "MagicStick",
        "desc": "上传视频→提取文本→一键改写文案（自带模型Key）→导出；数字人合成即将上线",
        "billing_mode": "per_use",
        "price": settings.export_cost,
        "price_label": "免费试用",   # 首页卡片展示用：本工具暂免费（提取文本 ASR 计费为后续阶段）
        "path": "/tool/video-rewrite",
        "enabled": False,   # 网页端二创已下线：二创全部迁到桌面端（自带 Key、桌面直连云）。
                            # 后端仅保留 /api/video-rewrite/* 的素材/文件接口供桌面端使用，不在 /api/tools 展示。
    },
    # 未来新增工具在此登记 ↓（按次计费示例：billing_mode="per_use", price=1.0）
]

_BY_ID = {t["id"]: t for t in TOOLS}


# =============================================================================
#  AI 代理类工具（web 端「AI 创作」分区）
#  —— 区别于上方下载类订阅工具：这些走代理模式（/api/proxy/*）钱包实时扣费，
#     无 CYOK/自带 Key。每个功能页由对应 OpenSpec change 落地时把 enabled 置 True。
#  字段：id/name/icon(Lucide)/desc/path/enabled/color(六色轮换)/gate(member 需会员/any 登录即可)。
# =============================================================================
AI_TOOLS = [
    {"id": "video-insights", "name": "视频对白提取", "icon": "FileSearch",
     "desc": "提取视频对白并生成带时间轴的文本", "path": "/console/ai/video-insights",
     "enabled": True, "color": "indigo", "gate": "member", "group": "video"},

    {"id": "text-to-video", "name": "文生视频", "icon": "Clapperboard",
     "desc": "输入画面提示词，生成短视频", "path": "/console/ai/text-to-video",
     "enabled": True, "color": "blue", "gate": "member", "group": "text"},
    {"id": "image-to-video", "name": "图生视频", "icon": "Film",
     "desc": "上传首帧图，生成动态视频", "path": "/console/ai/image-to-video",
     "enabled": True, "color": "green", "gate": "member", "group": "image"},
    {"id": "text-to-image", "name": "文生图", "icon": "Image",
     "desc": "输入提示词，生成图片（可批量）", "path": "/console/ai/text-to-image",
     "enabled": True, "color": "purple", "gate": "member", "group": "text"},
    {"id": "image-edit", "name": "图像编辑", "icon": "Wand2",
     "desc": "指令改图 / 去水印 / 扩图 / 高清放大", "path": "/console/ai/image-edit",
     "enabled": True, "color": "amber", "gate": "member", "group": "image"},
    {"id": "image-process", "name": "产品图处理", "icon": "ImagePlus",
     "desc": "产品图优化：换背景/去水印/扩图/超分等 10 种处理，另可 AI 看图写产品文案",
     "path": "/console/ai/image-process",
     "enabled": True, "color": "green", "gate": "member", "group": "image"},
    {"id": "video-extend", "name": "视频延长", "icon": "GalleryHorizontalEnd",
     "desc": "上传视频，AI 续写延长", "path": "/console/ai/video-extend",
     "enabled": True, "color": "rose", "gate": "member", "group": "video"},
    {"id": "video-to-prompt", "name": "视频转提示词", "icon": "FileSearch",
     "desc": "上传视频，反推可复用的生成提示词", "path": "/console/ai/video-to-prompt",
     "enabled": False, "hidden": True, "color": "indigo", "gate": "member", "group": "video"},
    {"id": "title-topics", "name": "标题选题", "icon": "Lightbulb",
     "desc": "输入文案/主题，生成标题与选题", "path": "/console/ai/title-topics",
     "enabled": True, "color": "blue", "gate": "member", "group": "text"},
    {"id": "voice-library", "name": "音色库", "icon": "Mic",
     "desc": "上传音色样本，复刻可复用音色", "path": "/console/ai/voice-library",
     "enabled": True, "color": "indigo", "gate": "member", "group": "human"},
    {"id": "digital-human", "name": "数字人合成", "icon": "UserSquare",
     "desc": "取文案→配音→对口型，合成数字人成片", "path": "/console/ai/digital-human",
     "enabled": True, "color": "purple", "gate": "member", "group": "human"},
    {"id": "video-upscale", "name": "视频超清", "icon": "Sparkles",
     "desc": "上传视频，AI 超分到 1440P", "path": "/console/ai/video-upscale",
     "enabled": True, "color": "amber", "gate": "member", "group": "video"},
    {"id": "video-watermark", "name": "视频去水印", "icon": "Eraser",
     "desc": "擦掉视频里的硬字幕与台标水印，1 元/分钟", "path": "/console/ai/video-watermark",
     "enabled": True, "color": "rose", "gate": "member", "group": "video"},
    {"id": "media-tools", "name": "视频工具箱", "icon": "Wrench",
     "desc": "横屏转竖屏 / 字幕提取 / 智能封面 / 声伴分离 / 语音降噪等 8 项",
     "path": "/console/ai/media-tools",
     "enabled": True, "color": "indigo", "gate": "member", "group": "video"},
]

# AI 创作分区的分组：按「你手上有什么素材」分，用户不用记功能名也能找到入口。
AI_GROUPS = [
    {"key": "text",  "name": "文本创作", "desc": "输入一句话，生成视频 / 图片 / 标题"},
    {"key": "image", "name": "图片创作", "desc": "上传一张图，生成视频，或做图片处理"},
    {"key": "video", "name": "视频处理", "desc": "已有视频的再加工：延长 / 超清 / 去水印 / 转竖屏"},
    {"key": "human", "name": "数字人与音色", "desc": "复刻你的音色，合成口播成片"},
]

# 独立入口（不进 AI 创作分区，侧栏单独一项）：工作流较长、自成一套，混在卡片墙里反而找不到。
STANDALONE_TOOLS = [
    {"id": "content-workbench", "name": "爆款工作台", "icon": "Flame",
     "desc": "今日热点一键引用，AI 改写/仿写成多平台文案", "path": "/console/wb",
     "enabled": False,  # 已下线：保留旧客户端素材、创作与版本链。
     "color": "rose", "gate": "any"},
    {"id": "ad-studio", "name": "广告成片工坊", "icon": "Clapperboard",
     "desc": "选行业样板，AI 生成广告脚本与分镜，仿写爆款风格，一键成片",
     "path": "/console/ads",
     "enabled": False,  # 已下线：与「数字人合成」的口播成片链路重复，两个入口讲同一件事。
                        # 同上——路由 /console/ads*、后端 /api/ads/* 与 ad_* 数据保留。
     "color": "amber", "gate": "member"},
]

_AI_BY_ID = {t["id"]: t for t in AI_TOOLS}


def list_ai_tools(include_disabled: bool = False) -> list[dict]:
    """AI 代理类工具列表（默认只返回已上线项）。include_disabled=True 时返回全部（含占位）。

    hidden=True 的项一律不返回（连「即将上线」占位都不显示），用于临时下架某功能入口。
    """
    return [t for t in AI_TOOLS
            if not t.get("hidden", False) and (include_disabled or t.get("enabled", False))]


def list_ai_groups(include_disabled: bool = False) -> list[dict]:
    """AI 创作分区按组返回：[{key, name, desc, tools:[...]}]，空组自动省略。"""
    tools = list_ai_tools(include_disabled=include_disabled)
    out = []
    for g in AI_GROUPS:
        items = [t for t in tools if t.get("group") == g["key"]]
        if items:
            out.append({**g, "tools": items})
    # 没打 group 的兜底进「其它」，避免新增工具忘了分组就从页面上消失
    rest = [t for t in tools if not t.get("group")]
    if rest:
        out.append({"key": "other", "name": "其它", "desc": "", "tools": rest})
    return out


def list_standalone_tools() -> list[dict]:
    return [t for t in STANDALONE_TOOLS if t.get("enabled", False)]


def get_ai_tool(tool_id: str) -> dict | None:
    return _AI_BY_ID.get(tool_id)


def list_tools(level: str | None = None, client: str = "web") -> list[dict]:
    """对外可见的工具列表。

    `level` 为调用方身份（`billing.user_level` 的 guest/vip/svip，管理员传 "svip"），
    `client` 为调用端：`svip_only` 的下线工具（视频号）是否带上由 free_download.channels_allowed
    决定——工作区只给 SVIP，开放平台（openapi）给 VIP／SVIP；其余身份只拿 enabled 的。
    不传（如未登录访问 /api/tools）等同 guest，行为与改动前一致。
    """
    from app.core import settings_store as store
    from app.core.free_download import channels_allowed
    price = store.get_float("export_cost", settings.export_cost)
    channels = channels_allowed(level or "guest", client)
    return [{**t, "price": price} for t in TOOLS
            if t.get("enabled", True) or (channels and t.get("svip_only"))]


# 有解析器的「平台下载工具」——与 get_resolver 的分支一一对应，加平台时两处一起改。
# 不能直接拿 TOOLS 全量：里面还混着非下载项（video-rewrite 是二创工作台，没有解析器）。
DOWNLOAD_TOOL_IDS = ("video-download", "xhs", "douyin", "bilibili", "kuaishou", "tiktok")


def download_tool_ids() -> list[str]:
    """所有下载类工具的 id（含已下线的视频号 / TikTok）。

    用于按工具筛 UsageRecord —— 视频放大、二创等业务也往同一张表写记录，统计
    「今日下载了几次」时必须排除它们（见 app/core/free_download.today_downloads）。
    """
    return list(DOWNLOAD_TOOL_IDS)


# 链接 → 工具 id 的域名特征。与 app/crawler/urlparser._PLATFORM_HOSTS 同源，
# 但这里的键就是工具 id（xhs/douyin/... 与 TOOLS 对齐），供「粘一条链接、自动判平台」用。
_TOOL_HOSTS = (
    ("xhs", ("xiaohongshu.com", "xhslink.com", "xhslink.cn")),
    ("douyin", ("douyin.com", "iesdouyin.com")),
    ("bilibili", ("bilibili.com", "b23.tv")),
    ("kuaishou", ("kuaishou.com", "gifshow.com", "chenzhongtech.com")),
    ("tiktok", ("tiktok.com",)),
    ("video-download", ("channels.weixin.qq.com", "finder.video.qq.com", "weixin.qq.com")),
)


def tool_hosts(tool_id: str) -> list[str]:
    """该工具识别的链接域名（含子域名）。开放平台 /tools 按调用方权限随工具一起下发，
    skill 据此识别平台——公开的 skill 模板因此不用写死受限工具的域名。"""
    return next((list(hosts) for tid, hosts in _TOOL_HOSTS if tid == tool_id), [])


def _download_input(text: str) -> tuple[str, str] | None:
    """Extract one exact supported host, without following redirects or guessing."""
    raw = (text or "").strip()
    if re.fullmatch(r"BV[a-zA-Z0-9]{10}", raw, re.I):
        return "bilibili", f"https://www.bilibili.com/video/{raw}"
    links = re.findall(r'''https?://[^\s<>"'，。！？、；：（）【】]+''', raw, re.I)
    links = list(dict.fromkeys(link.rstrip('),;!]}>”’') for link in links))
    if len(links) != 1:
        return None
    link = links[0]
    try:
        parsed = urlsplit(link)
        if parsed.username or parsed.password or parsed.port not in (None, 80 if parsed.scheme.lower() == 'http' else 443):
            return None
        host = (parsed.hostname or '').lower()
    except ValueError:
        return None
    for tool_id, hosts in _TOOL_HOSTS:
        if any(host == domain or host.endswith('.' + domain) for domain in hosts):
            return tool_id, link
    return None


def detect_tool_id(url: str) -> str | None:
    """Exact platform identification; unknown input has no implicit fallback."""
    detected = _download_input(url)
    return detected[0] if detected else None


def public_download_input(text: str) -> tuple[str, str] | None:
    """The aggregate entry never dispatches private/disabled tools, for any role."""
    detected = _download_input(text)
    if not detected:
        return None
    tool = _BY_ID.get(detected[0])
    return detected if tool and tool.get('enabled', True) and not tool.get('svip_only') else None


def is_svip_only(tool_id: str) -> bool:
    """该工具是否属于「对外下线、但对 SVIP 放行」这一档（目前只有视频号）。"""
    t = _BY_ID.get(tool_id)
    return bool(t and not t.get("enabled", True) and t.get("svip_only"))


def get_tool(tool_id: str) -> dict | None:
    return _BY_ID.get(tool_id)


def tool_price(tool_id: str, default: float | None = None) -> float:
    from app.core import settings_store as store
    price = store.get_float("export_cost", settings.export_cost)
    t = _BY_ID.get(tool_id)
    return price if t else (default if default is not None else price)


def tool_billing_mode(tool_id: str) -> str:
    t = _BY_ID.get(tool_id)
    return t.get("billing_mode", "per_use") if t else "per_use"


def tool_free_quota(tool_id: str) -> int:
    """该工具对未订阅用户（free 档）的免费次数（默认 0）。

    取代原先「free 套餐全局单值」，使免费试用可按工具区分：视频号恒为 0（仅付费），
    其它工具如需营销试用可在此工具项设 `free_quota > 0`。
    """
    t = _BY_ID.get(tool_id)
    return int(t.get("free_quota", 0)) if t else 0


async def _resolve_video_download(share_url: str):
    """视频号解析：注入元宝 cookie（后台维护，.env 兜底），适配统一签名。"""
    from app.resolve.resolver import resolve as _r
    from app.core.cookies import get_cookie
    from app.pipeline.exporter import mark_private_export
    video = await _r(share_url, get_cookie("yuanbao"))
    mark_private_export(video.export_id)
    return video


def get_resolver(tool_id: str):
    """返回工具的解析函数 async (share_url) -> ResolvedVideo；未知工具返回 None。"""
    if tool_id == "video-download":
        return _resolve_video_download
    if tool_id == "xhs":
        from app.resolve.xhs import resolve as _r
        return _r
    if tool_id == "douyin":
        from app.resolve.douyin import resolve as _r
        return _r
    if tool_id == "bilibili":
        from app.resolve.bilibili import resolve as _r
        return _r
    if tool_id == "kuaishou":
        from app.resolve.kuaishou import resolve as _r
        return _r
    if tool_id == "tiktok":
        from app.resolve.tiktok import resolve as _r
        return _r
    return None
