"""插图卡片：按版式把附件图做成带透明通道的 PNG，并算出它在 EDL 里的落点（design §5）。

圆角、投影、模糊铺底都在这里一次性烤进图片——渲染器只管叠加，不懂版式。
三种版式都只叠在人物画面之上，不缩放、不裁切视频轨。
"""
from __future__ import annotations

import io

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

LAYOUTS = ("pip_top", "split", "fullscreen")
PIP_TOP, PIP_BOTTOM, PIP_WIDTH = 0.06, 0.40, 0.88   # 顶部卡片：画面上方 6%~40%，宽 88%
SPLIT_HEIGHT = 0.5                                   # 上半屏通栏：高 50%


def _rounded(img: Image.Image, radius: int) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=radius, fill=255)
    out = img.copy()
    out.putalpha(mask)
    return out


def _backdrop(src: Image.Image, w: int, h: int) -> Image.Image:
    """模糊放大铺底：留白处用这张图自己的虚化版本填，比纯色块自然。"""
    bg = ImageOps.fit(src.convert("RGB"), (w, h))
    bg = bg.filter(ImageFilter.GaussianBlur(max(8, w // 30)))
    return ImageEnhance.Brightness(bg).enhance(0.55).convert("RGBA")


def _scale_for(width: int, canvas_w: int) -> float:
    # 渲染器按 int(canvas_w * scale) 缩放贴纸宽度；+0.5 抵消浮点误差，保证正好等于卡片宽
    return round((width + 0.5) / canvas_w, 6)


def render(src: Image.Image, layout: str, canvas_w: int, canvas_h: int) -> tuple[bytes, dict]:
    """返回 (PNG 字节, EDL transform)。"""
    if layout not in LAYOUTS:
        raise ValueError(f"不支持的版式：{layout}")
    src = ImageOps.exif_transpose(src).convert("RGBA")
    unit = canvas_w / 1080
    if layout == "pip_top":
        box_w, box_h = round(canvas_w * PIP_WIDTH), round(canvas_h * (PIP_BOTTOM - PIP_TOP))
        img = _rounded(ImageOps.contain(src, (box_w, box_h)), max(6, round(28 * unit)))
        pad = max(8, round(24 * unit))
        card = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
        shadow = Image.new("L", card.size, 0)
        ImageDraw.Draw(shadow).rounded_rectangle(
            (pad, pad + pad // 3, pad + img.width, pad + pad // 3 + img.height), radius=max(6, round(28 * unit)), fill=110)
        shade = Image.new("RGBA", card.size, (0, 0, 0, 0))
        shade.putalpha(shadow.filter(ImageFilter.GaussianBlur(pad / 2)))
        card = Image.alpha_composite(card, shade)
        card.alpha_composite(img, (pad, pad))
        top = canvas_h * PIP_TOP + (box_h - img.height) / 2 - pad
        free = canvas_h - card.height
        transform = {"x": 0.5, "y": round(max(0.0, top) / free, 4) if free > 0 else 0.0,
                     "scale": _scale_for(card.width, canvas_w)}
    else:
        h = round(canvas_h * SPLIT_HEIGHT) if layout == "split" else canvas_h
        margin = round(24 * unit) if layout == "split" else 0
        card = _backdrop(src, canvas_w, h)
        fg = ImageOps.contain(src, (canvas_w - 2 * margin, h - 2 * margin))
        card.alpha_composite(fg, ((canvas_w - fg.width) // 2, (h - fg.height) // 2))
        transform = {"x": 0.0, "y": 0.0, "scale": _scale_for(card.width, canvas_w)}
    buf = io.BytesIO()
    card.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), transform
