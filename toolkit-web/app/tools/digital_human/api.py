"""数字人素材台 + 计划编排 + 产品图写文案（/api/dh/*）。

本模块**不扣任何费用**，只有 `/api/dh/product-script` 例外——它是一次真实的 qwen-vl 调用，
沿用 ai_proxy 那套「预扣 → 按 tokens 多退少补 → 失败退回」的口径。
`/api/dh/plan` 的报价是只读的：一旦报价接口能扣钱，对账口径就乱了。
"""
from __future__ import annotations
from app.core.secret_guard import model_url, safe_json


import json
import logging
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlmodel import select

from app.core import public_store, wallet
from app.core import settings_store as store
from app.core.auth import get_current_user
from app.core.billing import BillingError, has_all_vip
from app.core.db import DhAsset, User, VoiceProfile, get_session
from app.tools.ai_proxy import pricing
from app.tools.ai_proxy.chat_service import guard as _guard, official_key as _official_key
from app.tools.digital_human import planner, presets, wan3_plan
from app.tools.digital_human.planner import PlanError
from app.tools.digital_human.shots import label as image_label

log = logging.getLogger("digital_human")
router = APIRouter(prefix="/api/dh", tags=["digital-human"])

COMPAT_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
VL_TIMEOUT = 120.0

# 五类素材 → (允许的扩展名, 体积上限 MB)。上限按「够用 + 不撑爆 OSS」定：
# 图片是参考图，10MB 绰绰有余；录音是整段配音，30MB 与音色库一致；视频跟其它上传口径对齐。
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm"}
KINDS: dict[str, tuple[set[str], int, str]] = {
    "portrait":  (IMAGE_EXT, 10,  "人物图"),
    "product":   (IMAGE_EXT, 10,  "产品图"),
    "audio":     (AUDIO_EXT, 30,  "现成录音"),
    "actor":     (VIDEO_EXT, 200, "出镜视频"),
    "reference": (VIDEO_EXT, 200, "参考视频"),
    # 通用图片附件：截图、Logo、步骤图……用途（参考生成 / 画面插入）不存在素材上，
    # 每次合成在 /api/dh/plan 的 attachments 里逐张指定（add-dh-image-attachments）
    "image":     (IMAGE_EXT, 10,  "图片附件"),
}
# 附件不限张数，不进 /api/dh/sources 的合并列表（那份上限 200），改走分页
PAGED_KINDS = ("image",)

VL_MODELS = ("qwen-vl-max", "qwen-vl-plus")
MAX_PRODUCT_IMAGES = 4

# 口播导向：模型很容易写成商品详情页（小标题 + 条目 + 参数表），那种东西没法念。
PRODUCT_SCRIPT_SYSTEM = (
    "你是短视频带货口播文案写手。看图写一段能被主播直接照着念出来的口播稿。要求："
    "①纯口语，像跟朋友聊天，有情绪、有生活场景；②说清楚材质/卖点/用起来什么感觉，"
    "卖点要从图里看得出来，不要编造参数；③只输出可以念出来的正文，"
    "不要小标题、不要序号或条目符号、不要括号注释、不要镜头或分镜说明、不要emoji；"
    "④开头第一句要能抓住人，别用『大家好』这种开场。"
)


def _meta(row: DhAsset) -> dict:
    try:
        return json.loads(row.meta_json) if row.meta_json else {}
    except (ValueError, TypeError):
        return {}


def _view(row: DhAsset) -> dict:
    return {"id": row.id, "kind": row.kind, "name": row.name, "url": row.url,
            "mime": row.mime, "size": row.size, "meta": _meta(row),
            "created_at": row.created_at.strftime("%Y-%m-%d %H:%M:%S") if row.created_at else ""}


def _own(s, aid: int, user_id: int) -> DhAsset:
    """取本人素材，别人的一律 404——不泄露它存在。"""
    row = s.get(DhAsset, aid)
    if not row or row.user_id != user_id:
        raise HTTPException(404, "素材不存在")
    return row


