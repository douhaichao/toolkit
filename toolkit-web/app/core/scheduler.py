"""应用内每日调度：随容器启动，每天自动跑一次元宝 cookie 健康检查。

目的：免去在服务器手配 cron —— 迁移到任何机器都零调度配置，符合『迁库即迁』诉求。
约束：仅适用于单进程单 worker（见 Dockerfile CMD 无 --workers）。若改 --workers>1
      或多容器副本，此调度会 N 倍重复执行，届时应改回外部 cron 或加分布式锁。
"""
from __future__ import annotations

import asyncio

_DAY = 24 * 3600
_FIRST_DELAY = 120        # 启动 2 分钟后先跑一次（等 DB/表就绪）
_task: asyncio.Task | None = None


async def _loop() -> None:
    await asyncio.sleep(_FIRST_DELAY)
    while True:
        try:
            from app.core import ops
            await ops.run_action("health_check", trigger="cron")
        except Exception:  # noqa: BLE001  调度循环永不因单次异常而退出
            pass
        await asyncio.sleep(_DAY)


def start() -> None:
    global _task
    if _task is not None:
        return
    try:
        _task = asyncio.create_task(_loop())
    except RuntimeError:
        # 无运行中的事件循环（理论上 startup 阶段已有），忽略
        _task = None
