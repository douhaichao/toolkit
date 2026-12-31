"""NetworkRecorder：监听并落盘浏览器请求/响应（设计方案 §3.4）。

仅在 settings.crawler_network_log=True 时启用，用于排查平台接口结构变化。
输出 JSONL：data/logs/network.log，每行一个请求或响应事件。
"""
from __future__ import annotations

import json
import time
from typing import Any

from app.core.config import settings

_MAX_BODY = 20000  # 单条响应体最大记录长度，避免日志爆炸


class NetworkRecorder:
    def __init__(self, platform: str, resource_id: str) -> None:
        self.platform = platform
        self.resource_id = resource_id
        self.path = settings.log_dir / "network.log"

    def _write(self, event: dict[str, Any]) -> None:
        event.update({"ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                      "platform": self.platform, "resource_id": self.resource_id})
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001
            pass

    def attach(self, page) -> None:
        page.on("request", self._on_request)
        page.on("response", self._on_response)

    def _on_request(self, request) -> None:
        try:
            self._write({"kind": "request", "method": request.method, "url": request.url,
                         "post_data": (request.post_data or "")[:2000]})
        except Exception:  # noqa: BLE001
            pass

    async def _on_response(self, response) -> None:
        try:
            ct = (response.headers or {}).get("content-type", "")
            body = ""
            if "json" in ct.lower():
                try:
                    body = (await response.text())[:_MAX_BODY]
                except Exception:  # noqa: BLE001
                    body = ""
            self._write({"kind": "response", "status": response.status,
                         "url": response.url, "content_type": ct, "body": body})
        except Exception:  # noqa: BLE001
            pass
