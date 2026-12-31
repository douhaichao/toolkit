"""BrowserManager：全局唯一的 Playwright 浏览器管理（设计方案 §3.1）。

- 全局单例，禁止各平台自行启动浏览器。
- 负责 Chromium 生命周期、Context 创建、Cookie / storage_state 注入。
- 惰性启动；进程退出时可显式 close()。
"""
from __future__ import annotations

import asyncio
from typing import Optional

from app.core.config import settings

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")


class BrowserNotAvailable(RuntimeError):
    """Playwright 或 Chromium 未就绪。"""


def cookie_header_to_cookies(cookie_header: str, domain: str) -> list[dict]:
    """把 'k=v; k2=v2' 的 Cookie 头转成 Playwright add_cookies 需要的结构。"""
    out: list[dict] = []
    for part in (cookie_header or "").split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        name, _, value = part.partition("=")
        name = name.strip()
        if not name:
            continue
        out.append({"name": name, "value": value.strip(), "domain": domain, "path": "/"})
    return out


class BrowserManager:
    """异步单例。用 get() 获取，start() 惰性拉起浏览器。"""

    _instance: Optional["BrowserManager"] = None

    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._lock = asyncio.Lock()

    @classmethod
    def get(cls) -> "BrowserManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def start(self):
        if self._browser is not None:
            return self._browser
        async with self._lock:
            if self._browser is not None:
                return self._browser
            try:
                from playwright.async_api import async_playwright
            except ImportError as e:  # noqa: BLE001
                raise BrowserNotAvailable(
                    "未安装 Playwright，请先 `pip install playwright`") from e
            try:
                self._pw = await async_playwright().start()
                self._browser = await self._pw.chromium.launch(
                    headless=settings.crawler_headless,
                    args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
                )
            except NotImplementedError as e:
                # 当前事件循环不支持子进程（典型：Windows 上 uvicorn --reload 的 SelectorEventLoop）。
                # 正常情况下 browser_loop 已把采集切到 ProactorEventLoop 线程，走不到这里。
                raise BrowserNotAvailable(
                    "当前事件循环不支持子进程，无法启动 Chromium（Windows 上多因 `uvicorn --reload` "
                    "使用 SelectorEventLoop 所致）。请去掉 --reload 启动，或用 Docker/Linux 运行。") from e
            except Exception as e:  # noqa: BLE001
                raise BrowserNotAvailable(
                    f"Chromium 启动失败，请先 `playwright install chromium`：{e}") from e
            return self._browser

    async def new_context(self, *, cookie_header: str = "", storage_state: Optional[dict] = None,
                          domain: str = "", origin: str = "", user_agent: str = ""):
        """创建带凭证的浏览器上下文。storage_state 优先，否则用 cookie 头注入。"""
        browser = await self.start()
        kwargs: dict = {"user_agent": user_agent or _UA, "viewport": {"width": 1280, "height": 800},
                        "locale": "zh-CN"}
        if storage_state:
            kwargs["storage_state"] = storage_state
        ctx = await browser.new_context(**kwargs)
        if not storage_state and cookie_header and domain:
            try:
                await ctx.add_cookies(cookie_header_to_cookies(cookie_header, domain))
            except Exception:  # noqa: BLE001
                pass
        return ctx

    async def close(self):
        async with self._lock:
            if self._browser is not None:
                try:
                    await self._browser.close()
                finally:
                    self._browser = None
            if self._pw is not None:
                try:
                    await self._pw.stop()
                finally:
                    self._pw = None