def insert_compose_enabled() -> bool:
    """「画面插入」要靠成片后的插图合成兑现；合成没上线前，附件只能当参考用。"""
    return store.get_bool("dh_insert_compose_enabled", False)


# 上传频率：附件不限张数，但要防刷。按用户滑动 60 秒窗口计数——生产是单进程单实例
# （见仓库根 CLAUDE.md），进程内计数就够；重启清零无妨，它防的是脚本连发不是记账。
_upload_hits: dict[int, deque] = {}
_upload_lock = Lock()


def _check_upload_rate(user_id: int) -> None:
    limit = int(store.get_float("dh_upload_per_minute", 30))
    if limit <= 0:
        return
    now = time.monotonic()
    with _upload_lock:
        hits = _upload_hits.setdefault(user_id, deque())
        while hits and now - hits[0] >= 60:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(429, f"上传太频繁了（每分钟最多 {limit} 次），请稍后再试")
        hits.append(now)


# ---------- 素材台 ----------

@router.get("/assets")
def list_assets(kind: str = "", limit: int = 100, before_id: int = 0,
                user: User = Depends(get_current_user)):
    """本人素材列表（新→旧）。kind 非空则只返回该类；`before_id` 翻页（取比它更早的）。

    `next_before_id` 非 0 表示可能还有下一页——图片附件不限张数，靠它往下翻。
    """
    limit = min(max(int(limit or 100), 1), 200)
    with get_session() as s:
        q = select(DhAsset).where(DhAsset.user_id == user.id)
        if (kind or "").strip():
            if kind not in KINDS:
                raise HTTPException(400, f"未知素材类型：{kind}")
            q = q.where(DhAsset.kind == kind)
        if before_id > 0:
            q = q.where(DhAsset.id < before_id)
        rows = s.exec(q.order_by(DhAsset.id.desc()).limit(limit)).all()
        return {"rows": [_view(r) for r in rows],
                "next_before_id": rows[-1].id if len(rows) == limit else 0}


# 系统音色：Qwen-TTS 的 7 个预置发音人，**开箱即用，不需要任何录音或复刻**。
#
# 这份清单是 2026-08-03 实测出来的，不是查文档抄的：云侧在拒绝无效音色时会把完整可选集
# 原样吐回来（`Input should be 'Cherry', 'Serena', 'Ethan', 'Chelsie', 'Dylan', 'Jada'
# or 'Sunny'`），7 个逐一打真实合成验证过。
#
# 走过的弯路记在这里，别再试第二遍：
#   · CosyVoice 的预置发音人（longxiaochun 等 18 个）× v3.5-flash / v2 → 全部 418；v1 →
#     「current user api does not support http call」。本账号没有该权限。
#   · Sambert 系列（sambert-zhichu-v1 等）→ 同样「不支持 http call」，需另接 WebSocket。
#   · 把「男声新闻」这类自然语言描述当 voice 传给 CosyVoice → 418。它只认 voice_id，
#     不认描述；「音色」和「语气」是两回事。
#
# 展示名是我们自己起的（云侧只有 Cherry/Ethan 这种英文代号），面向用户讲清楚
# 「谁在说、什么调性」即可。dialect 标记供前端把方言音色单独分组。
BUILTIN_VOICES: list[dict] = [
    {"voice_id": "Cherry",  "name": "亲和女声",   "tone": "自然亲切，日常带货",     "dialect": ""},
    {"voice_id": "Serena",  "name": "知性女声",   "tone": "沉稳清晰，讲解/播报",    "dialect": ""},
    {"voice_id": "Chelsie", "name": "甜美女声",   "tone": "轻快明亮，美妆/母婴",    "dialect": ""},
    {"voice_id": "Ethan",   "name": "沉稳男声",   "tone": "有信服力，测评/数码",    "dialect": ""},
    {"voice_id": "Dylan",   "name": "北京话男声", "tone": "地道京腔，本地生活",     "dialect": "北京话"},
    {"voice_id": "Jada",    "name": "上海话女声", "tone": "沪语，长三角本地内容",   "dialect": "上海话"},
    {"voice_id": "Sunny",   "name": "四川话女声", "tone": "川渝口音，接地气",       "dialect": "四川话"},
]
QWEN_TTS_MODEL = "qwen-tts-latest"
# 试听样本存在永久 OSS，客户端点一下就能听。生成脚本见 scripts/gen_voice_previews.py
PREVIEW_BASE = "xiats/voice-preset/preview"


