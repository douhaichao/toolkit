"""Build Wan3 plans; the public digital-human API enforces smart duration."""
import math
from pathlib import PurePosixPath
from urllib.parse import urlsplit

from app.tools.ai_proxy import pricing, wan3

from . import shots as shots_mod

VOICE_REFERENCE_TEXT = "你好，很高兴为你介绍今天的精彩内容。"
SIZE_RATIOS = {"720*1280": "9:16", "1280*720": "16:9", "960*960": "1:1"}
# 人物图、产品图、参考附件合计的上限，就是 Wan 3.0 单次 reference_image 的上限
MAX_REFERENCE_IMAGES = wan3.MEDIA_LIMITS["reference_image"]
PROMPT_LIMIT = 5000
# 有图要以顶部卡片 / 上半屏通栏插进画面时，生成阶段必须让人物给图让出位置
FRAMING_CONSTRAINT = ("画面构图：人物位于画面下方约60%，胸部以上中近景；头顶上方保持干净的纯色背景留白；"
                      "画面中不出现任何文字、界面或屏幕内容；全片机位固定。")
POINT_UP_ACTION = "人物抬手示意画面上方"


def reference_limit_message(count: int, insert_enabled: bool = True) -> str:
    tail = "请把多余的改为「画面插入」或取消选择" if insert_enabled else "请取消选择多余的图片"
    return f"参考图最多 {MAX_REFERENCE_IMAGES} 张（人物图也算一张），当前 {count} 张。{tail}"


def _compose_items(seconds: float) -> list[dict]:
    """插图合成的两项费用，都落在既有计价项上：台词对齐 = asr-transcribe，合成 = cloud-render。"""
    _, per_hour, _ = pricing.estimate_asr()
    render, _, minutes = pricing.estimate_render(seconds)
    return [
        {"key": "align", "label": "台词对齐（语音识别）", "amount": pricing.settle_asr_cost(per_hour, seconds),
         "note": "按实际识别时长结算，有最低收费；识别失败全额退回并按分镜时间放图"},
        {"key": "compose", "label": f"插图合成 · 按 {minutes} 分钟计", "amount": render,
         "note": "云端导出成片，失败全额退回；不满意可调整插图后重新合成，再按次计费"},
    ]


def _compose_op(attachments: list[dict], rows: list[dict], size: str, key_mode: str) -> dict:
    return {"op": "compose", "title": "合成插图", "model": "cloud-render",
            "input": {"source": "$result_url", "source_task": "$result_task", "key_mode": key_mode, "size": size,
                      "attachments": [{"asset_id": a.get("asset_id"), "role": a["role"], "note": a.get("note", "")}
                                      for a in attachments],
                      "shots": rows},
            "parameters": {}, "produces": "final_url"}


def _storyboard(rows: list[dict], mapping: dict[str, str]) -> str:
    """逐镜动作 + 台词。备注（如「后期插官网截图」）不发给模型——那是给剪辑看的，模型看到会去画截图。"""
    if not rows or (len(rows) == 1 and not rows[0]["action"]):
        return ""
    out = []
    for row in rows:
        when = (f"（约{row['start']:g}–{row['end']:g}秒）"
                if row["start"] is not None and row["end"] is not None else "")
        parts = []
        action = shots_mod.rewrite_mentions(row["action"], mapping).strip()
        if action:
            parts.append(f"动作：{action}")
        if row["line"]:
            parts.append(f"台词：{row['line']}")
        out.append(f"第{row['index']}镜{when}：" + "；".join(parts))
    return "分镜：\n" + "\n".join(out)


def _duration(asset, name, warnings):
    raw = (asset.get("meta") or {}).get("duration")
    if raw is None or raw == 0:
        warnings.append(f"{name}时长未读取到；Wan 3.0 要求参考素材为 1～15 秒，云端会再次校验。")
        return None
    try:
        seconds = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"无法读取{name}时长，请重新上传") from None
    if not math.isfinite(seconds) or not 1 <= seconds <= 15:
        raise ValueError(f"Wan 3.0 的{name}须为 1～15 秒，请换用符合要求的短素材")
    return seconds


