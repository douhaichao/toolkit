"""代理模式价目表：官方 Key 代理调用的对用户售价（含平台毛利，不是阿里云成本价）。

单一数据源：DEFAULT_PRICES 是兜底价；后台『系统设置 → AI 能力』的 proxy_price_json
（JSON：{"model_id": 单价, ...}）可逐模型覆盖售价，改价即时生效、无需发版。
只有进了价目表的模型才允许走代理模式——报不出价就不能扣钱（自定义 model id 一律拒绝）。
"""
from __future__ import annotations

import json
import math

from app.core import settings_store as store


def yuan_ceil(v: float) -> float:
    """金额向上取整到分：计费约定「可以多扣、不能少扣」，所有对用户报价/结算一律用它。"""
    return math.ceil(float(v) * 100 - 1e-9) / 100

# 兜底售价（元）：视频按秒、图按张、chat 按千 tokens（输入+输出合计打包价）。
# cost = 成本底线（阿里云官网价的偏保守估计，元/单位）——后台改价不允许低于它、
# 读取时也会钳到它之上（双保险），从机制上保证「平台中转绝不搭钱」。
# ⚠️ cost 只能在此代码里改（有意不开放后台），调它前先核对阿里云最新刊例价。
DEFAULT_PRICES = {
    # Wan3 Beijing original list prices, verified 2026-09-18 (no promotional discount).
    # Both input video and output video seconds are charged at the output resolution.
    "wan3.0-video-480P": {"group": "数字人合成", "label": "万相 3.0 · 480P", "unit": "秒", "price": 0.60, "cost": 0.30},
    "wan3.0-video-720P": {"group": "数字人合成", "label": "万相 3.0 · 720P", "unit": "秒", "price": 1.20, "cost": 0.60},
    "wan3.0-video-1080P": {"group": "数字人合成", "label": "万相 3.0 · 1080P", "unit": "秒", "price": 2.40, "cost": 1.20},
    # Cloud video input: shared flat input+output token retail tariff; no per-feature setting.
    "qwen3-vl-flash": {"group": "视频理解", "label": "轻量视频理解", "unit": "千tokens", "price": 0.006, "cost": 0.006},
    # Video insights OCR token tariff; operator may override using proxy_price_json.
    "qwen-vl-ocr": {"group": "视频理解", "label": "字幕证据 OCR", "unit": "千tokens", "price": 0.030, "cost": 0.020},
    # 万相 文生视频 / 图生视频（元/秒）。secs=模型固定输出时长（万相2.x 固定 5 秒、不支持自定义时长）。
    "wanx2.1-t2v-turbo": {"group": "文生视频", "label": "万相 turbo（主力）", "unit": "秒", "price": 0.50, "cost": 0.24, "secs": 5},
    "wanx2.1-t2v-plus":  {"group": "文生视频", "label": "万相 plus（旗舰）", "unit": "秒", "price": 1.20, "cost": 0.70, "secs": 5},
    "wanx2.1-i2v-turbo": {"group": "图生视频", "label": "万相 turbo（主力）", "unit": "秒", "price": 0.50, "cost": 0.24, "secs": 5},
    "wanx2.1-i2v-plus":  {"group": "图生视频", "label": "万相 plus（旗舰）", "unit": "秒", "price": 1.20, "cost": 0.70, "secs": 5},
    # 万相 文生图 / 图片编辑（元/张）
    "wanx2.1-t2i-turbo": {"group": "AI 图像生成", "label": "万相 turbo（主力）", "unit": "张", "price": 0.30, "cost": 0.14},
    "wanx2.1-t2i-plus":  {"group": "AI 图像生成", "label": "万相 plus（旗舰）", "unit": "张", "price": 0.50, "cost": 0.20},
    "wanx2.1-imageedit": {"group": "AI 图片编辑", "label": "万相图像编辑", "unit": "张", "price": 0.40, "cost": 0.14},
    # 产品图处理（同一个云侧模型 wanx2.1-imageedit，另一种售卖口径）：按次固定价、一次固定出 1 张，
    # 故 cost 就是单张成本——售价 0.20 高于底线 0.14，多出 1 张也不会倒贴（见 image_process.N_FIXED）。
    "image-process": {"group": "产品图处理", "label": "产品图处理（每次）", "unit": "次", "price": 0.20, "cost": 0.14},
    # 通义千问 chat（元/千 tokens；标题话题等文案类。cost 为输入+输出的偏保守打包估计）
    "qwen-turbo": {"group": "AI 文案", "label": "通义千问 turbo（初级）", "unit": "千tokens", "price": 0.010, "cost": 0.006},
    "qwen-plus":  {"group": "AI 文案", "label": "通义千问 plus（中级）", "unit": "千tokens", "price": 0.020, "cost": 0.012},
    "qwen-max":   {"group": "AI 文案", "label": "通义千问 max（高级）", "unit": "千tokens", "price": 0.060, "cost": 0.040},
    # 视频转文本（DashScope 录音文件识别 fun-asr/paraformer，按识别音频时长）：元/小时
    #   官网约 ¥0.288/小时；cost 取 ¥0.30 保守。按次预扣 ASR_HOLD、结算按实际时长（见下）。
    "asr-transcribe": {"group": "视频转文本", "label": "视频转文本 · 语音识别", "unit": "小时", "price": 0.60, "cost": 0.30},
    # 视频反推提示词（qwen-vl 多模态看视频反推，按 token；含视频帧 token，用量偏大）：元/千 tokens
    "qwen-vl-max":  {"group": "视频反推提示词", "label": "qwen-vl-max（旗舰·最准）", "unit": "千tokens", "price": 0.030, "cost": 0.020},
    "qwen-vl-plus": {"group": "视频反推提示词", "label": "qwen-vl-plus（主力·更省）", "unit": "千tokens", "price": 0.012, "cost": 0.008},
    # 数字人合成三步（CosyVoice 复刻 + 配音、videoretalk 对口型）：
    "voice-enroll":   {"group": "数字人合成", "label": "声音复刻（每个音色首次）", "unit": "次",   "price": 2.0,  "cost": 1.0},
    "tts-synthesize": {"group": "数字人合成", "label": "配音 · TTS",              "unit": "万字", "price": 4.0,  "cost": 2.0},
    # 系统音色配音（Qwen-TTS 预置发音人，无需复刻）。云侧按 token 计费，这里换算成与
    # CosyVoice 相同的「元/万字」口径，用户端价格与账单名目不必多一套。
    # 换算依据（2026-08-03 实测 + 官方价目双向印证）：
    #   实测用量：35 字 → 31 input + 336 output tokens，即约 1 input + 10 output / 汉字；
    #   官方价（alibabacloud.com/help/zh/model-studio/model-pricing）：
    #     input $0.23/M token、output $1.434/M token
    #     → 万字 ≈ 0.01×0.23 + 0.1×1.434 = $0.1457 ≈ ¥1.05
    #   另一独立来源（qianwen-speech-pricing）：约 0.1 元/千字符 = ¥1.0/万字，两者吻合。
    # cost 取 1.5 而不是 1.05：留 50% 安全垫，挡住汇率波动与国内外价目差异。
    # ⚠ 阿里云调价后请重核此值——这是「代理中转绝不搭钱」那条底线的一部分。
    "qwen-tts":       {"group": "数字人合成", "label": "配音 · 系统音色",          "unit": "万字", "price": 4.0,  "cost": 1.5},
    "videoretalk":    {"group": "数字人合成", "label": "对口型合成",              "unit": "秒",   "price": 0.80, "cost": 0.50},
    # 视频超清（SuperResolveVideo 720P→1440P，按视频时长）：元/秒。⚠️ cost 请按阿里云 videoenhan 刊例价核对。
    "video-upscale":  {"group": "视频超清", "label": "视频超清 720P→1440P",       "unit": "秒",   "price": 0.10, "cost": 0.05},
    # 视频去水印（阿里云 IMS 智能擦除，按视频时长）：元/分钟。
    # cost 依据：¥20 体验包 = 50 分钟 → ¥0.40/分钟。换成企业订阅（¥1500 档）后单位成本会更低，
    # 届时可下调本 cost；但**不要**调到低于届时的真实单位成本。
    # ⚠️ 仅代理模式：IMS 是平台 AK/SK 签名的 POP 接口，没有 CYOK 通道（见 video_watermark/ims.py）。
    "video-watermark": {"group": "视频去水印", "label": "视频去水印 · 智能擦除",  "unit": "分钟", "price": 1.00, "cost": 0.40},
    # IMS 智能生产的其余能力（横屏转竖屏/字幕提取/封面/抠像/美颜/摘要）同 video 档；
    # 音频类（声伴分离/降噪）云侧成本明显更低，单独半价档。
    "media-audio":     {"group": "视频去水印", "label": "音频处理 · 声伴分离/降噪", "unit": "分钟", "price": 0.50, "cost": 0.20},
    # 云渲染（剪辑器成片导出，按成片时长）：元/分钟。成本 = 服务器 CPU 时间 + OSS 流量，
    # 不是外采云服务，故 cost 取偏保守的自估：一分钟成片约需 0.5~1 分钟 CPU 编码。
    # **桌面本机渲染零平台成本**，这也是引导用户用桌面端出片的原因（design §8）。
    "cloud-render":    {"group": "云渲染", "label": "云端成片导出",              "unit": "分钟", "price": 0.60, "cost": 0.20},
}