def _builtin_voices() -> list[dict]:
    """内置系统音色，补上模型与试听直链。"""
    configured = public_store.is_configured()
    return [{**v, "model": QWEN_TTS_MODEL,
             "sample_url": (public_store.public_url(f"{PREVIEW_BASE}/{v['voice_id']}.wav")
                            if configured else "")}
            for v in BUILTIN_VOICES]


def preset_voices() -> list[dict]:
    """系统音色列表：内置 7 个 Qwen-TTS 预置发音人；后台 `dh_preset_voices` 可覆盖。

    覆盖口径：后台填了就**整体替换**内置清单（便于临时下线某个音色或换成自己复刻的），
    留空则用内置的。每一项都带 `model`，因为系统音色与用户自有音色跑的不是同一条云侧链路。
    """
    raw = store.get_str("dh_preset_voices", "")
    if not raw.strip():
        return _builtin_voices()
    try:
        rows = json.loads(raw)
    except ValueError:
        log.warning("dh_preset_voices 不是合法 JSON，已忽略，回落内置系统音色")
        return _builtin_voices()
    out = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and str(r.get("id") or "").strip():
            out.append({"voice_id": str(r["id"]).strip(),
                        "name": str(r.get("name") or "系统音色").strip()[:40],
                        "tone": str(r.get("tone") or "").strip()[:40],
                        "dialect": str(r.get("dialect") or "").strip()[:20],
                        # 后台条目不写 model 时按自有复刻音色处理（CosyVoice）
                        "model": str(r.get("model") or "").strip(),
                        "sample_url": str(r.get("sample_url") or "").strip()})
    return out


@router.get("/sources")
def list_sources(user: User = Depends(get_current_user)):
    """一次拿全「我有什么可以用」：五类素材 + 音色库里**已复刻**的音色 + 后台配的系统音色。

    音色不重复存进 dh_asset —— 它的真相在 VoiceProfile（复刻状态、voice_id 都在那边），
    这里只是把几处合并成前端要的那一份「可用来源」，省掉前端多次请求再自己拼。
    """
    with get_session() as s:
        rows = s.exec(select(DhAsset).where(DhAsset.user_id == user.id,
                                            DhAsset.kind.not_in(PAGED_KINDS))
                      .order_by(DhAsset.id.desc()).limit(200)).all()
        voices = s.exec(select(VoiceProfile)
                        .where(VoiceProfile.user_id == user.id, VoiceProfile.voice_id != "")
                        .order_by(VoiceProfile.id.desc()).limit(50)).all()
    grouped: dict[str, list[dict]] = {k: [] for k in KINDS if k not in PAGED_KINDS}
    for r in rows:
        grouped.setdefault(r.kind, []).append(_view(r))
    return {
        "assets": grouped,
        # 用户自己复刻的音色。带 model 是为了让前端对两类音色一视同仁地传给 /api/dh/plan，
        # sample_url 是复刻样本，正好可以当试听。
        "voices": [{"id": v.id, "name": v.name, "voice_id": v.voice_id,
                    "model": v.target_model or "cosyvoice-v3.5-flash",
                    "sample_url": v.sample_url} for v in voices],
        # 系统音色：内置 7 个 Qwen-TTS 预置发音人，开箱即用，无需复刻（后台可覆盖）
        "preset_voices": preset_voices(),
        "limits": {k: {"exts": sorted(v[0]), "max_mb": v[1], "label": v[2]}
                   for k, v in KINDS.items()},
        # 客户端据此决定附件区是否提供「画面插入」用途（合成能力上线验收后才打开）
        "features": {"insert_compose": insert_compose_enabled()},
    }


