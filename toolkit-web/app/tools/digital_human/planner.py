"""合成计划编排：素材组合 → 有序 ops + 分项报价。

**纯函数，无 IO、无扣费**——这样它才能被单测覆盖，也才敢当作三端唯一的编排真相。

产出协议（客户端按 `op` 分发，不解释语义）：

    {"op": "i2v", "title": "生成出镜底板",
     "input": {"img_url": "…", "prompt": "…"}, "parameters": {"size": "720*1280"},
     "model": "wanx2.1-i2v-turbo", "produces": "face_url"}

`produces` 声明产物写进哪个槽位，后续 op 的 input 里用 `$槽位名` 引用。客户端只需要一个
dict + 一次字符串替换，不需要知道「i2v 之后为什么是 retalk」。

以后接音频驱动数字人（单图+音频直出）或多图参考生视频，这里改成返回
`[{"op": "s2v", ...}]` 即可，三端 UI 一行不用动 —— 前提是客户端遇到不认识的 op 必须
**中止并提示升级**，而不是静默跳过（见 spec dh-plan-orchestration）。
"""
from __future__ import annotations

import math

from app.tools.ai_proxy import pricing

# ---- 各 op 用的模型（都必须已在价目表内，本模块不新增任何计价项） ----
I2V_MODEL = "wanx2.1-i2v-turbo"
T2V_MODEL = "wanx2.1-t2v-turbo"
TTS_MODEL = "cosyvoice-v3.5-flash"
RETALK_MODEL = "videoretalk"

# videoretalk 对出镜底板的硬性要求：宽、高各在 640~2048 之间。
# 三端页面上也各自校验一次（本地即时拦截），但**判定归口在这里**——页面那份只是提前反馈。
RETALK_MIN_PX = 640
RETALK_MAX_PX = 2048

# 中文口播语速估算（字/秒）。配音真实时长要等 TTS 出来才知道，报价阶段只能估。
SPEECH_CHARS_PER_SEC = 4.5
# 万相 2.x 视频固定 5 秒输出，底板时长就是这个数（对口型的 video_extension 会拉长到配音时长）。
GEN_FACE_SECONDS = 5

# 没给人物图也没给出镜视频时的兜底形象描述。刻意写死「正对镜头、镜头固定」——
# 底板一晃，对口型出来的嘴就会飘。
DEFAULT_FACE_PROMPT = (
    "写实风格，一位30岁左右的亚洲女性主播，穿浅色休闲装，正对镜头微笑说话，"
    "胸部以上近景，浅色虚化背景，镜头固定不动，光线柔和均匀"
)


class PlanError(ValueError):
    """计划不成立（缺素材 / 价目表缺项）。上层转 422。"""


def estimate_speech_seconds(script: str) -> int:
    """按中文口播语速估配音时长（秒），最低 5 秒——比这更短的成片没有意义，也撞对口型最低收费。"""
    chars = len((script or "").strip())
    return max(GEN_FACE_SECONDS, math.ceil(chars / SPEECH_CHARS_PER_SEC))


def face_video_ok(meta: dict | None) -> bool:
    """出镜视频分辨率是否满足对口型要求。探测不到（meta 为空）→ 认为可用，交给云侧判。

    这里对「探测不到」的取态是放行而不是拦截：浏览器读远程视频元信息经常因跨域失败，
    因为读不到就把用户的素材判死太粗暴，云侧本来也会校验。
    """
    if not meta:
        return True
    w, h = int(meta.get("width") or 0), int(meta.get("height") or 0)
    if not w or not h:
        return True
    return RETALK_MIN_PX <= w <= RETALK_MAX_PX and RETALK_MIN_PX <= h <= RETALK_MAX_PX


def build_face_prompt(products: list[dict], extra: str = "") -> str:
    """底板画面提示词：形象描述 + 产品线索。

    产品图**不进 ops**——万相 i2v 只吃一张首帧图，让「人物 + 产品」两张图同时约束同一帧
    需要多图参考类模型，本期没接。所以产品在这条路线上只能通过提示词影响画面，让场景
    至少贴题（比如出现厨房、手部特写）。这是路线①已知的妥协，warnings 里会对用户讲清楚。
    """
    base = (extra or "").strip() or DEFAULT_FACE_PROMPT
    names = [str(p.get("name") or "").strip() for p in (products or [])]
    names = [n for n in names if n][:3]
    if names:
        base += "，手持或展示" + "、".join(names) + "，产品清晰可见"
    return base[:800]


