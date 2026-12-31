"""一键成片编排 —— 把「说什么」变成一条成片。

设计口径（与产品定义一致）：**唯一必填的是"说什么"**，风格、参考视频、音色、
自有素材全是可选增强。三种入口只在第 1 步不同，后面完全共用：

    workshop  直接写一句话（产品/主题）        → gen_ad_script
    imitate   参考一条爆款（粘链接或选榜单）    → infer_dna_user + adapt_copy
    manual    已有文案，直接用                 → 跳过脚本生成

之后统一：分镜 → 逐镜生成画面 → 配音 → 组 EDL → 云渲染。

本模块**不重复实现任何生成逻辑**，全部复用既有服务端函数
（ad_studio.services 的脚本/仿写/分镜/DNA、ai_proxy 的 t2v/tts、editor 的骨架与渲染器）。
它只负责编排、计费与失败处理。

## 计费：逐镜一笔，部分退款

每个镜头单独 `pre_consume` → 成功 `settle`、失败 `refund`。所以第 7 镜挂了不影响
前 6 镜已交付的内容，用户只为真正拿到的画面付钱。这比"整单退"复杂不了多少，
但差别是用户跑了 5 分钟拿到 6 个镜头却被全额退款+没有成片，还是拿到一条少一镜的片子。

镜头**全挂**才判整单失败并回退所有已扣；部分挂则用已成功的镜头继续出片，
缺口用前一镜的画面顶上（宁可画面重复，也不要用户白等一场）。
"""

from __future__ import annotations
from app.core.secret_guard import model_url, safe_json


import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlmodel import Session

from app.core.billing import BillingError
from app.core.db import User, get_session
from app.core import wallet

from . import edl as edl_mod
from . import market, service, skeleton
from .models import EditProject, EditRenderJob, RenderStatus

log = logging.getLogger(__name__)

# 逐镜生成用的档位。与 ad_studio 的分镜上限对齐，别在这里另立一套。
SHOT_MODEL = "wanx2.1-t2v-turbo"
SHOT_KIND = "t2v"
# TTS 模型**不要在这里另写一个值**。音色复刻的 target_model 必须与合成端完全一致，
# 否则复刻出来的音色合成时用不了。权威来源是 voice_library.api.TTS_MODEL，从那里引。
#
# 2026-08-01 实跑踩过：这里曾硬编码 cosyvoice-v1，结果云侧报
# 「current user api does not support http call」——v1 不支持 HTTP 调用，
# 整单配音失败（钱自动退了、片子照出，但成了默片）。纯单测发现不了，只有真跑才暴露。
from app.tools.voice_library.api import TTS_MODEL      # noqa: E402

# **没有预置音色可用**。本系统的音色一律来自用户自己复刻（voice-enrollment 返回的
# voice_id），桌面端 autoProduce 干脆是「没选音色就报错不让往下走」。
# 2026-08-01 实跑踩过：这里曾默认填 cosyvoice-v1 的预置名 longxiaochun，
# 在 v3.5 下云侧回 418「请检查您的账户」——白跑一次请求。
#
# 一键成片的口径是「声音是可选增强」，所以**没给 voice_id 就直接跳过配音**，
# 出一条带字幕的无声片，而不是拿个不存在的音色去碰运气。

# 单镜生成轮询：万相 turbo 档一般 30~90 秒，给到 5 分钟；超时按失败退款。
SHOT_POLL_INTERVAL = 5.0
SHOT_POLL_TIMEOUT = 300.0

MODE_WORKSHOP = "workshop"
MODE_IMITATE = "imitate"
MODE_MANUAL = "manual"


class OneTapError(Exception):
    """编排层的可预期失败（入参不合法、脚本生成不出来等），由端点转 4xx。"""


