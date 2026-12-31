"""元宝 cookie 健康检查 —— 手动 CLI 入口（薄封装）。

核心逻辑在 app/core/cookie_health.py，已被应用内调度器（随容器每天自动跑）与后台运维面板复用。
本脚本仅供在服务器上临时手动跑一次：
    python -m app.tasks.check_yuanbao_cookie
配置（探针链接 / Server酱 key）现由后台『系统设置』维护（DB 优先、.env 兜底）。
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

# 允许从任意 cwd 运行：切到项目根，好让 .env / data 相对路径都对（容器内为 /app）
ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from app.core import cookie_health  # noqa: E402


def main() -> int:
    res = asyncio.run(cookie_health.run_and_notify(trigger="manual"))
    print(f"检查结果：{res['status']} — {res['detail']}"
          f"（推送={'是' if res['pushed'] else '否'}）")
    return 0 if res["status"] != "expired" else 1


if __name__ == "__main__":
    raise SystemExit(main())