@router.post("/assets")
async def create_asset(file: UploadFile = File(...), kind: str = "",
                       name: str = "", meta: str = "",
                       user: User = Depends(get_current_user)):
    """上传素材到**永久** OSS（xiats/dh/{user_id}/{id}.ext）。

    不走 24h 临时区：素材台的价值就是复用，落临时区等于每次都得重传。
    `meta` 是客户端探测到的元信息 JSON（图/视频宽高、音视频时长），可空 —— 编排时用它
    判断出镜视频分辨率，拿不到就放行交给云侧判。

    ⚠ kind/name/meta 走 **query 参数**而不是表单字段：桌面端的上传是 Tauri 的
    `upload_file` 命令，Rust 那边只拼了 file 一个 multipart 字段，加字段要改 Rust 并让
    所有存量客户端升级。用 query 三端都能直接用，也不必为此动原生层。
    """
    if kind not in KINDS:
        raise HTTPException(400, f"未知素材类型：{kind}")
    exts, max_mb, label = KINDS[kind]
    if not public_store.is_configured():
        raise HTTPException(501, "服务器未配置公网附件存储（download 域名 / OSS），暂无法保存素材")

    ext = Path(file.filename or "").suffix.lower()
    if ext not in exts:
        raise HTTPException(422, f"{label}不支持 {ext or '未知'} 格式（支持 {'/'.join(sorted(exts))}）")
    _check_upload_rate(user.id)
    data = await file.read()
    await file.close()
    if not data:
        raise HTTPException(422, "空文件")
    if len(data) > max_mb * 1024 * 1024:
        raise HTTPException(413, f"{label}超过大小上限（{max_mb}MB）")

    try:
        meta_obj = json.loads(meta) if (meta or "").strip() else {}
        if not isinstance(meta_obj, dict):
            meta_obj = {}
    except ValueError:
        meta_obj = {}

    nm = (name or Path(file.filename or "").stem or label).strip()[:80]
    # 先落库拿 id，再用 id 命名永久对象，回填直链（与音色库同一套；上传失败回滚条目，不留空壳）。
    with get_session() as s:
        row = DhAsset(user_id=user.id, kind=kind, name=nm, mime=file.content_type or "",
                      size=len(data), meta_json=json.dumps(meta_obj, ensure_ascii=False))
        s.add(row); s.commit(); s.refresh(row)
        aid = row.id
    try:
        saved = public_store.save_bytes(data, "xiats", "dh", str(user.id), f"{aid}{ext}")
    except Exception as e:  # noqa: BLE001
        with get_session() as s:
            r = s.get(DhAsset, aid)
            if r:
                s.delete(r); s.commit()
        raise HTTPException(502, "Model provider unavailable") from None
    with get_session() as s:
        r = s.get(DhAsset, aid)
        r.oss_path, r.url, r.updated_at = saved["rel"], saved["url"], datetime.utcnow()
        s.add(r); s.commit(); s.refresh(r)
        return _view(r)


class AssetPatch(BaseModel):
    name: str = ""


@router.patch("/assets/{aid}")
def rename_asset(aid: int, body: AssetPatch, user: User = Depends(get_current_user)):
    nm = (body.name or "").strip()[:80]
    if not nm:
        raise HTTPException(422, "名称不能为空")
    with get_session() as s:
        row = _own(s, aid, user.id)
        row.name, row.updated_at = nm, datetime.utcnow()
        s.add(row); s.commit(); s.refresh(row)
        return _view(row)


@router.delete("/assets/{aid}")
def delete_asset(aid: int, user: User = Depends(get_current_user)):
    """删条目即可。OSS 对象保留：public_store 没有删除 API，且正在跑的合成任务可能还在拉这个直链。"""
    with get_session() as s:
        row = _own(s, aid, user.id)
        s.delete(row); s.commit()
    return {"ok": True}


# ---------- 合成计划 ----------


def _preset_available(row: dict) -> bool:
    return presets.is_available(row)