def build_plan(
    *,
    script: str = "",
    actor: dict | None = None,
    portrait: dict | None = None,
    audio: dict | None = None,
    voice_id: str = "",
    voice_model: str = "",      # 该音色对应的 TTS 模型；空 = 用户自有复刻音色（CosyVoice）
    products: list[dict] | None = None,
    size: str = "720*1280",
    face_prompt: str = "",
    generation_mode: str = "legacy",  # Missing field = pre-Wan3 installed client compatibility.
    resolution: str = "720P",
    duration: int = 0,
    key_mode: str = "official",
    attachments: list[dict] | None = None,  # 图片附件（仅 Wan 3.0）：[{label, role, note, url}]
    shots: list[dict] | None = None,        # 已确认的分镜（仅 Wan 3.0）
    insert_enabled: bool = True,
    compose_hosts_ready: bool = False,       # CYOK 成片地址白名单已配置，才能追加插图合成
) -> dict:
    """素材组合 → {ops, estimate, warnings}。判定表见 openspec design.md §3。

    参数都是「素材视图」dict（至少含 url，可含 name/meta），或空表示该维度没有。
    抛 PlanError 表示计划不成立（缺配音来源 / 价目表缺项）。
    """
    if generation_mode == "wan3":
        from .wan3_plan import build
        try:
            return build(script=script, actor=actor, portrait=portrait, audio=audio,
                         voice_id=voice_id, voice_model=voice_model, products=products,
                         size=size, face_prompt=face_prompt, resolution=resolution, duration=duration,
                         key_mode=key_mode, attachments=attachments, shots=shots,
                         insert_enabled=insert_enabled, compose_hosts_ready=compose_hosts_ready)
        except ValueError as e:
            raise PlanError(str(e)) from e
    if generation_mode != "legacy":
        raise PlanError("不支持该合成模式，请更新客户端后重试")
    products = products or []
    warnings: list[str] = []
    ops: list[dict] = []
    items: list[dict] = []          # 分项报价，仅展示

    script = (script or "").strip()

    # ── 底板（face）：三档，从上往下第一个命中的生效 ──────────────────────
    face_seconds = float(GEN_FACE_SECONDS)
    if actor and (actor.get("url") or "").strip():
        if face_video_ok(actor.get("meta")):
            face_ref = actor["url"].strip()
            face_seconds = float((actor.get("meta") or {}).get("duration") or 0) or 0.0
        else:
            m = actor.get("meta") or {}
            warnings.append(
                f"出镜视频 {m.get('width')}×{m.get('height')} 不符合对口型要求"
                f"（宽高都需在 {RETALK_MIN_PX}~{RETALK_MAX_PX} 之间），已改用"
                + ("人物图生成底板" if portrait else "默认形象生成底板"))
            actor = None
            face_ref = ""
    else:
        face_ref = ""

    if not face_ref:
        prompt = build_face_prompt(products, face_prompt)
        if portrait and (portrait.get("url") or "").strip():
            cost, title = _gen_price("i2v", I2V_MODEL)
            ops.append({
                "op": "i2v", "title": "用人物图生成出镜底板", "model": I2V_MODEL,
                "input": {"img_url": portrait["url"].strip(), "prompt": prompt},
                "parameters": {"size": size}, "produces": "face_url",
            })
            items.append({"key": "i2v", "label": "生成出镜底板（人物图）", "amount": cost, "note": title})
        else:
            cost, title = _gen_price("t2v", T2V_MODEL)
            ops.append({
                "op": "t2v", "title": "生成 AI 出镜底板", "model": T2V_MODEL,
                "input": {"prompt": prompt},
                "parameters": {"size": size}, "produces": "face_url",
            })
            items.append({"key": "t2v", "label": "生成出镜底板（AI 形象）", "amount": cost, "note": title})
            if not portrait:
                warnings.append("没有人物图，底板里的形象由 AI 随机生成——想固定成自己的脸，"
                                "在素材台加一张人物图。")
        face_ref = "$face_url"

    # ── 配音（audio）：现成录音优先，其次 TTS ────────────────────────────
    if audio and (audio.get("url") or "").strip():
        audio_ref = audio["url"].strip()
        dub_seconds = float((audio.get("meta") or {}).get("duration") or 0) or 0.0
        if script:
            warnings.append("已选用现成录音配音，文案只用于生成画面提示词，不会被念出来。")
    elif voice_id.strip() and script:
        # 系统音色（Qwen-TTS 预置发音人）与用户自有复刻音色（CosyVoice）跑的不是同一条
        # 云侧链路，模型必须跟着音色走。售价同为「元/万字」，只有 cost 底线不同。
        model = (voice_model or "").strip() or TTS_MODEL
        cost = pricing.estimate_tts(len(script), model)
        ops.append({
            "op": "tts", "title": "配音", "model": model,
            "input": {"text": script, "voice": voice_id.strip()},
            "parameters": {}, "produces": "audio_url",
        })
        items.append({"key": "tts", "label": f"配音 · {len(script)} 字", "amount": cost,
                      "note": "按字符计费"})
        audio_ref = "$audio_url"
        dub_seconds = float(estimate_speech_seconds(script))
    elif not script:
        # 文案是唯一的硬性必填项：没有它，配音、画面提示词都无从谈起。
        raise PlanError("先写一段口播文案——想让数字人说什么。")
    else:
        raise PlanError("还差声音：选一个音色，或上传一段已经录好的口播当配音。")

    # ── 收尾：对口型。当前唯一的合成 provider ─────────────────────────────
    # 按 max(底板, 配音) 估秒——底板只有 5 秒时 video_extension 会把它拉长到配音时长，
    # 所以按配音时长报价才是对的，不能按底板时长。
    est_seconds = max(dub_seconds, face_seconds, float(GEN_FACE_SECONDS))
    retalk_cost = pricing.estimate_retalk(est_seconds)
    ops.append({
        "op": "retalk", "title": "对口型合成", "model": RETALK_MODEL,
        "input": {"video_url": face_ref, "audio_url": audio_ref},
        "parameters": {"video_extension": True}, "produces": "result_url",
    })
    items.append({"key": "retalk", "label": f"对口型合成 · 约 {int(round(est_seconds))} 秒",
                  "amount": retalk_cost, "note": "按成片实际时长结算，多退少补"})

    if products:
        warnings.append("产品图已用于生成画面提示词与口播文案；受当前生成路线限制，"
                        "产品不一定会真实出现在模特手里。")

    total = pricing.yuan_ceil(sum(float(i["amount"]) for i in items))
    return {
        "ops": ops,
        "estimate": {"items": items, "total": total, "seconds": round(est_seconds, 1)},
        "warnings": warnings,
    }


def _gen_price(kind: str, model: str) -> tuple[float, str]:
    """查生成类报价，价目表缺项就明确报错——报不出价就不能让用户开始扣费流程。"""
    try:
        return pricing.estimate_gen(kind, model, {})
    except ValueError as e:
        raise PlanError(f"无法明示本次费用（{e}），请联系管理员检查价目表") from e