def build(*, script, actor, portrait, audio, voice_id, voice_model, products, size, face_prompt,
          resolution="720P", duration=0, key_mode="official", attachments=None, shots=None,
          insert_enabled=True, compose_hosts_ready=False):
    """attachments: [{label, role, note, url}]，顺序即「图N」编号；shots: 已确认的分镜。

    `reference` 附件进参考素材；`insert` 附件**不进模型**，只决定要不要加留白约束——
    把图叠进画面是合成步骤（add-dh-insert-compose）的事。
    """
    from .planner import DEFAULT_FACE_PROMPT, TTS_MODEL
    attachments = attachments or []
    try:
        shots_mod.check_mentions([script or "", face_prompt or ""]
                                 + [str(s.get("action") or "") for s in (shots or [])], len(attachments))
        script = shots_mod.strip_mentions(script or "").strip()
        rows = shots_mod.validate_plan_shots(shots or [], script=script, attachments=attachments)
    except shots_mod.ShotError as e:
        raise ValueError(str(e)) from None
    products = [p for p in (products or []) if p.get("url")]
    refs = [a for a in attachments if a.get("role") == "reference"]
    has_actor = bool(actor and actor.get("url"))
    has_portrait = bool(portrait and portrait.get("url") and not has_actor)
    ref_count = int(has_portrait) + len(products) + len(refs)
    if ref_count > MAX_REFERENCE_IMAGES:
        raise ValueError(reference_limit_message(ref_count, insert_enabled))
    if not script:
        raise ValueError("Wan 3.0 需要口播文案；录音仅作为音色参考，不能代替台词")
    estimated = max(2, math.ceil(len(script) / 4.5))
    if estimated > 30:
        raise ValueError(f"文案预计约 {estimated} 秒，超过 Wan 3.0 单次 30 秒；请精简文案后再生成，不会自动截断文案")
    if key_mode not in ("official", "byok"):
        raise ValueError("不支持该 Key 模式")
    external = key_mode == "byok"
    if type(duration) is not int or duration < -1:
        raise ValueError("不支持该时长参数")
    smart = duration in (-1, 0)
    seconds = -1 if smart else duration
    if not smart and seconds < estimated:
        raise ValueError(f"文案预计需要 {estimated} 秒，请增加成片时长或精简文案")
    if size not in SIZE_RATIOS:
        raise ValueError("不支持该画面尺寸，请选择竖屏、横屏或方形")
    params = wan3.clean_parameters({"resolution": resolution, "duration": seconds, "ratio": SIZE_RATIOS[size]})
    warnings = ["Wan 3.0 会重新生成画面和声音；音色、台词与口型可能存在差异，请预览确认后使用。"]
    media, ops, items = [], [], []
    # 参考图在模型侧按 media 顺序称「图k」；用户的「图N」是附件编号，两者要换算（design §4）。
    # 插入图不在映射里，它的 @图N 会被剥离。
    mapping = {ref["label"]: f"图{int(has_portrait) + len(products) + i}" for i, ref in enumerate(refs, start=1)}
    subject = shots_mod.rewrite_mentions(face_prompt or "", mapping).strip() or DEFAULT_FACE_PROMPT
    actor_seconds = 0
    if has_actor:
        ext = PurePosixPath(urlsplit(actor["url"]).path).suffix.lower()
        if ext and ext not in (".mp4", ".mov"):
            raise ValueError("Wan 3.0 出镜视频仅支持 MP4/MOV，请更换素材")
        if (actor.get("size") or 0) > 100 * 1024 * 1024:
            raise ValueError("Wan 3.0 出镜视频不能超过 100MB")
        meta = actor.get("meta") or {}
        for field in ("width", "height"):
            if meta.get(field) and not 240 <= float(meta[field]) <= 4096:
                raise ValueError("Wan 3.0 出镜视频宽高须在 240～4096 像素之间")
        if meta.get("width") and meta.get("height"):
            dimensions = [float(meta["width"]), float(meta["height"])]
            if max(dimensions) / min(dimensions) > 8:
                raise ValueError("Wan 3.0 出镜视频宽高比不能超过 8:1")
        if meta.get("fps") and float(meta["fps"]) < 16:
            raise ValueError("Wan 3.0 出镜视频帧率至少为 16fps")
        actor_seconds = _duration(actor, "出镜参考视频", warnings)
        if (estimated if smart else seconds) + (actor_seconds if actor_seconds is not None else 15) > 30:
            raise ValueError("Wan 3.0 参考视频与成片总长不能超过 30 秒；请精简文案、缩短参考视频或改用人物图")
        media.append({"type": "reference_video", "url": actor["url"]})
        subject += "。保持视频1中人物的身份与外观，生成全新口播画面。"
    elif portrait and portrait.get("url"):
        media.append({"type": "reference_image", "url": portrait["url"]})
        subject += "。保持图1中人物的身份与外观。"
    else:
        warnings.append("未选择人物图或出镜视频，人物外观将由 AI 生成。")
    image_index = int(has_portrait)
    for product in products:
        image_index += 1
        media.append({"type": "reference_image", "url": product["url"]})
        subject += f" 展示图{image_index}中的产品{str(product.get('name') or '')[:80]}，保持产品外观与包装。"
    for ref in refs:
        image_index += 1
        media.append({"type": "reference_image", "url": ref["url"]})
        note = str(ref.get("note") or "").strip()[:80]
        subject += f" 参考图{image_index}中的元素{f'（{note}）' if note else ''}，保持其外观。"
    appended = []
    if any(r["images"] and r["layout"] in shots_mod.FRAMED_LAYOUTS for r in rows):
        appended.append(FRAMING_CONSTRAINT)
        for row in rows:
            if row["images"] and row["layout"] in shots_mod.FRAMED_LAYOUTS and not row["action"]:
                row["action"] = POINT_UP_ACTION
                appended.append(f"第{row['index']}镜：{POINT_UP_ACTION}")
    for name in shots_mod.unplaced(rows, attachments):
        warnings.append(f"{name} 没有放进任何镜头，不会出现在成片中。")
    # 有放进镜头的插入图，成片生成后再追加一步插图合成（add-dh-insert-compose）。
    # CYOK 的成片在用户自己的百炼账户里，服务端只能按白名单主机去取；白名单没配就不追加。
    placed = insert_enabled and any(r["images"] for r in rows)
    compose = placed and (not external or compose_hosts_ready)
    if placed and not compose:
        warnings.append("CYOK 模式暂不支持插图合成，插入的图片不会出现在成片中。")
    if audio and audio.get("url"):
        ext = PurePosixPath(urlsplit(audio["url"]).path).suffix.lower()
        if ext and ext not in (".mp3", ".wav"):
            raise ValueError("Wan 3.0 音频参考仅支持 MP3/WAV，请换用符合要求的文件")
        if (audio.get("size") or 0) > 15 * 1024 * 1024:
            raise ValueError("Wan 3.0 参考音频不能超过 15MB")
        _duration(audio, "参考音频", warnings)
        media.append({"type": "reference_audio", "url": audio["url"]})
        warnings.append("现成录音仅参考音色，成片台词使用本页文案，不会原样播放录音。")
    elif (voice_id or "").strip():
        model = (voice_model or "").strip() or TTS_MODEL
        cost = None if external else pricing.estimate_tts(len(VOICE_REFERENCE_TEXT), model)
        ops.append({"op": "tts", "title": "生成音色参考", "model": model,
                    "input": {"text": VOICE_REFERENCE_TEXT, "voice": voice_id.strip()},
                    "parameters": {}, "produces": "audio_url"})
        if not external:
            items.append({"key": "tts", "label": "生成短音色参考", "amount": cost,
                          "note": "只合成一段短音色参考，成片声音由 Wan 3.0 生成"})
        media.append({"type": "reference_audio", "url": "$audio_url"})
    if any(m["type"] == "reference_audio" for m in media):
        subject += "。参考音频1的音色特征，用该音色说出台词。"
    blocks = [subject, *appended[:1], _storyboard(rows, mapping)]
    prompt = "\n".join(b for b in blocks if b)
    prompt += f"\n单人自然口播，镜头稳定，嘴部清晰。请按以下台词完整说话，不添加额外对白：\n{script}"
    if len(prompt) > PROMPT_LIMIT:
        raise ValueError(f"加上分镜与画面约束后，视频提示词超过 {PROMPT_LIMIT} 字；请精简提示词后再试，不会自动截断")
    inp = {"prompt": prompt, "media": media}
    # Slot references are only resolved at execution; all other contract fields
    # are validated here before a TTS step can incur a charge.
    validation_input = {**inp, "media": [{**m, "url": "https://example.test/voice.wav" if m["url"] == "$audio_url" else m["url"]} for m in media]}
    wan3.build_payload(validation_input, params)
    compose_items = _compose_items(estimated) if compose else []
    if external:
        ops.append({"op": "wan3", "title": "Wan 3.0 生成数字人成片", "model": wan3.MODEL,
                    "input": inp, "parameters": params, "produces": "result_url",
                    **({"produces_task": "result_task"} if compose else {})})
        warnings.append("CYOK 使用本机百炼 Key，由阿里云账户计费；平台不代扣生成费用，供应商费用以阿里云账单为准。")
        if compose:
            ops.append(_compose_op(attachments, rows, size, key_mode))
            warnings.append("插图合成在平台服务器上执行，由平台按价目收取，不走阿里云账户。")
        return {"ops": ops, "estimate": {"items": compose_items,
                "total": pricing.yuan_ceil(sum(i["amount"] for i in compose_items)) if compose else None,
                "seconds": estimated if smart else seconds, "duration_mode": "auto" if smart else "fixed",
                "max_seconds": 30, "is_hold": False}, "warnings": warnings,
                "generation_mode": "wan3", "billing_mode": "external",
                "appended_constraints": appended, "shots": rows}
    video = wan3.has_video(inp)
    cost, title = pricing.estimate_gen("wan3", wan3.MODEL, {**params, "has_reference_video": video})
    ops.append({"op": "wan3", "title": "Wan 3.0 生成数字人成片", "model": wan3.MODEL,
                "input": inp, "parameters": {**params, "max_cost": cost}, "produces": "result_url",
                **({"produces_task": "result_task"} if compose else {})})
    if compose:
        ops.append(_compose_op(attachments, rows, size, key_mode))
    note = "按实际生成视频时长结算，多余预扣退回"
    if video:
        note = "输入参考视频也计费：按最多 15 秒参考 + 成片（合计最多 30 秒）预扣，按实际输入与输出秒数结算退款"
    if smart:
        note = "模型自动评估时长；按输入与输出合计最多 30 秒预扣，完成后按实际用量结算，退回差额"
    items.append({"key": "wan3", "label": title, "amount": cost, "note": note})
    items += compose_items
    return {"ops": ops, "estimate": {"items": items, "total": pricing.yuan_ceil(sum(i["amount"] for i in items)),
            "seconds": estimated if smart else seconds, "duration_mode": "auto" if smart else "fixed",
            "max_seconds": 30, "is_hold": True}, "warnings": warnings,
            "generation_mode": "wan3", "billing_mode": "platform",
            "appended_constraints": appended, "shots": rows}