@router.get("/presets")
def list_presets(user: User = Depends(get_current_user)):
    """Only expose fixed, currently reachable OSS media; private assets stay separate."""
    rows = presets.all_rows()
    with ThreadPoolExecutor(max_workers=8) as pool:
        available = list(pool.map(_preset_available, rows))
    return {"rows": [row for row, ready in zip(rows, available) if ready]}


class PresetRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    version: str


def _attachments(s, items: list, user_id: int) -> list[dict]:
    """附件 → planner 用的素材视图（带「图N」编号）。一次查库，不按张数逐个查。"""
    ids = {a.asset_id for a in items}
    rows = {r.id: r for r in s.exec(select(DhAsset).where(DhAsset.id.in_(ids),
                                                          DhAsset.user_id == user_id)).all()} if ids else {}
    out = []
    for i, item in enumerate(items, start=1):
        row = rows.get(item.asset_id)
        if not row:
            raise HTTPException(404, "素材不存在")
        if row.kind != "image":
            raise HTTPException(422, f"素材「{row.name}」是{KINDS[row.kind][2]}，不能作为图片附件")
        out.append({"label": image_label(i), "role": item.role, "note": (item.note or "").strip()[:80],
                    "url": row.url, "name": row.name, "asset_id": row.id})
    return out


class AttachmentIn(BaseModel):
    """本次合成的一张图片附件。数组顺序就是「图N」编号，服务端只认这个顺序。"""
    model_config = ConfigDict(extra="forbid")
    asset_id: int
    role: Literal["insert", "reference"] = "insert"   # 画面插入（默认）/ 参考生成
    note: str = ""


class ShotIn(BaseModel):
    """用户在对照表里确认过的一镜。服务端会重新校验，不信任客户端结果。"""
    model_config = ConfigDict(extra="ignore")   # 解析结果里的 auto_images 等展示字段原样带回也不报错
    index: int = 0
    start: float | None = None
    end: float | None = None
    action: str = ""
    note: str = ""
    line: str = ""
    images: list[str] = []
    layout: Literal["pip_top", "split", "fullscreen"] | None = None


class PlanIn(BaseModel):
    script: str = ""
    preset_ref: PresetRef | None = None  # 平台预设的固定 ID/版本，不能传 URL
    actor_id: int = 0            # 出镜视频素材 id
    portrait_id: int = 0         # 人物图素材 id
    audio_id: int = 0            # 现成录音素材 id（有则跳过 TTS）
    product_ids: list[int] = []  # 产品图素材 id（影响文案与画面提示词，不单独产生 op）
    voice_id: str = ""           # 系统音色的发音人名，或音色库已复刻的 voice_id
    voice_model: str = ""        # 该音色对应的 TTS 模型（取自 /api/dh/sources），空=CosyVoice
    size: str = "720*1280"
    face_prompt: str = ""        # 用户自定义的形象描述，空则用默认
    generation_mode: str = ""  # Missing/legacy requests must upgrade, never receive unfamiliar paid ops.
    key_mode: Literal["official", "byok"] = "official"
    resolution: str = "720P"
    duration: int = -1  # 兼容旧请求字段；新数字人统一使用模型自动评估。
    attachments: list[AttachmentIn] = []  # 图片附件，不限张数；参考用途与人物图、产品图合计 ≤10
    shots: list[ShotIn] = []              # 已确认的「镜头 × 图片」对照表