@dataclass
class OneTapParams:
    mode: str = MODE_WORKSHOP
    brief: str = ""             # workshop：产品/主题描述
    source_text: str = ""       # imitate：参考视频的口播原文
    script_text: str = ""       # manual：用户自己的稿子
    reference_title: str = ""   # imitate：参考视频标题，帮助风格解析
    template_id: int = 0
    industry_name: str = ""
    duration: int = 15          # 默认 15 秒：30 秒要 30 元，不能拿最贵的当默认
    voice_id: str = ""          # 来自音色库的复刻 voice_id；空 = 不配音（无预置音色可用）
    asset_ids: list[int] = field(default_factory=list)   # 自有素材，按顺序优先填镜头
    canvas: Optional[dict] = None

    def validate(self) -> None:
        if self.mode == MODE_WORKSHOP and len(self.brief.strip()) < 4:
            raise OneTapError("请先描述你的产品或主题（至少 4 个字）")
        if self.mode == MODE_IMITATE and len(self.source_text.strip()) < 20:
            raise OneTapError("参考视频的文案太短，至少 20 个字才能仿写")
        if self.mode == MODE_MANUAL and len(self.script_text.strip()) < 10:
            raise OneTapError("文案太短，至少 10 个字")
        if self.mode not in (MODE_WORKSHOP, MODE_IMITATE, MODE_MANUAL):
            raise OneTapError(f"未知的创作方式：{self.mode}")


def require_member(session: Session, user: User) -> None:
    """会员门禁。**免费用户一律不放行** —— 这条链路每镜 2.5 元是真金白银的云成本，
    不是可以免费试用的功能。

    口径：`user_level` 返回 guest / vip / svip，SVIP 天然包含 VIP，所以挡掉 guest 即可。
    会员过期会立即掉回 guest（见 billing.user_level），到期即停，不留缓冲。
    """
    from app.core.billing import user_level

    if user_level(session, user) == "guest":
        raise OneTapError("一键成片需开通会员后使用，请先开通全平台VIP")


def estimate(p: OneTapParams) -> dict:
    """出片前询价。**这是必经环节**，不是可选的友好提示。

    单镜文生视频 2.5 元，30 秒片子按 avg_shot_time 2.5 秒估要 12 镜 = 30 元 ——
    是全站最贵的一条链路（对比：配音几分钱、云渲染 0.6 元/分钟）。用户点下去之前
    必须看到这个数，否则就是"扣完才知道"，违反全站计费红线。

    估的是**上限**：自有素材顶掉的镜头不花钱，实际只会更少。
    """
    from app.tools.ad_studio.services.storyboard import MAX_SHOTS
    from app.tools.ai_proxy import pricing

    duration = max(5, min(int(p.duration or 15), 60))
    # 镜数口径与分镜 prompt 一致（prompts.storyboard_user 里也是 duration / 2.5）
    shots = max(1, min(round(duration / 2.5), MAX_SHOTS))
    # 自有素材按顺序顶掉前几镜，那几镜零成本
    ai_shots = max(0, shots - len(p.asset_ids))

    shot_unit, _ = pricing.estimate_gen(SHOT_KIND, SHOT_MODEL,
                                        {"size": "720*1280", "duration": 5})
    shots_cost = round(shot_unit * ai_shots, 4)
    # 口播字数按每秒 3.5 字估（与 ad_studio「每秒 3~4 汉字」同口径）
    # 没选音色就不配音，这一项为 0（与 _make_voice 的跳过逻辑保持一致）
    tts_cost = pricing.estimate_tts(int(duration * 3.5)) if (p.voice_id or "").strip() else 0.0
    render_cost = float(service.quote(duration).get("amount") or 0)
    # 脚本与分镜各一次 chat，金额是分位级，单列出来免得用户以为有隐藏收费
    text_cost = 0.05

    total = round(shots_cost + tts_cost + render_cost + text_cost, 2)
    return {
        "duration": duration,
        "shots": shots,
        "aiShots": ai_shots,
        "shotUnitPrice": shot_unit,
        "breakdown": {
            "script": text_cost,
            "shots": shots_cost,
            "voice": round(tts_cost, 4),
            "render": round(render_cost, 4),
        },
        "total": total,
        "note": f"按 {duration} 秒估 {shots} 个镜头；自有素材顶掉的镜头不计费，实际可能更少。"
                "单镜失败只退那一镜。",
    }