TTS_MIN = 0.05         # 配音每次最低收费（护住极短文案）
RETALK_MIN = 0.50      # 对口型每次最低收费
UPSCALE_MIN = 0.50     # 视频超清每次最低收费

# 视频转文本预扣与结算（按识别时长，不搭钱）：
ASR_MODEL = "asr-transcribe"     # 价目表里 ASR 的固定 key（实际模型 fun-asr 等由后端选）
ASR_HOLD = 0.30                  # 每次预扣（覆盖约 30 分钟音频；多退少补）
ASR_MIN = 0.10                   # 每次最低收费（护住极短视频的固定成本）

# 视频反推预扣：qwen-vl 含视频帧，token 量比纯文案大，故用更大的预扣估算。
VL_HOLD_KTOKENS = 20.0
VL_MIN_HOLD = 0.10
# 看图写文案预扣：单张图的 token 量远小于整段视频，用更小的估算（仍按实际 tokens 多退少补），
# 免得为一段几百字的产品文案先冻住 ¥0.6。
VL_IMAGE_HOLD_KTOKENS = 4.0

# 各调用类型（kind）→ DashScope 路径 / 允许的 input 字段 / 账单展示名 / 模型 id 必须包含的家族串。
KINDS = {
    "wan3": {
        "label": "万相 3.0 数字人成片", "path": "/services/aigc/video-generation/video-synthesis",
        "input_keys": {"prompt", "media"}, "family": "wan3.0-video",
    },
    "t2v": {
        "label": "文生视频",
        "path": "/services/aigc/video-generation/video-synthesis",
        "input_keys": {"prompt", "negative_prompt"},
        "family": "t2v",
    },
    "i2v": {
        "label": "图生视频",
        "path": "/services/aigc/video-generation/video-synthesis",
        "input_keys": {"img_url", "prompt"},
        "family": "i2v",
    },
    "video_extend": {
        "label": "AI 视频延长",
        "path": "/services/aigc/video-generation/video-synthesis",
        "input_keys": {"video_url", "prompt"},
        "family": "t2v",   # 延长沿用视频合成通道与 t2v 计价
    },
    "t2i": {
        "label": "AI 图像生成",
        "path": "/services/aigc/text2image/image-synthesis",
        "input_keys": {"prompt", "negative_prompt"},
        "family": "t2i",
    },
    "imageedit": {
        "label": "AI 图片编辑",
        "path": "/services/aigc/image2image/image-synthesis",
        "input_keys": {"function", "base_image_url", "prompt", "mask_image_url"},
        "family": "imageedit",
    },
    "imgproc": {
        "label": "产品图处理",
        "path": "/services/aigc/image2image/image-synthesis",
        "input_keys": {"function", "base_image_url", "prompt", "mask_image_url"},
        "family": "imageedit",
        # 按次计价：报价查 price_key 这一项（unit=次），而不是按 model 查按张价。
        # 入参规整（10 种 function 的白名单参数、prompt 兜底、n 固定 1）见 image_process.build_payload。
        "price_key": "image-process",
    },
}