@router.post("/plan")
def make_plan(body: PlanIn, user: User = Depends(get_current_user)):
    """素材组合 → 有序 ops + 分项报价 + warnings。**只读，不扣费。**

    客户端拿到 ops 后按 `op` 分发到对应 /api/proxy/* 端点顺序执行，`$槽位` 用前面步骤的
    产物替换。遇到不认识的 op 必须中止并提示升级客户端，不能静默跳过。
    """
    if body.generation_mode != "wan3":
        raise HTTPException(410, "经典数字人合成已下线，请升级客户端使用 Wan 3.0；历史任务仍可查询")
    if body.key_mode == "official":
        from app.tools.ai_proxy import wan3
        try:
            wan3.endpoint()  # Fail before any voice-reference fee if deployment is not configured.
        except ValueError as e:
            raise HTTPException(503, str(e)) from e
        _official_key()
    if body.preset_ref and (body.actor_id or body.portrait_id):
        raise HTTPException(422, "官方预设与自有形象不能同时选择")
    preset = None
    if body.preset_ref:
        preset = presets.resolve(body.preset_ref.id, body.preset_ref.version)
        if not preset:
            raise HTTPException(422, "官方预设不存在或版本无效，请重新选择")
        if not _preset_available(preset):
            raise HTTPException(422, "官方预设暂时不可用，请重新选择")

    with get_session() as s:
        def pick(aid: int, kinds: tuple[str, ...]) -> dict | None:
            if not aid:
                return None
            row = _own(s, int(aid), user.id)
            if row.kind not in kinds:
                raise HTTPException(422, f"素材「{row.name}」是{KINDS[row.kind][2]}，不能用在这个位置")
            return _view(row)

        insert_enabled = insert_compose_enabled()
        if not insert_enabled and any(a.role == "insert" for a in body.attachments):
            raise HTTPException(422, "当前未开启画面插入，请把附件用途改为「参考生成」")
        # 产品图不再静默截断，和参考附件一起受「参考图合计 ≤10」约束。先粗查一次，
        # 免得有人塞上千个 id 让这里逐个查库；精确计数（含人物图）在 planner 里。
        refs = len(body.product_ids or []) + sum(a.role == "reference" for a in body.attachments)
        if refs > wan3_plan.MAX_REFERENCE_IMAGES:
            raise HTTPException(422, wan3_plan.reference_limit_message(refs, insert_enabled))
        actor = preset if preset and preset["kind"] == "actor" else pick(body.actor_id, ("actor",))
        portrait = preset if preset and preset["kind"] == "portrait" else pick(body.portrait_id, ("portrait",))
        audio = pick(body.audio_id, ("audio",))
        products = [p for p in (pick(i, ("product",)) for i in (body.product_ids or [])) if p]
        attachments = _attachments(s, body.attachments, user.id)
        balance = wallet.total_balance(s.get(User, user.id))

    try:
        plan = planner.build_plan(
            script=body.script, actor=actor, portrait=portrait, audio=audio,
            voice_id=body.voice_id, voice_model=body.voice_model, products=products,
            size=body.size or "720*1280", face_prompt=body.face_prompt,
            generation_mode=body.generation_mode, resolution=body.resolution, duration=-1,
            key_mode=body.key_mode, attachments=attachments,
            shots=[sh.model_dump() for sh in body.shots], insert_enabled=insert_enabled,
            compose_hosts_ready=bool(store.get_str("dh_compose_source_hosts", "").strip()))
    except PlanError as e:
        raise HTTPException(422, str(e)) from e
    if any(op["op"] == "compose" for op in plan["ops"]) and not getattr(user, "is_admin", False):
        with get_session() as s:
            member = has_all_vip(s, user.id)
        if not member:
            # 插图在云端渲染，云渲染只对会员开放；报价阶段就说清，别等人物生成完才失败
            raise HTTPException(422, "画面插入需要开通会员：插图在云端合成渲染")

    if body.key_mode == "byok":
        plan["estimate"]["enough"] = True
    else:
        plan["estimate"]["total_balance"] = balance
        plan["estimate"]["enough"] = balance >= plan["estimate"]["total"]
    return plan


# ---------- 产品图写口播文案 ----------

class ProductScriptIn(BaseModel):
    product_ids: list[int] = []
    portrait_id: int = 0         # 可选：给模型一个「谁在讲」的参考，影响口吻
    model: str = "qwen-vl-max"
    selling_points: str = ""     # 用户补充的卖点/要求
    style: str = ""              # 风格（如「闺蜜安利」「专业测评」）
    seconds: int = 0             # 兼容旧目标口播时长；0=精简短稿，成片由模型评估。