def start(session: Session, user: User, p: OneTapParams) -> EditRenderJob:
    """建工程与任务并返回。**此处不扣钱** —— 各阶段各扣各的，用户随时能看到花在哪。

    渲染那笔的预扣要等 EDL 成型、时长确定才能询价，所以放在编排末尾由
    `service.submit` 走既有逻辑，不在这里预支。
    """
    p.validate()
    from app.core.config import settings
    if (p.voice_id or "").strip() and not settings.synth_enabled:
        raise OneTapError("语音合成已关闭")
    require_member(session, user)
    if service.running_count(session, user.id) >= service.concurrency_limit(session, user):
        raise OneTapError("你还有成片任务在跑，等它完成再提交")

    # 余额前置拦截。没有这道闸，用户会先被扣掉脚本+分镜+前几镜，跑到中途余额见底，
    # 拿到一条缺镜头的片子还搞不清钱花哪了 —— 各阶段各自的 BillingError 挡不住这种。
    est = estimate(p)
    balance = wallet.total_balance(user)
    if balance < est["total"]:
        raise OneTapError(
            f"余额不足：本次预计 ¥{est['total']:.2f}（{est['aiShots']} 个镜头 AI 生成），"
            f"当前余额 ¥{balance:.2f}，请先充值")

    project = EditProject(
        user_id=user.id,
        title=(p.brief or p.script_text or "一键成片")[:40] or "一键成片",
        source="one_tap",
        edl="",
    )
    session.add(project)
    session.commit()
    session.refresh(project)

    job = EditRenderJob(
        project_id=project.id, user_id=user.id,
        status=RenderStatus.PENDING, stage="排队中",
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def start_background(job_id: int, user_id: int, p: OneTapParams) -> None:
    """把编排丢到后台。对齐 service.start_background：起不来必须显式失败，
    不能让任务悄悄消失（这里还没扣钱，所以只置失败、无需退款）。"""
    try:
        task = asyncio.create_task(_run(job_id, user_id, p))
    except RuntimeError as e:
        log.error("一键成片任务无法启动 job=%s：%s", job_id, e)
        _set(job_id, status=RenderStatus.FAILED, error=f"任务未能启动：{e}")
        raise OneTapError("任务启动失败，请重试") from e
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


_tasks: set[asyncio.Task] = set()


def _set(job_id: int, **fields) -> None:
    """更新任务字段。归档/进度这类写库失败不能反过来弄挂主流程。"""
    try:
        with get_session() as s:
            j = s.get(EditRenderJob, job_id)
            if not j:
                return
            for k, v in fields.items():
                setattr(j, k, v)
            s.add(j)
            s.commit()
    except Exception as e:  # noqa: BLE001
        log.warning("one_tap: 更新任务失败 job=%s：%s", job_id, e)


async def _run(job_id: int, user_id: int, p: OneTapParams) -> None:
    """整体兜底：任何逃逸异常都要把任务置为失败，否则前端会一直转圈。"""
    try:
        await _run_inner(job_id, user_id, p)
    except OneTapError as e:
        _set(job_id, status=RenderStatus.FAILED, stage="", error=str(e))
    except Exception as e:  # noqa: BLE001
        log.exception("one_tap: 编排异常 job=%s", job_id)
        _set(job_id, status=RenderStatus.FAILED, stage="", error=f"生成失败：{e}")


async def _run_inner(job_id: int, user_id: int, p: OneTapParams) -> None:
    record: dict[str, Any] = {"input": {
        "mode": p.mode, "brief": p.brief, "sourceText": p.source_text[:500],
        "templateId": p.template_id, "durationTarget": p.duration,
        "voiceId": p.voice_id, "assetIds": list(p.asset_ids),
    }}
    total_cost = 0.0
    refunded = 0.0

    _set(job_id, status=RenderStatus.RUNNING, stage="正在写脚本", progress=0.05)

    # ---- 1. 脚本 ----
    with get_session() as s:
        user = s.get(User, user_id)
        if not user:
            raise OneTapError("用户不存在")
        dna, voiceover, cost = await asyncio.to_thread(_make_script, s, user, p)
        total_cost += cost
    record["script"] = {"voiceover": voiceover}
    if not voiceover.strip():
        raise OneTapError("没能生成有效文案，请换个说法重试")

    # ---- 2. 分镜 ----
    _set(job_id, stage="正在拆分镜", progress=0.15)
    with get_session() as s:
        user = s.get(User, user_id)
        shots, cost = await asyncio.to_thread(_make_storyboard, s, user, voiceover, dna, p.duration)
        total_cost += cost
    if not shots:
        raise OneTapError("没能生成分镜，请重试")
    record["storyboard"] = shots

    # ---- 3. 逐镜画面 ----
    shot_log, shot_cost, shot_refund = await _make_shots(job_id, user_id, shots, p.asset_ids)
    total_cost += shot_cost
    refunded += shot_refund
    record["shots"] = shot_log
    if not any(x.get("assetId") for x in shot_log):
        raise OneTapError("所有镜头都没能生成，费用已退回，请稍后重试")

    # ---- 4. 配音 ----
    _set(job_id, stage="正在配音", progress=0.80)
    audio_asset_id, audio_seconds, cost = await _make_voice(user_id, voiceover, p.voice_id)
    total_cost += cost
    record["voice"] = {"voiceId": p.voice_id or DEFAULT_VOICE,
                       "assetId": audio_asset_id, "seconds": audio_seconds, "cost": cost}

    # ---- 5. 组 EDL ----
    _set(job_id, stage="正在拼装时间轴", progress=0.85)
    e = skeleton.from_storyboard(
        shots, canvas=p.canvas,
        audio_asset_id=audio_asset_id, audio_duration=audio_seconds,
        meta={"source": "one_tap", "mode": p.mode},
    )
    _fill_slots(e, shot_log)

    # ---- 6. 渲染 ----
    _set(job_id, stage="正在合成成片", progress=0.88)
    with get_session() as s:
        user = s.get(User, user_id)
        job = s.get(EditRenderJob, job_id)
        project = s.get(EditProject, job.project_id)
        project.edl = edl_mod.dump_json(e)
        project.duration = e.computed_duration()
        s.add(project)
        s.commit()
        # 复用既有渲染提交：询价 → 预扣 → 落 edl_snapshot。它自己会算渲染那笔钱。
        render_job = service.submit(s, user, project)
        render_cost = float(render_job.cost or 0)
    total_cost += render_cost

    # 渲染任务是独立一条 job；把编排这条标记为已交棒，前端跟着渲染 job 看进度。
    _set(job_id, status=RenderStatus.DONE, stage="已提交合成", progress=1.0,
         cost=round(total_cost, 4))
    service.start_background(render_job.id)

    record["render"] = {"jobId": render_job.id, "cost": render_cost}
    record["cost"] = {"total": round(total_cost, 4), "refunded": round(refunded, 4),
                      "net": round(total_cost - refunded, 4)}
    market.archive_run(job_id, record)


# ---------------------------------------------------------------- 各阶段

def _make_script(s: Session, user: User, p: OneTapParams) -> tuple[Optional[dict], str, float]:
    """→ (风格 DNA, 口播全文, 花费)。三种入口在这里收敛成同一个产物。"""
    from app.tools.ad_studio.services import script_gen, style_dna

    dna: Optional[dict] = None
    cost = 0.0

    if p.mode == MODE_MANUAL:
        return None, p.script_text.strip(), 0.0

    if p.mode == MODE_IMITATE:
        dna, _sk, c = style_dna.infer_dna_user(
            s, user, p.source_text.strip(), title=p.reference_title)
        cost += c
        script, c2 = script_gen.adapt_copy(s, user, p.source_text.strip(), dna)
        cost += c2
        return dna, str(script.get("voiceover") or "").strip(), cost

    script, c = script_gen.gen_ad_script(
        s, user, p.brief.strip(), p.industry_name, dna, duration_s=p.duration)
    cost += c
    segs = script.get("segments") or []
    text = "\n".join(str(x.get("voiceover") or "") for x in segs if isinstance(x, dict))
    return dna, text.strip(), cost


def _make_storyboard(s: Session, user: User, voiceover: str,
                     dna: Optional[dict], duration: int) -> tuple[list, float]:
    from app.tools.ad_studio.services import storyboard as sb
    shots, cost = sb.gen_storyboard(s, user, voiceover, dna, target_seconds=duration)
    return list(shots or []), float(cost or 0)


async def _make_shots(job_id: int, user_id: int, shots: list,
                      asset_ids: list[int]) -> tuple[list[dict], float, float]:
    """逐镜出画面。自有素材优先按顺序占位，不够的用 AI 生成。

    返回 (每镜记录, 总花费, 已退款)。**单镜失败只退这一镜**，不影响其它镜头。
    """
    out: list[dict] = []
    spent = 0.0
    refunded = 0.0
    spare = list(asset_ids)
    total = len(shots)

    for i, shot in enumerate(shots, start=1):
        base = 0.15 + 0.65 * (i - 1) / max(total, 1)
        _set(job_id, stage=f"正在生成第 {i}/{total} 个镜头", progress=round(base, 3))

        if spare:                       # 用户自己的素材，零成本
            aid = spare.pop(0)
            out.append({"seq": i, "status": "done", "assetId": aid, "source": "user", "cost": 0})
            continue

        prompt = str(shot.get("visual") or shot.get("subtitle") or "").strip()
        if not prompt:
            out.append({"seq": i, "status": "failed", "error": "这一镜没有画面提示词", "cost": 0})
            continue

        try:
            asset_id, cost = await _gen_one_shot(user_id, prompt)
            spent += cost
            out.append({"seq": i, "status": "done", "assetId": asset_id,
                        "source": "ai", "cost": cost, "prompt": prompt})
        except _ShotFailed as e:
            refunded += e.refunded
            out.append({"seq": i, "status": "failed", "error": str(e),
                        "cost": 0, "refunded": e.refunded > 0, "prompt": prompt})
            log.warning("one_tap: 第 %s 镜失败 job=%s：%s", i, job_id, e)

    return out, spent, refunded


class _ShotFailed(Exception):
    def __init__(self, msg: str, refunded: float = 0.0):
        super().__init__(msg)
        self.refunded = refunded


async def _gen_one_shot(user_id: int, prompt: str) -> tuple[int, float]:
    """一个镜头：预扣 → 提交 → 轮询 → 落地成素材 → 结算。失败当场退这一笔。"""
    from app.tools.ai_proxy import api as proxy_api, pricing

    params = {"size": "720*1280", "duration": 5}
    cost, title = pricing.estimate_gen(SHOT_KIND, SHOT_MODEL, params)

    with get_session() as s:
        try:
            txn = wallet.pre_consume(s, user_id, biz=SHOT_KIND, model=SHOT_MODEL,
                                     title=f"一键成片 · {title}", amount=cost,
                                     note=prompt[:200])
        except BillingError as e:
            raise _ShotFailed(f"余额不足：{e}") from e
        txn_id = txn.id

    def _submit() -> str:
        return proxy_api._submit_dashscope(
            pricing.KINDS[SHOT_KIND]["path"],
            {"model": SHOT_MODEL, "input": {"prompt": prompt}, "parameters": params})

    try:
        task_ref = await asyncio.to_thread(_submit)
    except Exception as e:  # noqa: BLE001
        _refund(txn_id, f"提交失败：{e}")
        raise _ShotFailed(f"提交失败：{e}", refunded=cost) from e

    deadline = time.monotonic() + SHOT_POLL_TIMEOUT
    while True:
        if time.monotonic() > deadline:
            _refund(txn_id, "生成超时")
            raise _ShotFailed("生成超时", refunded=cost)
        await asyncio.sleep(SHOT_POLL_INTERVAL)
        try:
            output = await asyncio.to_thread(proxy_api._query_dashscope_task, task_ref)
        except Exception as e:  # noqa: BLE001
            continue    # 查询抖动不算失败，等下一轮；真超时由 deadline 兜
        status = str(output.get("task_status") or "").upper()
        if status in ("SUCCEEDED", "SUCCESS"):
            break
        if status in ("FAILED", "CANCELED", "UNKNOWN"):
            msg = str(output.get("message") or "云侧生成失败")
            _refund(txn_id, msg)
            raise _ShotFailed(msg, refunded=cost)

    video, images = proxy_api._extract_urls(output)
    url = video or (images[0] if images else "")
    if not url:
        _refund(txn_id, "未取到产物直链")
        raise _ShotFailed("未取到产物直链", refunded=cost)

    # 临时直链 24h 失效，必须当场落地，否则隔天渲染找不到素材
    try:
        asset = await asyncio.to_thread(
            service.ingest_remote_asset, user_id, url, filename=f"shot.mp4", kind="video")
    except Exception as e:  # noqa: BLE001
        _refund(txn_id, f"素材落地失败：{e}")
        raise _ShotFailed(f"素材落地失败：{e}", refunded=cost) from e

    with get_session() as s:
        wallet.settle(s, txn_id, final_cost=cost)
    return int(asset["id"]), cost


def _refund(txn_id: int, reason: str) -> None:
    try:
        with get_session() as s:
            wallet.refund(s, txn_id, reason=reason[:200])
    except Exception as e:  # noqa: BLE001
        log.error("one_tap: 退款失败 txn=%s：%s", txn_id, e)


def _tts_once(user_id: int, text: str, voice: str) -> tuple[str, float]:
    """服务端直接调 TTS：预扣 → 请求 → 结算/退款。

    不能复用 `ai_proxy.api.proxy_tts` —— 那是带 `Depends(get_current_user)` 的 HTTP 端点，
    服务端内部调不了。这里照它的逻辑内联一份，**计费口径保持一致**（按字符数、
    失败全额退），改价目时两处要一起改。
    """
    import httpx

    from app.tools.ai_proxy import pricing
    from app.tools.ai_proxy.api import (CHAT_TIMEOUT, DASHSCOPE_BASE, TTS_PATH,
                                        _official_key)

    from app.core.config import settings
    if not settings.synth_enabled:
        raise OneTapError("语音合成已关闭")
    cost = pricing.estimate_tts(len(text))
    with get_session() as s:
        key = _official_key()
        try:
            txn = wallet.pre_consume(s, user_id, biz="tts", model=TTS_MODEL,
                                     title="一键成片 · 配音", amount=cost, note=text[:60])
        except BillingError as e:
            raise OneTapError(f"配音余额不足：{e}") from e
        txn_id = txn.id

    try:
        r = httpx.post(model_url(DASHSCOPE_BASE + TTS_PATH), timeout=CHAT_TIMEOUT,
                       headers={"Authorization": "Bearer " + key,
                                "Content-Type": "application/json"},
                       json={"model": TTS_MODEL, "input": {
                           "text": text, "voice": voice,
                           "format": "wav", "sample_rate": 24000}})
        data = safe_json(r)
        audio_url = (((data.get("output") or {}).get("audio") or {}).get("url"))
    except Exception as e:  # noqa: BLE001
        _refund(txn_id, "Model provider unavailable")
        raise OneTapError("Model provider unavailable") from None
    if r.status_code >= 400 or not audio_url:
        msg = "Model provider unavailable"
        _refund(txn_id, f"HTTP {r.status_code} {msg}"[:200])
        raise OneTapError(f"配音失败（{msg or r.status_code}），费用已退回")

    with get_session() as s:
        wallet.settle(s, txn_id)
    return audio_url, cost


async def _make_voice(user_id: int, text: str, voice_id: str) -> tuple[Optional[int], float, float]:
    """配音。失败不致命 —— 没有配音也能出一条带字幕的片子，比整单失败强。"""
    voice = (voice_id or "").strip()
    if not voice:
        # 没选音色 = 用户没打算配音。直接跳过，不花钱、不发无谓的请求。
        log.info("one_tap: 未指定音色，跳过配音，出无声带字幕成片")
        return None, 0.0, 0.0
    try:
        url, cost = await asyncio.to_thread(_tts_once, user_id, text, voice)
        asset = await asyncio.to_thread(
            service.ingest_remote_asset, user_id, url, filename="voiceover.wav", kind="audio")
        return int(asset["id"]), float(asset.get("duration") or 0), cost
    except Exception as e:  # noqa: BLE001
        log.warning("one_tap: 配音失败，改为无配音出片：%s", e)
        return None, 0.0, 0.0


def _fill_slots(e, shot_log: list[dict]) -> None:
    """把生成好的素材写回 EDL 的空占位槽。

    某镜失败时用**前一镜**的素材顶上：画面重复总好过整条片子出不来。
    第一镜就失败则用后面第一个成功的顶上。
    """
    ids = [x.get("assetId") for x in shot_log]
    last = next((i for i in ids if i), None)
    filled = []
    for aid in ids:
        if aid:
            last = aid
        filled.append(last)

    track = next((t for t in e.tracks if t.type == "video"), None)
    if track is None:
        return
    for clip, aid in zip(track.clips, filled):
        if aid:
            clip.assetId = aid
