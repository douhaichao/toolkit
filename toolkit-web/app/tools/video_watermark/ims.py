"""阿里云智能媒体服务 IMS「智能擦除」：提交 + 轮询。

用途：擦除视频里的**硬字幕/文字**与**台标/水印图标**，并按周围画面自然填充。
—— 与万相 VACE 那条路的关键区别（选型结论，别再走回头路）：
   · IMS 按视频时长计费、平台可买资源包（¥20/50 分钟 → 单位成本 ¥0.40/分钟），长视频不用切片；
   · 万相 VACE 单次只能 ≤5 秒，长视频得切片再拼，拼接处会跳变，且必须自备 mask 图。
   · IMS 用**归一化框选区域**（[x, y, w, h]，取值 0~1）指定擦哪块，不需要 mask 图片。

⚠️ 能力边界（产品同学常问，写在这防止反复来回）：
   1. **不能按文字内容指定**要删哪几个字——接口没有任何「传一个字符串、只删这几个字」的参数。
      它是「在你圈定的区域 × 时间段内，自动检测并擦除文字/图标」。要精确控制只能收窄这两个维度。
   2. **不吃 mask 图片**——只认 bbox 坐标。（吃 mask 的是万相 VACE，但它单次 ≤5 秒，已弃用。）
   3. 想「换背景」不在本模块——那是 VideoGreenScreenMatting（绿幕抠像，支持 bgimage 换背景图），
      且要求素材本身是绿幕拍摄。

⚠️ 仅代理模式，无 CYOK：IMS 是平台 AK/SK 签名的 POP 接口，且额度来自平台采购的资源包，
   没法让用户拿自己的 Key 跑（用户自己的账号也没有我们的资源包）。前端不要出现任何 Key 输入。

对齐 viapi.py 的三条原则：
- 懒加载：官方 SDK（alibabacloud_ice20201109）只在真正调用时 import；未装/未配时 available()
  给出原因，接口据此返回「未启用」，不影响应用启动；
- 独立小执行器：提交 + 轮询是阻塞网络 I/O，放 max_workers=2 的线程池；
- 用「平台」AK/SK 建 Client（与 OSS 同一主账号）。

✅ 已按 SDK v6.20.0 源码核对的部分（不再是猜的）：
   · 请求字段是 `input` / `output`（模型对象 SubmitIProductionJobRequestInput/Output，Type=OSS + Media=oss://…），
     **不是** input_config / output_config，也不是 JSON 串——早期写错会直接 TypeError；
   · `job_params` 才是 JSON 串；
   · QueryIProductionJob 响应体**扁平**（没有 job 这层），产物在 output_urls / output.media / result。

⚠️ 仍需真机核对的适配点（文档：
   https://help.aliyun.com/zh/ims/user-guide/intelligent-erasure
   https://help.aliyun.com/zh/ims/developer-reference/api-ice-2020-11-09-submitiproductionjob ）：
- FunctionName：去字幕 VideoDetext、去图标 VideoDelogo（部分文档写作 VideoDesubtitle，
  故 _function_name 做了别名兜底，实测哪个通就固定哪个）；
- 区域参数名两种擦除**不同**：VideoDetext 用 `LimitRegion`、VideoDelogo 用 `Boxes` + `LogoModel`；
  均为归一化 [xmin, ymin, width, height]，可多组；不传时官方默认检测画面**下方 30%**；
- `Time`：[起始秒, 结束秒]，只擦这段时间；不传=整片；
- 轮询接口 QueryIProductionJob，终态字面量 Success/Fail（大小写与前缀均做了宽松匹配）；
- 结果路径：Job.Output.MediaURL / OutputFile 之类，_extract_output_url 做了多路径兜底。
"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from app.core import settings_store as store
from app.core.config import settings

log = logging.getLogger("video_watermark")

EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="wmerase")

# ── IMS 智能生产功能注册表 ────────────────────────────────────────────────
# 同一个 SubmitIProductionJob 接口按 FunctionName 分发出十几种能力，这里登记我们上线的部分。
# 字段：fn=官方 FunctionName（元组=有别名，取第一个，可被后台 ims_fn_{kind} 覆盖）
#       label=展示名 · cat=计价类别(video 1元/分钟 · audio 0.5元/分钟)
#       out=产物类型(video/audio/image/text) · region=是否支持框选 · extra=额外参数说明
FUNCTIONS: dict[str, dict] = {
    # —— 擦除（视频去水印页在用） ——
    "text":     {"fn": ("VideoDetext", "VideoDesubtitle"), "label": "去字幕 / 文字", "cat": "video",
                 "out": "video", "region": True},
    "logo":     {"fn": ("VideoDelogo",), "label": "去图标 / 水印", "cat": "video",
                 "out": "video", "region": True},
    # —— 视频工具箱 ——
    "h2v":      {"fn": ("VideoH2V",), "label": "横屏转竖屏", "cat": "video", "out": "video",
                 "desc": "横屏素材智能转竖屏，自动跟随主体裁切，发抖音/小红书用"},
    "caption":  {"fn": ("CaptionExtraction",), "label": "字幕提取（SRT）", "cat": "video", "out": "text",
                 "desc": "把烧在画面里的硬字幕 OCR 成 SRT 字幕文件（与语音识别的「视频转文本」互补）"},
    "cover":    {"fn": ("Cover",), "label": "智能封面", "cat": "video", "out": "image",
                 "desc": "自动挑选最佳封面帧，可出静态图或 GIF 动图封面"},
    "matting":  {"fn": ("VideoGreenScreenMatting",), "label": "绿幕抠像 / 换背景", "cat": "video", "out": "video",
                 "desc": "⚠️ 仅适用于绿幕拍摄的素材；可上传一张背景图替换绿幕"},
    "beauty":   {"fn": ("FaceBeauty",), "label": "视频美颜", "cat": "video", "out": "video",
                 "desc": "美白 / 磨皮 / 瘦脸，强度可调"},
    "clip":     {"fn": ("VideoClip",), "label": "视频摘要", "cat": "video", "out": "video",
                 "desc": "长视频自动剪成短片摘要"},
    # —— 音频（半价） ——
    "demix":    {"fn": ("MusicDemix",), "label": "声伴分离", "cat": "audio", "out": "audio",
                 "desc": "把人声和伴奏分成两轨，二创、翻唱、去原声都用得上"},
    "denoise":  {"fn": ("SpeechDenoise",), "label": "语音降噪", "cat": "audio", "out": "audio",
                 "desc": "去掉口播里的环境噪音；官方要求 WAV、16k 或 48k 采样率"},
}

# 擦除页只用这两个；其余归「视频工具箱」
ERASE_KINDS = ("text", "logo")
MODE_LABEL = {k: v["label"] for k, v in FUNCTIONS.items()}


def kind_cat(kind: str) -> str:
    return (FUNCTIONS.get(kind) or {}).get("cat", "video")


def list_toolbox() -> list[dict]:
    """「视频工具箱」对外的功能目录（不含两种擦除——那有专门的去水印页）。"""
    return [{"key": k, "label": v["label"], "cat": v["cat"], "out": v["out"],
             "desc": v.get("desc", "")}
            for k, v in FUNCTIONS.items() if k not in ERASE_KINDS]

POLL_INTERVAL = 5.0
POLL_TIMEOUT = 30 * 60      # 长视频擦除较慢，给 30 分钟


def _region() -> str:
    return store.get_str("ims_region", "cn-shanghai").strip() or "cn-shanghai"


# 功能不可用时给终端用户看的统一话术：不暴露服务端内部状态，也不让用户去做他做不了的事。
# （客户端是打包分发给用户的，用户既没有服务器、也不该知道我们缺哪个包。）
USER_UNAVAILABLE_MSG = "该功能暂时不可用，我们正在处理，请稍后再试"


def availability() -> tuple[bool, str, str]:
    """能否调用：返回 (ok, 用户可见文案, 管理员排查详情)。

    分两套文案是有意为之：
      - 用户看到的永远是一句「暂时不可用」，不含 pip / AccessKey / 服务器 等内部信息；
      - 管理员（后台、/quota 带 admin 身份时）才拿得到具体到可直接照做的排查步骤。
    """
    if not store.get_bool("video_watermark_enabled", True):
        return False, USER_UNAVAILABLE_MSG, \
            "功能开关未开启：后台『系统设置 → 视频去水印』打开（去水印与视频工具箱共用此开关）"
    if not (store.get_str("oss_access_key_id", "").strip()
            and store.get_str("oss_access_key_secret", "").strip()):
        return False, USER_UNAVAILABLE_MSG, \
            "平台阿里云 AccessKey 未配置：后台『系统设置 → 应用分发』填写 oss_access_key_id / secret"
    try:
        import alibabacloud_ice20201109  # noqa: F401
    except ImportError:
        return False, USER_UNAVAILABLE_MSG, \
            ("服务端未安装 IMS SDK。在部署后端的机器上执行："
             "pip install -r requirements.txt（或 pip install alibabacloud_ice20201109）后重启服务。"
             "⚠️ 这是服务端依赖，不能也不需要打包进桌面客户端——IMS 是阿里云 POP 接口，"
             "必须用平台 AK/SK 签名，密钥绝不能下发到用户机器。")
    except Exception as e:  # noqa: BLE001  装了但导入炸了（版本冲突/依赖缺失），别误报成「未安装」
        return False, USER_UNAVAILABLE_MSG, \
            f"IMS SDK 已安装但导入失败（{type(e).__name__}: {e}）：多为依赖版本冲突，" \
            f"在服务端重装 alibabacloud_ice20201109 及其依赖后重启服务"
    return True, "", ""


def available() -> tuple[bool, str]:
    """兼容旧签名：返回 (ok, 用户可见文案)。需要排查详情时用 availability()。"""
    ok, user_msg, _admin = availability()
    return ok, user_msg


def _client():
    """用「平台」AK/SK 建 IMS(ICE) 客户端。"""
    from alibabacloud_ice20201109.client import Client
    from alibabacloud_tea_openapi import models as open_api_models

    cfg = open_api_models.Config(
        access_key_id=store.get_str("oss_access_key_id", "").strip(),
        access_key_secret=store.get_str("oss_access_key_secret", "").strip())
    cfg.endpoint = f"ice.{_region()}.aliyuncs.com"
    return Client(cfg)


def _function_name(kind: str) -> str:
    """kind → 官方 FunctionName。后台可用 ims_fn_{kind} 覆盖（联调切别名不用改代码）。"""
    override = store.get_str(f"ims_fn_{kind}", "").strip()
    if override:
        return override
    spec = FUNCTIONS.get(kind) or FUNCTIONS["text"]
    return spec["fn"][0]


def _extract_output_url(body: object) -> str:
    """从 QueryIProductionJob 的响应体里取产物地址。

    按 SDK v6.20 实测的字段优先级取（响应体是扁平的，没有 job 这一层）：
      1. output_urls[0]   —— 产物文件 URL 数组，最直接
      2. output.media     —— 我们提交时指定的 oss:// 路径（Type=OSS 时回显在这）
      3. output_files[0]  —— 产物文件路径数组
      4. result           —— 算法输出 JSON 串，结构随 FunctionName 变（字幕提取等取这里）
    """
    for attr in ("output_urls", "output_files"):
        arr = getattr(body, attr, None)
        if isinstance(arr, list) and arr and isinstance(arr[0], str) and arr[0].strip():
            return arr[0].strip()
    out = getattr(body, "output", None)
    for name in ("output_url", "media"):
        v = getattr(out, name, None) if out is not None else None
        if isinstance(v, str) and v.strip():
            return v.strip()
    raw = getattr(body, "result", None)
    if isinstance(raw, str) and raw.strip():
        try:
            d = json.loads(raw)
            if isinstance(d, dict):
                for k in ("MediaURL", "MediaUrl", "OutputFile", "Url", "URL", "FileUrl"):
                    if isinstance(d.get(k), str) and d[k].strip():
                        return d[k].strip()
        except (TypeError, ValueError):
            pass
    return ""


def erase(input_oss_url: str, output_oss_url: str, mode: str,
          regions: Optional[list] = None, time_range: Optional[list] = None,
          extra: Optional[dict] = None, *, on_stage=None) -> str:
    """同步执行智能擦除（阻塞，供 run_in_executor 调用）：提交 → 轮询 → 返回成片地址。

    input_oss_url / output_oss_url 用 oss:// 形式（同地域同主账号，IMS 直接读写，不必公网可达）。
    regions 为归一化框选 [[x, y, w, h], …]（0~1）；为空则用官方默认检测区（画面下方 30%）。
    time_range 为 [起始秒, 结束秒]；为空则整片处理。

    ⚠️ 本接口**无法按文字内容指定**要删哪几个字——它只能在「区域 × 时间段」框定的范围内
       自动检测并擦除文字/图标。要精确控制删什么，只能靠收窄这两个维度。
    失败 / 超时抛 RuntimeError（信息用于任务 error 回显）。
    """
    import time as _t

    ok, reason = available()
    if not ok:
        raise RuntimeError(reason)
    from alibabacloud_ice20201109 import models as ice

    client = _client()
    fn = _function_name(mode)

    # ⚠️ 各功能的参数名不通用，按 kind 分发（踩过：给 delogo 传 LimitRegion 会被忽略，
    #    表现为「框了也没按框擦」——它要的是 Boxes）。
    params: dict = dict(extra or {})
    boxes = [[round(float(v), 4) for v in r[:4]] for r in (regions or []) if len(r) >= 4]
    if mode == "logo":
        if boxes:
            params["Boxes"] = boxes
        params.setdefault("LogoModel",
                          store.get_str("ims_logo_model", "internet").strip() or "internet")
    elif mode == "text":
        if boxes:
            params["LimitRegion"] = boxes
    # Time：只处理某个时间段（秒）。官方为 [start, end]；不传=全片。
    if time_range and len(time_range) >= 2:
        params["Time"] = [round(float(time_range[0]), 2), round(float(time_range[1]), 2)]

    if on_stage:
        on_stage("erasing")
    try:
        # ⚠️ 字段名与类型都以 SDK 为准（v6.20 实测）：
        #    · 是 input / output，**不是** input_config / output_config；
        #    · 二者是模型对象 SubmitIProductionJobRequestInput/Output，**不是 JSON 串**；
        #    · job_params 才是 JSON 串。
        resp = client.submit_iproduction_job(ice.SubmitIProductionJobRequest(
            function_name=fn,
            input=ice.SubmitIProductionJobRequestInput(type="OSS", media=input_oss_url),
            output=ice.SubmitIProductionJobRequestOutput(type="OSS", media=output_oss_url),
            job_params=json.dumps(params, ensure_ascii=False) if params else None,
        ))
        job_id = getattr(resp.body, "job_id", "") or ""
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"擦除任务提交失败：{str(e)[:200]}") from e
    if not job_id:
        raise RuntimeError("擦除任务提交失败：未返回 JobId")

    deadline = _t.monotonic() + POLL_TIMEOUT
    while True:
        if _t.monotonic() > deadline:
            raise RuntimeError(f"擦除超时（>{POLL_TIMEOUT // 60} 分钟），请稍后重试或换更短的视频")
        _t.sleep(POLL_INTERVAL)
        try:
            r = client.query_iproduction_job(ice.QueryIProductionJobRequest(job_id=job_id))
            job = r.body          # 实测：响应体是扁平的，status/output/result 都在这一层
        except Exception:  # noqa: BLE001  单次抖动不判死，下轮重查
            continue
        status = str(getattr(job, "status", "") or getattr(job, "state", "") or "").upper()
        if status.startswith("FAIL") or status in ("ERROR", "CANCELLED", "CANCELED"):
            msg = (getattr(job, "message", "") or getattr(job, "job_result", "") or status)
            raise RuntimeError(f"擦除失败：{str(msg)[:200]}")
        if status.startswith("SUCCESS") or status == "FINISHED":
            url = _extract_output_url(job)
            if not url:
                # 输出就是我们指定的 output_oss_url，取不到回执时按约定路径兜底
                return output_oss_url
            return url
        # Queuing / Processing / Analysing → 继续轮询