# chat 预扣（hold）按「最多 N 千 tokens」估：结算按实际 usage 多退少补。
CHAT_HOLD_KTOKENS = 8.0
CHAT_MIN_HOLD = 0.05   # 预扣下限（元），避免 0 元 hold 形同虚设


def price_table() -> dict:
    """兜底价 + 后台 proxy_price_json 覆盖（只认数字、只覆盖已知模型的价，不新增未知模型）。

    成本底线钳制：任何来源的售价都不低于 cost——即便库里存了历史低价（如手改 JSON），
    读取时也拉回成本线，保证代理中转不搭钱。
    """
    table = {k: dict(v) for k, v in DEFAULT_PRICES.items()}
    raw = store.get_str("proxy_price_json", "")
    if raw.strip():
        try:
            override = json.loads(raw)
            for k, v in (override or {}).items():
                if k in table and isinstance(v, (int, float)) and v >= 0:
                    table[k]["price"] = round(float(v), 4)
        except Exception:  # noqa: BLE001  配错 JSON 不致瘫：忽略覆盖，走兜底价
            pass
    for k, v in table.items():
        v["price"] = max(v["price"], v.get("cost", 0.0))
    return table


def public_price_table() -> dict:
    """对普通用户暴露的价目（/api/proxy/status 用）：只含 unit/price(/secs)，不泄露成本与分组等运营信息。"""
    out = {}
    for k, v in price_table().items():
        item = {"unit": v["unit"], "price": v["price"]}
        if "secs" in v:
            item["secs"] = v["secs"]   # 视频固定时长，供前端展示与估价
        out[k] = item
    return out


