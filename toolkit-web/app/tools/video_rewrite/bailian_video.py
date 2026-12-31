"""百炼视频理解（RunVideoAnalysis 系列，平台提供）：服务器持平台阿里云 AK/SK 签名调用。

为什么在服务器做：官方 RunVideoAnalysis / GetVideoAnalysisTask 是阿里云 POP（AK/SK ACS3 签名）
接口，桌面端 BYOK 只持 Bearer Key、无法在客户端安全签名 —— 故由本模块用「平台」AK/SK
代理转发，费用走平台账户；桌面端只提交素材、拿转写文本，不接触任何密钥。

对齐 asr.py 的三条原则：
- 懒加载：官方 SDK（alibabacloud_quanmiaolightapp20240801）只在真正调用时 import；
  未安装 / 未配置时 available() 给出原因，接口据此返回「未启用」，不影响应用启动。
- 独立小执行器：提交 + 轮询是阻塞网络 I/O（官方 SDK 为同步风格），放 max_workers=2
  的线程池，既不卡事件循环、又限并发（视频理解按量计费，防误刷）。
- 客户端单例：Client 首次构建后复用。

调用链：submit_video_analysis_task（异步提交，传素材公网直链）→ 轮询
get_video_analysis_task 直到成功/失败/超时 → 从结果里取 ASR 全文（videoCaptions）。

⚠️ 适配点（联调时核对，官方文档：
   https://help.aliyun.com/zh/model-studio/api-quanmiaolightapp-2024-08-01-runvideoanalysis）：
- generate_options 取值：这里用 ["videoAnalysis"]（视频理解，产出含 ASR 字幕）；
- 任务状态字面量：成功按 SUCCESS/SUCCESSED 兼容判断，失败按 FAIL 前缀；
- 结果里 ASR 字段路径：按 videoCaptionResult.videoCaptions[].text 取，另递归兜底搜 asr 文本。
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from app.core.config import settings

# 提交/轮询为阻塞网络 I/O，独立小线程池（并发=2），与 ASR 的 CPU 执行器互不影响
EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bailian")

_client = None
_client_lock = threading.Lock()


def _keys() -> tuple[str, str]:
    """Only use the dedicated credential pair."""
    ak = (settings.bailian_access_key_id or "").strip()
    sk = (settings.bailian_access_key_secret or "").strip()
    return ak, sk


def available() -> tuple[bool, str]:
    """能否调用：返回 (ok, 原因)。开关关 / 依赖缺失 / 未配置时 ok=False，原因用于接口回显。"""
    if not settings.bailian_video_enabled:
        return False, "百炼视频转文本未启用（配置 bailian_video_enabled 为关）"
    ak, sk = _keys()
    if not ak or not sk:
        return False, "百炼专用凭据缺失"
    if not (settings.bailian_workspace_id or "").strip():
        return False, "服务器未配置百炼业务空间 ID（WXV_BAILIAN_WORKSPACE_ID）"
    try:
        from alibabacloud_quanmiaolightapp20240801.client import Client
        from alibabacloud_tea_openapi import models
        import alibabacloud_quanmiaolightapp20240801  # noqa: F401
    except Exception:  # noqa: BLE001  未安装/加载失败都视为不可用
        return False, "服务器未安装百炼 SDK（alibabacloud_quanmiaolightapp20240801），暂无法视频转文本"
    return True, ""


def _get_client():
    """懒加载 + 单例。endpoint 按 region 拼：quanmiaolightapp.{region}.aliyuncs.com。"""
    global _client
    if _client is not None:
        return _client
    with _client_lock:
        if _client is None:
            from alibabacloud_quanmiaolightapp20240801.client import Client
            from alibabacloud_tea_openapi import models as open_api_models

            ak, sk = _keys()
            cfg = open_api_models.Config(access_key_id=ak, access_key_secret=sk)
            cfg.endpoint = f"quanmiaolightapp.{settings.bailian_region}.aliyuncs.com"
            _client = Client(cfg)
    return _client


# ---------- 结果解析：从任务产物里抠出 ASR 全文 ----------
def _captions_text(node) -> str:
    """videoCaptions 形如 [{"text": "...", "startTime": ..., ...}]，按序拼 text。"""
    if not isinstance(node, list):
        return ""
    parts = []
    for it in node:
        if isinstance(it, dict):
            t = (it.get("text") or it.get("sentence") or "").strip()
            if t:
                parts.append(t)
    return "\n".join(parts).strip()


def _find_asr_text(node) -> str:
    """递归搜结果树：优先 videoCaptions 列表；兜底任何名为 asr/asrText 的字符串字段。

    ⚠️ 适配点：官方结果路径为 payload.output.videoCaptionResult.videoCaptions[]，
    这里做成递归查找以兼容结构小改版。
    """
    if isinstance(node, dict):
        for key in ("videoCaptions", "video_captions"):
            got = _captions_text(node.get(key))
            if got:
                return got
        for key in ("asr", "asrText", "asr_text"):
            v = node.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip()
        for v in node.values():
            got = _find_asr_text(v)
            if got:
                return got
    elif isinstance(node, list):
        for v in node:
            got = _find_asr_text(v)
            if got:
                return got
    return ""


def transcribe_url(video_url: str, model_id: Optional[str] = None) -> str:
    """同步转写（阻塞，供 run_in_executor 调用）：提交任务→轮询→返回 ASR 全文。

    video_url 须为公网可拉取直链（api.py 的 _asset_public_url 签名直链）；
    model_id 为百炼 videoModelId（桌面端档位/自定义值），留空用 settings.bailian_video_model
    或百炼侧默认。不可用 / 失败 / 超时抛 RuntimeError（信息用于任务 error 回显）。
    """
    ok, reason = available()
    if not ok:
        raise RuntimeError(reason)
    from alibabacloud_quanmiaolightapp20240801 import models as qm

    client = _get_client()
    ws = settings.bailian_workspace_id.strip()
    vm = (model_id or settings.bailian_video_model or "").strip() or None

    # 1) 提交异步任务（videoAnalysis 产物含 ASR 字幕）
    req = qm.SubmitVideoAnalysisTaskRequest(
        video_url=video_url,
        video_model_id=vm,
        generate_options=["videoAnalysis"],   # ⚠️ 适配点：取值以官方文档为准
    )
    try:
        resp = client.submit_video_analysis_task(ws, req)
        task_id = resp.body.data.task_id
    except Exception as e:  # noqa: BLE001  SDK 异常信息含 code/message，截断回显
        raise RuntimeError(f"百炼提交失败：{str(e)[:200]}") from e
    if not task_id:
        raise RuntimeError("百炼提交失败：未返回 taskId")

    # 2) 轮询直到终态或超时
    deadline = time.monotonic() + max(30, settings.bailian_video_poll_timeout)
    interval = max(1.0, settings.bailian_video_poll_interval)
    while True:
        if time.monotonic() > deadline:
            raise RuntimeError(f"百炼转写超时（>{settings.bailian_video_poll_timeout}s），请稍后重试或换更短素材")
        time.sleep(interval)
        try:
            r = client.get_video_analysis_task(ws, qm.GetVideoAnalysisTaskRequest(task_id=task_id))
            data = r.body.data
        except Exception:  # noqa: BLE001  单次查询抖动不判死，下轮重查
            continue
        status = str(getattr(data, "task_status", "") or "").upper()
        if status.startswith("FAIL"):  # FAILED / FAIL
            msg = getattr(data, "error_message", "") or getattr(data, "message", "") or status
            raise RuntimeError(f"百炼转写失败：{str(msg)[:200]}")
        if status.startswith("SUCCESS"):  # SUCCESS / SUCCESSED（⚠️ 适配点：以实测字面量为准）
            payload = data.to_map() if hasattr(data, "to_map") else {}
            text = _find_asr_text(payload)
            if not text:
                raise RuntimeError("百炼转写完成但未取到 ASR 文本（结果结构变化？请核对适配点）")
            return text
        # PENDING / RUNNING → 继续轮询
