"""提取文本(ASR)：本地 faster-whisper（CPU, int8）。

跨平台/资源友好的三条原则（代码两端完全一致，差异只在配置与镜像）：
- 懒加载：faster-whisper 只在真正转写时 import；未安装或开关关闭时 available() 给出原因，
  转写接口据此返回「未启用」——保证纯源码机（未装依赖）也能正常启动、不因顶层 import 崩。
- 单工作线程执行器：转写是阻塞 CPU 任务，放 max_workers=1 的线程池串行执行，
  既不卡事件循环，又强制并发=1（保护 2 核 3G，防 OOM）。
- 模型单例缓存：首次加载后复用（省去每次读盘）。模型/线程/量化/缓存目录全走 settings。

音频解码依赖 faster-whisper 自带的 av（内置 FFmpeg 库），可直接读 mp4，无需系统 ffmpeg；
系统 ffmpeg 仅用于 storage 里的时长探测（缺失即降级，不阻断）。
"""
from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from app.core.config import settings

# —— 模型下载环境（必须在 import faster_whisper / huggingface_hub 之前设好）——
# HF 新版 Xet 存储后端偶发 401（cas-server.xethub.hf.co）——强制走经典下载通道，避开 Xet。
if getattr(settings, "asr_disable_xet", True):
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
# 国内网络走镜像（默认 hf-mirror.com），加速并避开直连 HF 的网络问题；已有 HF_ENDPOINT 则尊重之。
if getattr(settings, "asr_hf_endpoint", ""):
    os.environ.setdefault("HF_ENDPOINT", settings.asr_hf_endpoint)

# 串行执行器：所有 ASR 阻塞任务在此跑，强制并发=1（保护 2 核 3G）
EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="asr")

_model = None
_model_lock = threading.Lock()


def available() -> tuple[bool, str]:
    """能否转写：返回 (ok, 原因)。未开启 / 依赖缺失时 ok=False，原因用于接口回显。"""
    if not settings.asr_enabled:
        return False, "提取文本未启用（配置 asr_enabled 为关）"
    try:
        import faster_whisper  # noqa: F401
    except Exception:  # noqa: BLE001  未安装/加载失败都视为不可用
        return False, "服务器未安装 faster-whisper 依赖，暂无法提取文本"
    return True, ""


def _get_model():
    """懒加载 + 单例。首次会按 asr_model 从 HF（可经 HF_ENDPOINT 镜像）下载到 asr_model_dir。"""
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel(
                settings.asr_model,
                device="cpu",
                compute_type=settings.asr_compute_type,
                cpu_threads=max(1, settings.asr_cpu_threads),
                download_root=str(settings.asr_model_dir) or None,
            )
    return _model


def transcribe_file(path: str, language: Optional[str] = None) -> str:
    """同步转写（阻塞，供 run_in_executor 调用）。返回纯文本；不可用时抛 RuntimeError。"""
    ok, reason = available()
    if not ok:
        raise RuntimeError(reason)
    lang = (language or settings.asr_language or "").strip() or None
    model = _get_model()
    segments, _info = model.transcribe(
        path,
        language=lang,
        beam_size=max(1, settings.asr_beam_size),
    )
    parts = [seg.text.strip() for seg in segments if seg.text and seg.text.strip()]
    return "".join(parts).strip()