def model_price(model: str) -> dict | None:
    return price_table().get((model or "").strip())


def estimate_gen(kind: str, model: str, parameters: dict) -> tuple[float, str]:
    """生成类报价：返回 (金额, 账单标题)。模型不在价目表 → ValueError（上层转 400）。"""
    if kind == "wan3":
        from . import wan3
        if model != wan3.MODEL:
            raise ValueError("Wan 3.0 仅支持 wan3.0-video")
        params = wan3.clean_parameters(parameters)
        p = model_price(wan3.price_key(params["resolution"]))
        if not p:
            raise ValueError("Wan 3.0 价目表缺失")
        seconds = wan3.hold_seconds(params, has_video=parameters.get("has_reference_video") is True)
        return yuan_ceil(p["price"] * seconds), f"万相 3.0 · {params['resolution']} · {params['duration']}秒"
    k = KINDS.get(kind)
    if not k:
        raise ValueError(f"未知调用类型：{kind}")
    # price_key：同一云侧模型按另一口径挂价（如产品图处理按次），缺省则按 model 查价目表。
    p = model_price(k.get("price_key") or model)
    if not p or (k["family"] not in model):
        raise ValueError(f"代理模式暂不支持该模型（{model or '未填写'}），请在价目表内选择，或切换为自己的 Key")
    if p["unit"] == "次":
        return yuan_ceil(p["price"]), k["label"]
    if p["unit"] == "秒":
        # 万相2.x 视频固定输出时长、不支持自定义 duration，按模型固定 secs 计费（忽略前端传值）。
        secs = int(p.get("secs", 5))
        return yuan_ceil(p["price"] * secs), f"{k['label']} · {secs}秒"
    if p["unit"] == "张":
        n = int(parameters.get("n") or 1)
        n = min(max(n, 1), 4)
        return yuan_ceil(p["price"] * n), f"{k['label']} · {n}张"
    raise ValueError("该模型不适用于生成类调用")


def estimate_chat_hold(model: str) -> tuple[float, float]:
    """文案 chat 预扣：返回 (hold金额, 每千tokens单价)。仅限 qwen 文本模型（排除 qwen-vl）。"""
    p = model_price(model)
    if not p or p["unit"] != "千tokens" or "vl" in (model or ""):
        raise ValueError(f"代理模式暂不支持该模型（{model or '未填写'}），请选择 qwen 文案系列，或切换为自己的 Key")
    hold = max(yuan_ceil(p["price"] * CHAT_HOLD_KTOKENS), CHAT_MIN_HOLD)
    return hold, p["price"]


def estimate_asr() -> tuple[float, float, float]:
    """视频转文本预扣：返回 (hold, 每小时售价, 最低收费)。"""
    p = price_table()[ASR_MODEL]
    return ASR_HOLD, p["price"], ASR_MIN


def settle_asr_cost(price_per_hour: float, duration_seconds: float) -> float:
    """按实际识别时长结算：向上取整到分、不低于最低收费。可能高于预扣（少补），保证不搭钱。"""
    by_time = yuan_ceil(price_per_hour * max(0.0, duration_seconds) / 3600.0)
    return max(by_time, ASR_MIN)


