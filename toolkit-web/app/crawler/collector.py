"""Collector：采集编排（BrowserManager + NetworkRecorder + Extractor）。

对外唯一入口 collect(platform, share_url) -> ResolvedVideo：
  解析链接 → 用注入 cookie 的浏览器打开真实页面 → 捕获页面自身发起的
  已签名 JSON 响应 + 读取 window.__INITIAL_STATE__ → 提取无水印直链。
"""
from __future__ import annotations

import asyncio
import json

from app.core.config import settings
from app.core.cookies import get_cookie, get_storage_state
from app.crawler import extractors, urlparser
from app.crawler.browser import BrowserManager, BrowserNotAvailable
from app.crawler.recorder import NetworkRecorder
from app.resolve.resolver import ResolvedVideo, ResolveError

_MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
              "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")

# 读取页面 SSR 初始状态：在页面内序列化后返回**字符串**（跨 CDP 边界不触发 Playwright
# "object reference chain is too long"）。要点：
#   1) 只取「内容子树」（如小红书 note.noteDetailMap），避开整棵状态树里成百上千个无关模块
#      （worldCup/liveList/search…）+ Vue3 响应式对象的循环引用——整棵 stringify 必抛
#      "Converting circular structure to JSON" 或超出字符串上限 → 整条 SSR 数据丢失。
#   2) 断环用「祖先路径」判定（进栈 add / 出栈 delete），只断真正的环，不像全局 WeakSet
#      那样把同级共享的子对象也误删（否则视频节点可能被提前标记而丢失）。
#   3) 限深 + 限节点数，防响应式 getter 展开出的巨树跑飞。
# 返回 JSON 数组（可能多个子树），Python 侧 json.loads 后并入 sources 交给深度遍历提取器。
_INITIAL_STATE_JS = """() => {
  const roots = [window.__INITIAL_STATE__, window.__INITIAL_SSR_STATE__,
                 window._ROUTER_DATA, window.__APOLLO_STATE__, window.__playinfo__,
                 window.__UNIVERSAL_DATA_FOR_REHYDRATION__, window.SIGI_STATE].filter(Boolean);
  if (!roots.length) return null;
  const targets = [];
  for (const r of roots) {
    try { if (r.note && r.note.noteDetailMap) targets.push(r.note.noteDetailMap); } catch (e) {}
  }
  const MAX = 80000; let n = 0;
  const enc = (v, anc, d) => {
    if (n++ > MAX || d > 40) return undefined;
    if (v === null || typeof v !== 'object') return (typeof v === 'function') ? undefined : v;
    if (anc.has(v)) return undefined;            // 仅当是祖先才断（真环）
    anc.add(v);
    let out;
    if (Array.isArray(v)) out = v.map(x => enc(x, anc, d + 1));
    else { out = {}; for (const k in v) { try { out[k] = enc(v[k], anc, d + 1); } catch (e) {} } }
    anc.delete(v);
    return out;
  };
  try {
    const cleaned = (targets.length ? targets : roots).map(t => enc(t, new Set(), 0));
    return JSON.stringify(cleaned);
  } catch (e) { return null; }
}"""

