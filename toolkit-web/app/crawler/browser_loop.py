"""Playwright 专用事件循环：解决 Windows 上 Chromium（子进程）无法启动的问题。

背景：Playwright 以「子进程」方式拉起浏览器，而 Windows 的 SelectorEventLoop 不支持
asyncio 子进程（会抛空消息的 NotImplementedError）。uvicorn 在 `--reload` / 多 worker
模式下会强制使用 SelectorEventLoop（见 uvicorn/loops/asyncio.py），于是本地 `uvicorn
--reload` 跑采集就会报「Chromium 启动失败」。

方案：Windows 上把整个采集协程丢到一个「常驻 ProactorEventLoop 后台线程」里执行，
再把结果桥接回请求所在的事件循环。非 Windows（生产 Linux/Docker）完全不改变行为——
直接在调用方循环内 await，零风险。
"""
from __future__ import annotations

import asyncio
import sys
import threading
from typing import Awaitable, Callable, TypeVar

_T = TypeVar("_T")


class _DedicatedLoop:
    """常驻后台线程 + ProactorEventLoop（仅 Windows 用到）。"""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()

    def _ensure(self) -> asyncio.AbstractEventLoop:
        if self._loop is not None:
            return self._loop
        with self._lock:
            if self._loop is None:
                loop = asyncio.ProactorEventLoop()   # 支持子进程；本类仅在 Windows 触达
                threading.Thread(target=self._run, args=(loop,),
                                 name="playwright-proactor-loop", daemon=True).start()
                self._loop = loop
        return self._loop

    @staticmethod
    def _run(loop: asyncio.AbstractEventLoop) -> None:
        asyncio.set_event_loop(loop)
        loop.run_forever()

    async def run(self, coro_factory: Callable[[], Awaitable[_T]]) -> _T:
        loop = self._ensure()
        fut = asyncio.run_coroutine_threadsafe(coro_factory(), loop)
        return await asyncio.wrap_future(fut)   # 在调用方循环上 await 跨线程结果


_dedicated = _DedicatedLoop()


async def run_on_browser_loop(coro_factory: Callable[[], Awaitable[_T]]) -> _T:
    """在「支持子进程」的事件循环上执行采集协程。

    Windows：常驻 ProactorEventLoop 后台线程（绕开 uvicorn --reload 的 SelectorEventLoop）。
    其它平台：原地 await，保持现有行为不变。
    """
    if sys.platform == "win32":
        return await _dedicated.run(coro_factory)
    return await coro_factory()
