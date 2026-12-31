"""数字人插图合成（add-dh-insert-compose）：成片 + 插入图 → 按台词对齐 → 卡片 → EDL → 云渲染。

编排仍在服务端 planner（它在 wan3 之后追加 `compose` op），执行由客户端触发：
`POST /api/dh/compose` 建任务、后台跑流水线，客户端轮询 `GET /api/dh/compose/{id}`。

几条硬约定：
  · **不下载客户端给的任意地址**：平台代扣模式只凭本人的生成任务号在服务端查成片直链；
    CYOK 只接受 `dh_compose_source_hosts` 白名单里的主机。插入图只按本人素材 id 取。
  · **不新增计价项**：台词对齐走 `asr-transcribe`，渲染走剪辑器云渲染队列（`cloud-render`，
    预扣/结算/失败退款都是它的）。
  · **合成失败不丢人物**：成片本身已经交付给客户端，这里失败只影响插图；可单独重试或调整后重渲。
  · 状态存在 `EditProject`（source=digital_human）的 EDL `meta.dh_compose` 里，不新建表；
    工程也就天然是一份可在剪辑器里打开的剪辑工程。
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException
from PIL import Image
from pydantic import BaseModel, ConfigDict
from sqlmodel import select

from app.core import settings_store as store
from app.core import wallet
from app.core.auth import get_current_user
from app.core.billing import BillingError, has_all_vip
from app.core.db import User, WalletTransaction, get_session
from app.tools.ai_proxy import pricing, wan3
from app.tools.digital_human import align as align_mod
from app.tools.digital_human import cards
from app.tools.digital_human import shots as shots_mod
from app.tools.digital_human.api import AttachmentIn, ShotIn, _attachments, insert_compose_enabled
from app.tools.digital_human.wan3_plan import SIZE_RATIOS
from app.tools.editor import edl as edl_mod
from app.tools.editor import service as editor_service
from app.tools.editor.models import EditProject, EditRenderJob, RenderStatus
from app.tools.editor.render.executor import RenderError

log = logging.getLogger("digital_human.compose")
router = APIRouter(prefix="/api/dh", tags=["digital-human"])

SOURCE = "digital_human"
ASR_MODEL = "fun-asr"
IMAGE_TIMEOUT = 60.0
MAX_IMAGE_BYTES = 12 * 1024 * 1024
STALE_AFTER = timedelta(minutes=20)     # 渲染提交前卡这么久，多半是服务重启，判失败让用户重试
FADE = 0.25
SLIDE = {"type": "slide_down", "dur": 0.35}
STAGE_TEXT = {"queued": "排队中", "ingest": "下载成片与插图", "align": "按台词对齐插图",
              "cards": "生成插图卡片", "render": "云端合成中", "done": "完成", "failed": "插图合成失败"}
_tasks: set = set()


# ---------------------------------------------------------------- 状态（EDL meta 里）

def _now() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")


def _doc(p: EditProject) -> dict:
    try:
        return json.loads(p.edl or "{}")
    except ValueError:
        return {}


def _state(doc: dict) -> dict:
    return doc.setdefault("meta", {}).setdefault("dh_compose", {})


def _save_state(pid: int, **fields) -> dict:
    with get_session() as s:
        p = s.get(EditProject, pid)
        if not p:
            return {}
        current = _doc(p)
        st = _state(current)
        st.update(fields, updated_at=_now())
        p.edl = json.dumps(current, ensure_ascii=False)
        p.updated_at = datetime.utcnow()
        s.add(p)
        s.commit()
        return st


def _load(s, pid: int, user_id: int) -> EditProject:
    p = s.get(EditProject, pid)
    if not p or p.user_id != user_id or p.source != SOURCE or p.deleted_at:
        raise HTTPException(404, "插图合成任务不存在")
    return p


def _fail(pid: int, reason: str) -> None:
    log.warning("插图合成失败 project=%s：%s", pid, reason)
    _save_state(pid, stage="failed", error=reason[:500])


# ---------------------------------------------------------------- 入参与来源

class ComposeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = ""            # 成片直链（$result_url）：平台代扣模式只用于核对，不用于下载
    source_task: str = ""       # 生成任务号（$result_task）
    key_mode: Literal["official", "byok"] = "official"
    attachments: list[AttachmentIn] = []
    shots: list[ShotIn] = []
    size: str = "720*1280"


class RecomposeItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    start: float
    end: float
    layout: Literal["pip_top", "split", "fullscreen"] = "pip_top"
    visible: bool = True


class RecomposeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: Optional[list[RecomposeItem]] = None   # 不传 = 原样整体重试


def _require_member(s, user: User) -> None:
    # 插图在云端渲染，云渲染只对会员开放（editor.service.submit 同一口径，这里提前拦，免得白跑对齐）
    if not getattr(user, "is_admin", False) and not has_all_vip(s, user.id):
        raise HTTPException(422, "画面插入需要开通会员：插图在云端合成渲染")


def _official_txn(s, user_id: int, task: str) -> WalletTransaction:
    txn = s.exec(select(WalletTransaction).where(
        WalletTransaction.user_id == user_id, WalletTransaction.task_ref == task,
        WalletTransaction.model == wan3.MODEL)).first() if task else None
    if not txn:
        raise HTTPException(404, "生成任务不存在")
    return txn


def _official_url(txn: WalletTransaction) -> str:
    from app.tools.ai_proxy import api as proxy_api
    try:
        output = proxy_api._query_transaction(txn)
    except HTTPException as e:
        raise HTTPException(502, "暂时查不到成片，请稍后重试合成") from e
    if str(output.get("task_status") or "").upper() != "SUCCEEDED":
        raise HTTPException(409, "成片尚未生成完成")
    video, images = proxy_api._extract_urls(output)
    url = video or (images[0] if images else "")
    if not url:
        raise HTTPException(409, "成片尚未生成完成")
    return url


def source_hosts() -> list[str]:
    return [h.strip().lower() for h in store.get_str("dh_compose_source_hosts", "").split(",") if h.strip()]


def _byok_url(url: str) -> str:
    hosts = source_hosts()
    if not hosts:
        raise HTTPException(422, "CYOK 模式暂不支持插图合成")
    parts = urlsplit(url or "")
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or parts.username or parts.password or parts.port not in (None, 443) \
            or not any(host == h or host.endswith("." + h) for h in hosts):
        raise HTTPException(422, "成片地址不在允许范围内")
    return url


# ---------------------------------------------------------------- 流水线

def _download_image(url: str) -> bytes:
    """插入图都是本人素材的永久直链（来自自家素材库，不是客户端给的地址）。"""
    with httpx.stream("GET", url, timeout=IMAGE_TIMEOUT, follow_redirects=True) as r:
        if r.status_code >= 400:
            raise RenderError(f"插入图下载失败（HTTP {r.status_code}）")
        data = bytearray()
        for chunk in r.iter_bytes(1 << 16):
            data += chunk
            if len(data) > MAX_IMAGE_BYTES:
                raise RenderError("插入图超过大小上限")
    return bytes(data)


def _recognize(user_id: int, url: str) -> tuple[list[dict], list[str], float]:
    """台词对齐用的语音识别：走既有 asr-transcribe 计价，预扣 → 按实际时长结算；失败全额退回。"""
    from app.tools.ai_proxy.provider_service import transcribe
    hold, per_hour, _ = pricing.estimate_asr()
    with get_session() as s:
        try:
            txn_id = wallet.pre_consume(s, user_id, biz="asr", model=ASR_MODEL, title="数字人插图 · 台词对齐",
                                        amount=hold, note="插图按台词对齐").id
        except BillingError:
            return [], ["余额不足以做台词对齐，已按分镜时间估算插图位置"], 0.0
    try:
        result = transcribe(url, model=ASR_MODEL)
    except Exception as e:  # noqa: BLE001  识别失败不让合成失败：退款后按分镜时间回退
        with get_session() as s:
            wallet.refund(s, txn_id, reason=f"台词对齐失败：{str(e)[:120]}")
        return [], [], 0.0
    cost = pricing.settle_asr_cost(per_hour, result.payload["duration_ms"] / 1000.0)
    with get_session() as s:
        wallet.settle(s, txn_id, final_cost=cost)
    return list(result.payload.get("sentences") or []), [], cost


def _card(user_id: int, image: bytes, layout: str, label: str, canvas: dict) -> dict:
    data, transform = cards.render(Image.open(io.BytesIO(image)), layout, canvas["w"], canvas["h"])
    aid = editor_service.register_local_asset(user_id, data, ext=".png", filename=f"dh_card_{label}_{layout}.png")
    return {"asset_id": aid, "transform": transform}


def _build_edl(st: dict) -> dict:
    canvas, video, cache = st["canvas"], st["video"], st["cards"]
    stickers = []
    for i, it in enumerate(x for x in st["items"] if x.get("visible", True)):
        card = cache[f"{it['label']}|{it['layout']}"]
        dur = round(it["end"] - it["start"], 3)
        fade = round(min(FADE if it["layout"] != "fullscreen" else 0.2, dur / 3), 3)
        stickers.append({"id": f"img{i + 1}", "assetId": card["asset_id"], "in": 0, "out": dur, "start": it["start"],
                         "transform": card["transform"], "fadeIn": fade, "fadeOut": fade,
                         "motion": SLIDE if it["layout"] == "pip_top" else None})
    return {
        "version": edl_mod.EDL_VERSION, "canvas": {**canvas, "fps": 30},
        "tracks": [
            {"id": "v1", "type": "video", "z": 0, "clips": [
                {"id": "base", "assetId": video["asset_id"], "in": 0, "out": video["duration"], "start": 0}]},
            # 渲染器的画面段不带声音，人物口播必须另挂一条音频轨，否则成片是哑的
            {"id": "a1", "type": "audio", "clips": [
                {"id": "voice", "assetId": video["asset_id"], "in": 0, "out": video["duration"], "start": 0}]},
            {"id": "s1", "type": "sticker", "z": 1, "clips": stickers},
        ],
        "meta": {"source": SOURCE, "aigc": True},
    }


def _ensure_cards(user_id: int, st: dict) -> dict:
    """每个（图, 版式）只生成一次卡片，调整版式时才补新的。"""
    cache = dict(st.get("cards") or {})
    urls = {a["label"]: a["url"] for a in st["attachments"]}
    images: dict[str, bytes] = {}
    for it in st["items"]:
        key = f"{it['label']}|{it['layout']}"
        if key in cache:
            continue
        if it["label"] not in images:
            images[it["label"]] = _download_image(urls[it["label"]])
        cache[key] = _card(user_id, images[it["label"]], it["layout"], it["label"], st["canvas"])
    return cache


def _submit_render(pid: int, user_id: int, doc: dict) -> int:
    edl_mod.parse(doc)      # 交给渲染前完整校验一次，有错在这里就报，不扣渲染费
    with get_session() as s:
        user = s.get(User, user_id)
        p = s.get(EditProject, pid)
        merged = _doc(p)
        doc.setdefault("meta", {})["dh_compose"] = _state(merged)
        p.edl = json.dumps(doc, ensure_ascii=False)
        p.duration = doc["tracks"][0]["clips"][0]["out"]
        s.add(p)
        s.commit()
        s.refresh(p)
        job = editor_service.submit(s, user, p)
        return job.id


async def _run(pid: int, user_id: int) -> None:
    try:
        await _run_inner(pid, user_id)
    except RenderError as e:
        _fail(pid, str(e))
    except HTTPException as e:
        _fail(pid, str(e.detail))
    except Exception as e:  # noqa: BLE001  兜底：后台任务的异常不能静默消失
        log.exception("插图合成异常 project=%s", pid)
        _fail(pid, f"插图合成异常：{str(e)[:200]}")


async def _run_inner(pid: int, user_id: int) -> None:
    with get_session() as s:
        st = dict(_state(_doc(s.get(EditProject, pid))))
    _save_state(pid, stage="ingest", error="")
    if not (st.get("video") or {}).get("asset_id"):
        video = await asyncio.to_thread(editor_service.ingest_remote_asset, user_id, st["source_url"],
                                        filename="dh_result.mp4", kind="video")
        if not video.get("duration"):
            raise RenderError("读取不到成片时长，无法合成插图")
        with get_session() as s:
            path = editor_service.resolve_asset(s, user_id, video["id"])
        size = await asyncio.to_thread(editor_service.probe_video_size, Path(path))
        w, h = size or tuple(int(x) for x in st["size"].split("*"))
        st["video"] = {"asset_id": video["id"], "duration": video["duration"]}
        st["canvas"] = {"w": w - w % 2, "h": h - h % 2}
        _save_state(pid, video=st["video"], canvas=st["canvas"])

    if not st.get("items"):
        _save_state(pid, stage="align")
        sentences, warnings, align_cost = await asyncio.to_thread(_recognize, user_id, st["source_url"])
        result = align_mod.align(st["shots"], sentences, st["video"]["duration"])
        st["items"] = [{**x, "visible": True} for x in
                       align_mod.image_windows(st["shots"], result["windows"], st["video"]["duration"])]
        if not st["items"]:
            raise RenderError("没有可放置的插图")
        _save_state(pid, items=st["items"], warnings=warnings + result["warnings"], align_cost=align_cost,
                    alignment={str(k): list(v) for k, v in result["windows"].items()})

    _save_state(pid, stage="cards")
    st["cards"] = await asyncio.to_thread(_ensure_cards, user_id, st)
    _save_state(pid, cards=st["cards"])
    job_id = await asyncio.to_thread(_submit_render, pid, user_id, _build_edl(st))
    editor_service.start_background(job_id)
    _save_state(pid, stage="render", render_job_id=job_id)


def _spawn(pid: int, user_id: int) -> None:
    task = asyncio.create_task(_run(pid, user_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


# ---------------------------------------------------------------- 接口

@router.post("/compose")
async def start_compose(body: ComposeIn, user: User = Depends(get_current_user)):
    """建插图合成任务。必须是 async 端点：后台任务要挂在事件循环上。"""
    if not insert_compose_enabled():
        raise HTTPException(422, "当前未开启画面插入")
    if body.size not in SIZE_RATIOS:
        raise HTTPException(422, "不支持该画面尺寸")
    with get_session() as s:
        _require_member(s, user)
        atts = _attachments(s, body.attachments, user.id)
        try:
            rows = shots_mod.validate_placement([x.model_dump() for x in body.shots], atts)
        except shots_mod.ShotError as e:
            raise HTTPException(422, str(e)) from e
        if not any(r["images"] for r in rows):
            raise HTTPException(422, "没有放进镜头的插图，不需要合成")
        txn = _official_txn(s, user.id, body.source_task.strip()) if body.key_mode == "official" else None
    url = await asyncio.to_thread(_official_url, txn) if txn else _byok_url(body.source.strip())
    state = {"stage": "queued", "source_url": url, "source_task": body.source_task.strip(),
             "key_mode": body.key_mode, "size": body.size, "shots": rows, "warnings": [], "error": "",
             "attachments": [{"label": a["label"], "asset_id": a["asset_id"], "url": a["url"]} for a in atts
                             if a["role"] == "insert"],
             "created_at": _now(), "updated_at": _now()}
    w, h = (int(x) for x in body.size.split("*"))
    doc = {"version": edl_mod.EDL_VERSION, "canvas": {"w": w, "h": h, "fps": 30}, "tracks": [],
           "meta": {"source": SOURCE, "aigc": True, "dh_compose": state}}
    with get_session() as s:
        p = EditProject(user_id=user.id, title="数字人插图合成", source=SOURCE,
                        edl=json.dumps(doc, ensure_ascii=False))
        s.add(p)
        s.commit()
        s.refresh(p)
        pid = p.id
    _spawn(pid, user.id)
    return {"compose_id": pid, "stage": "queued", "stage_text": STAGE_TEXT["queued"]}


@router.get("/compose/{pid}")
def compose_status(pid: int, user: User = Depends(get_current_user)):
    """合成进度。成片直链只发给任务本人：插图合成是本人付费数字人成片的收尾一步。"""
    with get_session() as s:
        p = _load(s, pid, user.id)
        st = dict(_state(_doc(p)))
        job = s.get(EditRenderJob, st["render_job_id"]) if st.get("render_job_id") else None
    stage, progress, error, final = st.get("stage", "queued"), 0.0, st.get("error", ""), ""
    stage_text = STAGE_TEXT.get(stage, "")
    if job and stage == "render":
        if job.status == RenderStatus.DONE:
            stage, progress, final, stage_text = "done", 1.0, job.output_url, STAGE_TEXT["done"]
        elif job.status == RenderStatus.FAILED:
            stage, error, stage_text = "failed", job.error or "云端合成失败，费用已退回", STAGE_TEXT["failed"]
        else:
            progress, stage_text = round(job.progress or 0, 4), job.stage or STAGE_TEXT["render"]
    elif stage not in ("done", "failed", "render"):
        updated = st.get("updated_at") or st.get("created_at")
        if updated and datetime.utcnow() - datetime.fromisoformat(updated) > STALE_AFTER:
            stage, error = "failed", "插图合成中断（服务重启或超时），可以重试合成"
            _save_state(pid, stage=stage, error=error)
            stage_text = STAGE_TEXT["failed"]
    return {"compose_id": pid, "stage": stage, "stage_text": stage_text, "progress": progress,
            "final_url": final, "raw_url": st.get("source_url", ""), "error": error,
            # 费用 = 本次渲染 + 台词对齐（只在第一次合成时发生，调整重渲不再识别）
            "warnings": st.get("warnings", []),
            "cost": round((job.cost if job else 0.0) + float(st.get("align_cost") or 0), 2),
            "render_cost": round(job.cost, 2) if job else 0.0,     # 只算本次渲染：调整重渲时页面据此累加
            "duration": (st.get("video") or {}).get("duration", 0),
            "items": [{k: it[k] for k in ("label", "shot", "layout", "start", "end")} | {"visible": it.get("visible", True)}
                      for it in st.get("items") or []]}


@router.post("/compose/{pid}/recompose")
async def recompose(pid: int, body: RecomposeIn, user: User = Depends(get_current_user)):
    """调整插图后重渲，或整体重试。人物不重新生成；调整时复用对齐结果，不重新识别。"""
    with get_session() as s:
        _require_member(s, user)
        p = _load(s, pid, user.id)
        st = dict(_state(_doc(p)))
        job = s.get(EditRenderJob, st["render_job_id"]) if st.get("render_job_id") else None
    busy = st.get("stage") in ("queued", "ingest", "align", "cards") or (
        st.get("stage") == "render" and job and job.status in (RenderStatus.PENDING, RenderStatus.RUNNING))
    if busy:
        raise HTTPException(409, "上一次合成还没结束，请稍候")
    if body.items is None:
        _save_state(pid, stage="queued", error="", render_job_id=None)
        _spawn(pid, user.id)
        return {"compose_id": pid, "stage": "queued", "stage_text": STAGE_TEXT["queued"]}
    if not st.get("video") or not st.get("items"):
        raise HTTPException(409, "成片还没准备好，请先整体重试合成")
    known = {it["label"]: it for it in st["items"]}
    duration = st["video"]["duration"]
    items = []
    for it in body.items:
        if it.label not in known:
            raise HTTPException(422, f"{it.label} 不在这次合成里")
        if not (0 <= it.start < it.end <= duration + 0.5):
            raise HTTPException(422, f"{it.label} 的时间不合法")
        items.append({**known[it.label], "start": round(it.start, 2), "end": round(min(it.end, duration), 2),
                      "layout": it.layout, "visible": it.visible})
    if not any(x["visible"] for x in items):
        raise HTTPException(422, "至少保留一张插图；都不要的话直接用无插图原片")
    st["items"] = items
    _save_state(pid, items=items, stage="cards", error="")
    try:
        st["cards"] = await asyncio.to_thread(_ensure_cards, user.id, st)
        _save_state(pid, cards=st["cards"])
        job_id = await asyncio.to_thread(_submit_render, pid, user.id, _build_edl(st))
    except RenderError as e:
        _fail(pid, str(e))
        raise HTTPException(400, str(e)) from e
    editor_service.start_background(job_id)
    _save_state(pid, stage="render", render_job_id=job_id)
    return {"compose_id": pid, "stage": "render", "stage_text": STAGE_TEXT["render"]}