# 平台 → (页面地址模板, cookie 域, 捕获 URL 关键字, 提取函数[, ua 可选])
_PLATFORMS = {
    "douyin": {
        "page": "https://www.douyin.com/video/{id}",
        "domain": ".douyin.com",
        "keywords": ("aweme", "detail", "feed", "post", "web_api", "related"),
        "extract": extractors.extract_douyin,
    },
    "xhs": {
        "page": "https://www.xiaohongshu.com/explore/{id}",
        "domain": ".xiaohongshu.com",
        "keywords": ("note", "feed", "explore", "web_api", "detail"),
        "extract": extractors.extract_xhs,
        # xhs 页面地址由 _xhs_page_url 专门拼（explore/{id} + 透传 xsec_token），见下
    },
    "bilibili": {
        # 用移动 H5 页 + 移动 UA：H5 播放器更倾向返回 durl 单文件 mp4（免音视频合并，≤720P）
        "page": "https://m.bilibili.com/video/{id}",
        "domain": ".bilibili.com",
        "keywords": ("playurl", "playinfo", "durl", "player"),
        "extract": extractors.extract_bilibili,
        "ua": _MOBILE_UA,
    },
    "kuaishou": {
        "page": "https://www.kuaishou.com/short-video/{id}",
        "domain": ".kuaishou.com",
        "keywords": ("graphql", "visionVideoDetail", "photo", "feed"),
        "extract": extractors.extract_kuaishou,
    },
    "tiktok": {
        # TikTok 作品页需带作者名（/@user/video/{id}），故优先用 302 跟随后的真实链接；
        # 兜底模板用占位 @i（TikTok 会按 video id 定位，作者名容错）。
        "page": "https://www.tiktok.com/@i/video/{id}",
        "domain": ".tiktok.com",
        "keywords": ("item", "aweme", "detail", "feed", "/api/", "reflow"),
        "extract": extractors.extract_tiktok,
        "use_real_url": True,
    },
}


# 风控高发平台：短时重复失败（未捕获到任何数据）时做指数退避重试；小红书/B站的失败多为
# 确定性问题，重试无益，故不在此列。
_RETRY_PLATFORMS = {"douyin", "kuaishou"}


def _xhs_page_url(info) -> str:
    """小红书页面地址：用 explore/{id}（该页会把笔记详情注入 __INITIAL_STATE__.note.noteDetailMap），
    并透传短链跳转真实 URL 上的 xsec_token / xsec_source。

    不能直接用 302 后的真实链接：其为 discovery/item 分享落地页，**不注入 noteDetailMap**
    （只有评论接口在跑），提取器拿不到视频；而缺 xsec_token 又会让笔记数据被降级为空壳。
    故 explore/{id} + xsec_token 两者都要。
    """
    from urllib.parse import urlparse, parse_qs, quote
    q = parse_qs(urlparse(info.real_url).query)
    tok = (q.get("xsec_token") or [""])[0]
    src = (q.get("xsec_source") or [""])[0] or "pc_feed"
    url = f"https://www.xiaohongshu.com/explore/{info.resource_id}"
    if tok:
        url += f"?xsec_token={quote(tok, safe='')}&xsec_source={src}"
    return url


async def collect(platform: str, share_url: str) -> ResolvedVideo:
    """采集入口：在「支持子进程」的事件循环上执行实际采集（见 browser_loop）。

    Windows 上 uvicorn --reload 会用 SelectorEventLoop（无法启动浏览器子进程），
    故把 _collect_impl 丢到常驻 ProactorEventLoop 线程执行；Linux/生产原地执行不变。

    抖音/快手风控失败时，按 settings.crawler_retry 做指数退避重试（仅针对被标记
    retryable 的风控错误，凭证/结构类失败不重试）。
    """
    from app.crawler.browser_loop import run_on_browser_loop
    attempts = 1 + (settings.crawler_retry if platform in _RETRY_PLATFORMS else 0)
    for i in range(attempts):
        try:
            return await run_on_browser_loop(lambda: _collect_impl(platform, share_url))
        except ResolveError as e:
            if i + 1 >= attempts or not getattr(e, "retryable", False):
                raise
            await asyncio.sleep(settings.crawler_retry_backoff_ms * (2 ** i) / 1000)
    raise ResolveError("采集重试均失败")  # 理论不可达（循环内必 return 或 raise）