@router.post("/product-script")
def product_script(body: ProductScriptIn, user: User = Depends(get_current_user)):
    """产品图 → 可直接口播的带货文案。qwen-vl 多图一次请求，按 tokens 多退少补。"""
    model = (body.model or "qwen-vl-max").strip()
    if model not in VL_MODELS:
        raise HTTPException(400, f"不支持的视觉模型：{model}")
    ids = [int(i) for i in (body.product_ids or []) if i]
    if not ids:
        raise HTTPException(422, "请先选一张产品图")
    if len(ids) > MAX_PRODUCT_IMAGES:
        raise HTTPException(422, f"一次最多 {MAX_PRODUCT_IMAGES} 张产品图")

    with get_session() as s:
        urls, names = [], []
        for aid in ids:
            row = _own(s, aid, user.id)
            if row.kind != "product":
                raise HTTPException(422, f"素材「{row.name}」不是产品图")
            urls.append(row.url); names.append(row.name)
        portrait_url = ""
        if body.portrait_id:
            p = _own(s, int(body.portrait_id), user.id)
            if p.kind == "portrait":
                portrait_url = p.url

    # 多张图只算一次费用：它们进的是同一次 chat/completions 请求。
    hold, unit_price = pricing.estimate_vl_hold(model, ktokens=pricing.VL_IMAGE_HOLD_KTOKENS)

    ask = ["请根据这些产品图写一段带货口播文案。"]
    if names:
        ask.append("产品名：" + "、".join(n for n in names if n) + "。")
    if portrait_url:
        ask.append("最后一张是出镜主播的形象参考，口吻请贴合这个人设。")
    if (body.selling_points or "").strip():
        ask.append("必须讲到的卖点：" + body.selling_points.strip() + "。")
    if (body.style or "").strip():
        ask.append("风格：" + body.style.strip() + "。")
    if int(body.seconds or 0) > 0:
        chars = int(int(body.seconds) * planner.SPEECH_CHARS_PER_SEC)
        ask.append(f"目标时长约 {int(body.seconds)} 秒，也就是 {chars} 字上下。")
    else:
        ask.append("请写精简的短视频口播稿，正文不超过120字，突出核心卖点；成片时长由视频模型自动评估。")

    content: list[dict] = [{"type": "image_url", "image_url": {"url": u}} for u in urls]
    if portrait_url:
        content.append({"type": "image_url", "image_url": {"url": portrait_url}})
    content.append({"type": "text", "text": " ".join(ask)})

    with get_session() as s:
        _guard(s, user)
        _official_key()
        try:
            txn = wallet.pre_consume(s, user.id, biz="vl", model=model,
                                     title="产品图写口播文案", amount=hold,
                                     note=("、".join(names))[:200])
        except BillingError as e:
            raise HTTPException(e.code, e.message) from e
        try:
            r = httpx.post(model_url(COMPAT_BASE + "/chat/completions"), timeout=VL_TIMEOUT,
                           headers={"Authorization": "Bearer " + _official_key(),
                                    "Content-Type": "application/json"},
                           json={"model": model, "messages": [
                               {"role": "system", "content": PRODUCT_SCRIPT_SYSTEM},
                               {"role": "user", "content": content}]})
            data = safe_json(r)
            text = (data["choices"][0]["message"]["content"] or "").strip()
        except Exception as e:  # noqa: BLE001
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise HTTPException(502, "文案生成失败，费用已退回，请稍后重试") from e
        if r.status_code >= 400 or not text:
            msg = "Model provider unavailable"
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise HTTPException(502, "Model provider unavailable") from None
        usage = data.get("usage") or {}
        ktokens = (float(usage.get("total_tokens") or 0)) / 1000.0
        final = (min(max(pricing.yuan_ceil(ktokens * unit_price), 0.05), hold)
                 if ktokens > 0 else txn.amount)
        wallet.settle(s, txn.id, final_cost=final)
        u = s.get(User, user.id)
        return {"script": text, "cost": final,
                "total_tokens": int(usage.get("total_tokens") or 0),
                "total_balance": wallet.total_balance(u)}