def estimate_vl_hold(model: str, *, ktokens: float = VL_HOLD_KTOKENS) -> tuple[float, float]:
    """视觉模型预扣：返回 (hold金额, 每千tokens单价)。仅限 qwen-vl 系列。

    ktokens 为预扣估算量：视频反推用 VL_HOLD_KTOKENS，看图写文案用 VL_IMAGE_HOLD_KTOKENS。
    两者都按实际 usage 结算（多退少补），这里只影响冻住多少。
    """
    p = model_price(model)
    if not p or p["unit"] != "千tokens" or "vl" not in (model or ""):
        raise ValueError(f"代理模式暂不支持该视觉模型（{model or '未填写'}），请选择 qwen-vl 系列，或切换为自己的 Key")
    hold = max(yuan_ceil(p["price"] * ktokens), VL_MIN_HOLD)
    return hold, p["price"]


# ---- 数字人合成三步的报价（复刻按次 / 配音按字 / 对口型按秒） ----

def estimate_enroll() -> float:
    """声音复刻：每个音色首次复刻的固定收费。"""
    return price_table()["voice-enroll"]["price"]


TTS_PRICE_KEY = {
    # 合成端模型 → 价目表条目。两条链路同一个「元/万字」口径，账单口径统一。
    "cosyvoice-v3.5-flash": "tts-synthesize",   # 用户自己复刻的音色
    "qwen-tts": "qwen-tts",                     # 系统音色（预置发音人）
    "qwen-tts-latest": "qwen-tts",
}


def tts_price_key(model: str) -> str:
    """配音模型 → 价目表 key。未知模型一律回落到 CosyVoice 那档（更贵，不会少收）。"""
    return TTS_PRICE_KEY.get((model or "").strip(), "tts-synthesize")


def estimate_tts(chars: int, model: str = "") -> float:
    """配音：按字符数计（元/万字），向上取整到分、不低于最低收费。

    model 决定走哪档价：系统音色（qwen-tts）与自有复刻音色（cosyvoice）云侧成本不同，
    但对用户是同一个售价，只有 cost 底线不一样。不传 model 等同 cosyvoice（旧调用兼容）。
    """
    p = price_table()[tts_price_key(model)]
    return max(yuan_ceil(p["price"] * max(0, int(chars)) / 10000.0), TTS_MIN)


def estimate_retalk(seconds: float) -> float:
    """对口型：按输出时长（秒）计，向上取整到分、不低于最低收费。"""
    p = price_table()["videoretalk"]
    return max(yuan_ceil(p["price"] * max(0.0, float(seconds))), RETALK_MIN)


def estimate_media(seconds: float, cat: str = "video") -> tuple[float, float, int]:
    """IMS 媒体处理计费：按时长向上取整到分钟，不足 1 分钟按 1 分钟。

    cat=video → 价目 video-watermark（1 元/分钟）；cat=audio → media-audio（0.5 元/分钟）。
    返回 (金额, 每分钟单价, 计费分钟数)。
    """
    key = "media-audio" if cat == "audio" else "video-watermark"
    p = price_table()[key]
    minutes = max(1, math.ceil(max(0.0, float(seconds)) / 60.0 - 1e-9))
    return yuan_ceil(p["price"] * minutes), p["price"], minutes


def estimate_render(seconds: float) -> tuple[float, float, int]:
    """云渲染计费：按成片时长向上取整到分钟，不足 1 分钟按 1 分钟。

    返回 (金额, 每分钟单价, 计费分钟数)。桌面本机渲染不走这里（不计费）。
    """
    p = price_table()["cloud-render"]
    minutes = max(1, math.ceil(max(0.0, float(seconds)) / 60.0 - 1e-9))
    return yuan_ceil(p["price"] * minutes), p["price"], minutes


def estimate_watermark(seconds: float) -> tuple[float, float, int]:
    """视频去水印：按时长**向上取整到分钟**计费，不足 1 分钟按 1 分钟。

    返回 (金额, 每分钟单价, 计费分钟数)。与「1 元/分钟」的对外口径一致，
    且遵循计费约定「可以多扣、不能少扣」——29 秒算 1 分钟、61 秒算 2 分钟。
    """
    p = price_table()["video-watermark"]
    minutes = max(1, math.ceil(max(0.0, float(seconds)) / 60.0 - 1e-9))
    return yuan_ceil(p["price"] * minutes), p["price"], minutes


def estimate_upscale(seconds: float) -> tuple[float, float]:
    """视频超清：按视频时长（秒）计，返回 (金额, 每秒单价)。向上取整到分、不低于最低收费。"""
    p = price_table()["video-upscale"]
    return max(yuan_ceil(p["price"] * max(0.0, float(seconds))), UPSCALE_MIN), p["price"]