async def _collect_impl(platform: str, share_url: str) -> ResolvedVideo:
    conf = _PLATFORMS.get(platform)
    if not conf:
        raise ResolveError(f"暂不支持的平台: {platform}")

    info = await urlparser.parse(share_url)
    if info.platform and info.platform != platform:
        platform = info.platform
        conf = _PLATFORMS.get(platform, conf)
    if not info.resource_id:
        if platform == "bilibili" and any(k in (info.real_url or share_url)
                                          for k in ("/bangumi/", "/cheese/")):
            raise ResolveError("B站番剧/课程暂不支持，仅支持普通投稿视频（BV/av 链接）")
        raise ResolveError("未能从链接解析出作品 id（可能是短链跳转失败或链接格式变化）")

    if not (get_cookie(platform) or get_storage_state(platform)):
        raise ResolveError(f"未配置 {platform} 登录凭证，请在管理后台『凭证维护』填写 cookie")

    # 页面地址：xhs 需 explore/{id} + xsec_token（见 _xhs_page_url）；TikTok 等作品页需带
    # 作者名，优先用跟随重定向后的真实链接；其余用模板。
    if platform == "xhs":
        page_url = _xhs_page_url(info)
    elif conf.get("use_real_url") and info.real_url.startswith("http") and info.resource_id in info.real_url:
        page_url = info.real_url
    else:
        page_url = conf["page"].format(id=info.resource_id)
    keywords = conf["keywords"]
    captured: list[dict] = []

    try:
        bm = BrowserManager.get()
        ctx = await bm.new_context(cookie_header=get_cookie(platform),
                                   storage_state=get_storage_state(platform),
                                   domain=conf["domain"], user_agent=conf.get("ua", ""))
    except BrowserNotAvailable as e:
        raise ResolveError(f"采集浏览器未就绪：{e}") from e

    try:
        page = await ctx.new_page()
        if settings.crawler_network_log:
            NetworkRecorder(platform, info.resource_id).attach(page)

        async def _on_response(resp):
            try:
                url = resp.url
                if not any(k in url for k in keywords):
                    return
                ct = (resp.headers or {}).get("content-type", "")
                if "json" not in ct.lower():
                    return
                captured.append(await resp.json())
            except Exception:  # noqa: BLE001
                pass

        page.on("response", _on_response)
        try:
            await page.goto(page_url, wait_until="domcontentloaded",
                            timeout=settings.crawler_timeout_ms)
        except Exception as e:  # noqa: BLE001
            raise ResolveError(f"打开页面失败（凭证失效或风控）：{e}") from e
        await page.wait_for_timeout(settings.crawler_settle_ms)

        # 页面初始状态（SSR 注入，小红书常用）：返回字符串跨 CDP 边界，避免对象序列化限制
        initial = None
        try:
            raw = await page.evaluate(_INITIAL_STATE_JS)
            initial = json.loads(raw) if raw else None
        except Exception:  # noqa: BLE001
            initial = None
    finally:
        try:
            await ctx.close()
        except Exception:  # noqa: BLE001
            pass

    sources = list(captured)
    # initial 为 _INITIAL_STATE_JS 返回的 JSON 数组（一个或多个内容子树）；SSR 优先于抓包
    if isinstance(initial, list):
        sources = initial + sources
    elif initial:
        sources.insert(0, initial)
    if not sources:
        err = ResolveError("未捕获到任何数据（页面可能需要登录或已触发风控）")
        err.retryable = True   # 风控型瞬时失败：由 collect() 对抖音/快手做退避重试
        raise err

    media = conf["extract"](sources, info.resource_id)
    if not media or (not media.get("url") and not media.get("images")):
        raise ResolveError("已打开页面但未提取到视频直链（接口结构可能已变，请查看日志）")
    if not media.get("url") and media.get("images"):
        raise ResolveError("该内容为图文（无视频），当前工具仅支持视频下载")

    return ResolvedVideo(
        url=media["url"],
        export_id=info.resource_id,
        title=media.get("title") or "",
        cover=media.get("cover") or "",
        nickname=media.get("nickname") or "",
        images=media.get("images") or None,
        raw={"page_url": page_url, "captured": len(captured)},
    )
