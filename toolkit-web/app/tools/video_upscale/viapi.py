"""阿里云视频超分辨 SuperResolveVideo（视频增强 videoenhan 2020-03-20）：提交 + 轮询。

BYOK：用「用户自己的」阿里云 AK/SK 签名调用——算力费走用户账户；AK/SK 随请求临时传入、
用完即弃，绝不入库。为什么在服务器代签而非客户端直连：SuperResolveVideo 是阿里云 POP（AK/SK
ACS3 签名）接口，且源视频/成片都要经平台上海 OSS 中转，服务器统一编排最简洁（对齐 bailian_video）。

对齐 bailian_video 的三条原则：
- 懒加载：官方 SDK（alibabacloud_videoenhan20200320）只在真正调用时 import；未装/未配时
  available() 给出原因，接口据此返回「未启用」，不影响应用启动。
- 独立小执行器：提交 + 轮询是阻塞网络 I/O（同步 SDK），放 max_workers=2 的线程池，既不卡
  事件循环又限并发（超分按视频时长计费，防误刷）。
- 每次用「用户」AK/SK 现建 Client（不复用，密钥随用户不同）。

调用链（对齐落地方案文档 §四）：SuperResolveVideo（异步提交，传源视频公网直链）→ 拿 RequestId
作为 JobId → 轮询 GetAsyncJobResult 直到 PROCESS_SUCCESS/PROCESS_FAILED/超时 → 取 Result.VideoUrl。

⚠️ 适配点（联调时按官方文档/实测核对：
   https://help.aliyun.com/zh/viapi/developer-reference/api-videoenhan-2020-03-20-superresolvevideo ）：
- 产品/版本：视频增强 videoenhan 2020-03-20，endpoint videoenhan.{region}.aliyuncs.com（固定上海）；
- 异步任务号：提交响应的 RequestId 作为 GetAsyncJobResult 的 JobId；
- 状态字面量：成功 PROCESS_SUCCESS、失败 PROCESS_FAILED、处理中 PROCESSING/QUEUING；
- 结果路径：Data.Result 是 JSON 串，内含 VideoUrl（超分成片临时直链，有效期约 30min）。
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from app.core.config import settings

# 提交/轮询为阻塞网络 I/O，独立小线程池（并发=2）
EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="upscale")


def available() -> tuple[bool, str]:
    """能否调用：返回 (ok, 原因)。开关关 / SDK 缺失时 ok=False，原因用于接口回显。"""
    from app.core import settings_store as store
    if not store.feature_enabled("video_upscale_enabled"):
        return False, "视频超清未启用（后台『系统设置 → 视频超清』开启）"
    try:
        import oss2
        from alibabacloud_tea_openapi import models
        from alibabacloud_videoenhan20200320.client import Client
        import alibabacloud_videoenhan20200320  # noqa: F401
    except Exception:  # noqa: BLE001  未安装/加载失败都视为不可用
        return False, "服务器未安装超分 SDK（alibabacloud_videoenhan20200320），暂无法视频超清"
    return True, ""


def _client(access_key_id: str, access_key_secret: str):
    """用「用户」AK/SK 现建 videoenhan 客户端（endpoint 固定上海）。"""
    from alibabacloud_videoenhan20200320.client import Client
    from alibabacloud_tea_openapi import models as open_api_models

    cfg = open_api_models.Config(access_key_id=access_key_id, access_key_secret=access_key_secret)
    cfg.endpoint = f"videoenhan.{settings.video_upscale_region}.aliyuncs.com"
    return Client(cfg)


def _extract_video_url(result_str: str) -> str:
    """Data.Result 是 JSON 串，取 VideoUrl（兼容大小写/嵌套微调）。"""
    try:
        data = json.loads(result_str) if isinstance(result_str, str) else (result_str or {})
    except (TypeError, ValueError):
        return ""
    if not isinstance(data, dict):
        return ""
    for k in ("VideoUrl", "videoUrl", "video_url", "Url", "url"):
        v = data.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def super_resolve(video_url: str, access_key_id: str, access_key_secret: str,
                  *, bit_rate: Optional[int] = None,
                  on_stage=None) -> str:
    """同步超分（阻塞，供 run_in_executor 调用）：提交任务→轮询→返回超分成片临时直链。

    video_url 须为阿里云可拉取的公网/签名直链（上海 OSS 源）；access_key_* 为用户 BYOK 凭证。
    不可用 / 提交失败 / 处理失败 / 超时抛 RuntimeError（信息用于任务 error 回显）。
    """
    import time as _t

    ok, reason = available()
    if not ok:
        raise RuntimeError(reason)
    if not access_key_id or not access_key_secret:
        raise RuntimeError("未提供阿里云 AK/SK（视频超清为 BYOK，请在「模型设置」填写你的阿里云 AccessKey）")
    from alibabacloud_videoenhan20200320 import models as ve

    client = _client(access_key_id, access_key_secret)
    br = int(bit_rate if bit_rate is not None else settings.video_upscale_bitrate)

    # 1) 提交异步超分任务（720P → 1440P，2 倍超分）
    if on_stage:
        on_stage("super_resolving")
    try:
        resp = client.super_resolve_video(ve.SuperResolveVideoRequest(video_url=video_url, bit_rate=br))
        job_id = getattr(resp.body, "request_id", "") or ""
    except Exception as e:  # noqa: BLE001  SDK 异常含 code/message，截断回显
        raise RuntimeError(f"超分提交失败：{str(e)[:200]}") from e
    if not job_id:
        raise RuntimeError("超分提交失败：未返回任务号（RequestId）")

    # 2) 轮询 GetAsyncJobResult 直到终态或超时
    deadline = _t.monotonic() + max(60, settings.video_upscale_poll_timeout)
    interval = max(1.0, settings.video_upscale_poll_interval)
    while True:
        if _t.monotonic() > deadline:
            raise RuntimeError(f"超分超时（>{settings.video_upscale_poll_timeout}s），请稍后重试或换更短视频")
        _t.sleep(interval)
        try:
            r = client.get_async_job_result(ve.GetAsyncJobResultRequest(job_id=job_id))
            data = r.body.data
        except Exception:  # noqa: BLE001  单次查询抖动不判死，下轮重查
            continue
        status = str(getattr(data, "status", "") or "").upper()
        if status == "PROCESS_FAILED" or status.startswith("FAIL"):
            msg = getattr(data, "error_message", "") or getattr(data, "error_code", "") or status
            raise RuntimeError(f"超分失败：{str(msg)[:200]}")
        if status == "PROCESS_SUCCESS" or status.startswith("SUCCESS"):
            out = _extract_video_url(getattr(data, "result", ""))
            if not out:
                raise RuntimeError("超分完成但未取到成片 URL（结果结构变化？请核对适配点）")
            return out
        # PROCESSING / QUEUING → 继续轮询
