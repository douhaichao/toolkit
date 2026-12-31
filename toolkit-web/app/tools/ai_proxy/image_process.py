"""产品图处理：万相「通用图像编辑」(wanx2.1-imageedit) 全功能目录 + 入参规整。

对齐官方文档 https://help.aliyun.com/zh/model-studio/wanx-image-edit-api-reference
—— 文档里的 10 种 function 全部支持，每种能用的 parameters 不一样（strength / *_scale /
upscale_factor / is_sketch），不生效的参数一律不下发，避免云侧 InvalidParameter。

与「图像编辑」页(kind=imageedit，按张 0.40 元)的区别：本模块是 kind=imgproc，按次固定价
（价目表 image-process，0.20 元/次），一次固定出 1 张——不给批量，保证单次成本不越过售价。

⚠️ 硬约束（踩过的坑）：prompt 是官方**必填**字段，任何 function 都要带。所以「不需要用户
写指令」的功能（去水印/超分/上色…）在这里给了 default_prompt 兜底，绝不发空 prompt。
前端目录镜像见 web/src/aiCatalog.js 与 toolkit-desktop/src/modelCatalog.js，改这里要同步两处。
"""
from __future__ import annotations

MODEL = "wanx2.1-imageedit"
PATH = "/services/aigc/image2image/image-synthesis"

PROMPT_MAX = 800          # 官方上限：800 字符
N_FIXED = 1               # 本功能固定出 1 张（按次计费口径，见模块 docstring）

# function → 展示名 / 是否要求用户自己写指令 / 是否需要 mask / 指令留空时的兜底 prompt /
#            该 function 生效的 parameters 白名单。
FUNCS: dict[str, dict] = {
    "description_edit": {
        "label": "指令编辑",
        "need_prompt": True,
        "need_mask": False,
        "default_prompt": "按指令修改图片",
        "params": ("strength",),
    },
    "description_edit_with_mask": {
        "label": "局部重绘",
        "need_prompt": True,
        "need_mask": True,
        "default_prompt": "按指令重绘涂白区域",
        "params": (),
    },
    "stylization_all": {
        "label": "全局风格化",
        "need_prompt": True,
        "need_mask": False,
        "default_prompt": "转换为另一种艺术风格",
        "params": ("strength",),
    },
    "stylization_local": {
        "label": "局部风格化",
        "need_prompt": True,
        "need_mask": False,
        "default_prompt": "局部转换为另一种艺术风格",
        "params": (),
    },
    "remove_watermark": {
        "label": "去文字水印",
        "need_prompt": False,
        "need_mask": False,
        "default_prompt": "去除图像中的文字",
        "params": (),
    },
    "expand": {
        "label": "智能扩图",
        "need_prompt": False,
        "need_mask": False,
        "default_prompt": "在原图基础上向外自然延展画面",
        "params": ("top_scale", "bottom_scale", "left_scale", "right_scale"),
    },
    "super_resolution": {
        "label": "图像超分",
        "need_prompt": False,
        "need_mask": False,
        "default_prompt": "图像超分",
        "params": ("upscale_factor",),
    },
    "colorization": {
        "label": "图像上色",
        "need_prompt": False,
        "need_mask": False,
        "default_prompt": "为图像自然上色",
        "params": (),
    },
    "doodle": {
        "label": "线稿生图",
        "need_prompt": True,
        "need_mask": False,
        "default_prompt": "根据线稿生成完整图像",
        "params": ("is_sketch",),
    },
    "control_cartoon_feature": {
        "label": "参考卡通形象生图",
        "need_prompt": True,
        "need_mask": False,
        "default_prompt": "参考该卡通形象生成新画面",
        "params": (),
    },
}

DEFAULT_FUNC = "description_edit"

# parameters 逐项的取值域（官方文档）：(类型, 下限, 上限, 默认值)。
_FLOAT_RANGES = {
    "strength": (0.0, 1.0, 0.5),
    "top_scale": (1.0, 2.0, 1.0),
    "bottom_scale": (1.0, 2.0, 1.0),
    "left_scale": (1.0, 2.0, 1.0),
    "right_scale": (1.0, 2.0, 1.0),
}
_INT_RANGES = {
    "upscale_factor": (1, 4, 1),
}
_BOOLS = ("is_sketch",)


def func_cfg(func: str) -> dict:
    """取 function 配置；未知 function → ValueError（上层转 400）。"""
    cfg = FUNCS.get((func or "").strip())
    if not cfg:
        raise ValueError(f"不支持的图片处理功能：{func or '未选择'}")
    return cfg


def list_functions() -> list[dict]:
    """对外暴露的功能目录（前端下拉/校验用，不含内部兜底文案以外的运营信息）。"""
    return [{"value": k, "label": v["label"], "need_prompt": v["need_prompt"],
             "need_mask": v["need_mask"], "params": list(v["params"])}
            for k, v in FUNCS.items()]


def _clamp_float(v, lo: float, hi: float) -> float | None:
    try:
        return round(min(max(float(v), lo), hi), 3)
    except (TypeError, ValueError):
        return None


def _clamp_int(v, lo: int, hi: int) -> int | None:
    try:
        return min(max(int(v), lo), hi)
    except (TypeError, ValueError):
        return None


def build_payload(raw_input: dict, raw_params: dict) -> tuple[dict, dict]:
    """把客户端入参规整成 DashScope 的 (input, parameters)。

    - function 必须在白名单内；base_image_url 必填；局部重绘必须带 mask_image_url。
    - prompt 空则用该 function 的 default_prompt 兜底（官方必填），并截到 800 字符。
    - parameters 只保留该 function 生效的项并夹紧到官方取值域；n 恒为 1（按次计费）。
    """
    raw_input = raw_input or {}
    raw_params = raw_params or {}

    func = str(raw_input.get("function") or DEFAULT_FUNC).strip()
    cfg = func_cfg(func)

    base = str(raw_input.get("base_image_url") or "").strip()
    if not base:
        raise ValueError("请先上传要处理的图片")

    prompt = str(raw_input.get("prompt") or "").strip()
    if not prompt:
        if cfg["need_prompt"]:
            raise ValueError(f"「{cfg['label']}」需要填写处理指令")
        prompt = cfg["default_prompt"]
    prompt = prompt[:PROMPT_MAX]

    inp = {"function": func, "base_image_url": base, "prompt": prompt}

    mask = str(raw_input.get("mask_image_url") or "").strip()
    if cfg["need_mask"]:
        if not mask:
            raise ValueError(f"「{cfg['label']}」需要上传涂白蒙版图（白色=要改的区域）")
        inp["mask_image_url"] = mask
    elif mask:
        inp["mask_image_url"] = mask   # 云侧对非 mask 类 function 会忽略，透传不影响

    params: dict = {"n": N_FIXED}
    for key in cfg["params"]:
        if key not in raw_params:
            continue
        if key in _FLOAT_RANGES:
            lo, hi, _d = _FLOAT_RANGES[key]
            val = _clamp_float(raw_params[key], lo, hi)
        elif key in _INT_RANGES:
            lo, hi, _d = _INT_RANGES[key]
            val = _clamp_int(raw_params[key], lo, hi)
        elif key in _BOOLS:
            val = bool(raw_params[key])
        else:
            val = None
        if val is not None:
            params[key] = val
    return inp, params
