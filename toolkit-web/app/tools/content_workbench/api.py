"""AI 爆款内容工作台（工具 id: content-workbench，路由 /api/wb/*）。

链接/文本导入、我的内容池、体裁模板 AI 改写（single 改写 / fusion 融合 / imitate 仿写）、
版本链二次创作（微调/转体裁）、我的创作。网页端菜单已下线，桌面端「爆款工作台」仍在用。

「今日热点」已停用，不再采集热榜。/hot 与 /hot/quote 保留空实现，
只为兼容已发布的老版桌面端。

合规硬约束（对照 openspec change add-content-workbench-mvp design D7）：
- 本模块无任何定时任务；对内容平台的请求全部由用户前台动作触发；
- 素材必有属主：所有查询强制 user_id 过滤，越权一律 404；
- 不存平台视频直链、不落视频文件；提取文案用时重新解析、用完即弃；
- 链接导入限频（wb_import_daily_limit 次/人/日）。
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlmodel import select

from app.core import settings_store as store
from app.core.auth import get_current_user, require_admin
from app.core.config import settings
from app.core.db import (User, WbCreation, WbCreationVersion, WbItem, WbStyleCard,
                         WbTemplate, get_session)
from app.tools.content_workbench import prompts

log = logging.getLogger("content_workbench")
router = APIRouter(prefix="/api/wb", tags=["content-workbench"])

# 通用工作台只复用当前开放的四个平台，不承担个人中心专属工具的执行。
_TOOL_BY_PLATFORM = {"xhs": "xhs", "douyin": "douyin",
                     "bilibili": "bilibili", "kuaishou": "kuaishou"}


def _ordinary_link(text: str, expected_platform: str | None = None) -> tuple[str, str]:
    """Check the source at each boundary, including queued jobs and old records."""
    from app.tools import registry
    detected = registry.public_download_input(text)
    if (not detected or detected[0] not in _TOOL_BY_PLATFORM
            or (expected_platform is not None and detected[0] != expected_platform)):
        raise HTTPException(422, "暂不支持该平台链接，可改用「粘贴文本」导入")
    return detected


def _item_out(it: WbItem) -> dict:
    return {"id": it.id, "platform": it.platform, "source_url": it.source_url,
            "title": it.title, "author_name": it.author_name, "cover_url": it.cover_url,
            "content_text": it.content_text, "text_status": it.text_status,
            "text_error": it.text_error, "source_channel": it.source_channel,
            "created_at": str(it.created_at)}


def _get_own_item(s, user: User, item_id: int) -> WbItem:
    it = s.get(WbItem, item_id)
    if not it or it.user_id != user.id:
        raise HTTPException(404, "素材不存在")   # 越权不泄露存在性
    return it


def _import_limit_guard(s, user: User) -> None:
    limit = int(store.get_float("wb_import_daily_limit", float(settings.wb_import_daily_limit)))
    if limit <= 0:
        return
    day0 = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    n = s.exec(select(func.count(WbItem.id)).where(
        WbItem.user_id == user.id, WbItem.source_channel == "user_import",
        WbItem.created_at >= day0)).one()
    if int(n if not isinstance(n, tuple) else n[0]) >= limit:
        raise HTTPException(429, f"今日链接导入次数已用完（{limit} 次/日），明天再来或改用「粘贴文本」导入")


def _vip_guard_for_extract(user: User) -> None:
    """提取文案（服务端本机 ASR）与「视频转文本」同口径：会员功能。"""
    from app.core import billing
    with get_session() as s:
        if not user.is_admin and not billing.has_all_vip(s, user.id):
            raise HTTPException(403, "提取文案为会员功能，请先开通会员（也可手动粘贴文案正文）")


def _item_set(item_id: int, **fields) -> None:
    with get_session() as s:
        it = s.get(WbItem, item_id)
        if not it:
            return
        for k, v in fields.items():
            setattr(it, k, v)
        s.add(it); s.commit()


async def _run_extract_text(item_id: int, source_url: str, platform: str) -> None:
    """后台提取文案：重新解析拿新鲜直链 → 下载 → 本机 ASR 转写 → 写回；不留视频文件。"""
    from app.tools import registry
    from app.tools.video_rewrite import asr, storage
    from app.pipeline.exporter import export, cached_path
    path = None
    pre_cached = False
    try:
        _, source_url = _ordinary_link(source_url, platform)
        resolver = registry.get_resolver(_TOOL_BY_PLATFORM[platform])
        if not resolver:
            raise RuntimeError("该平台暂不支持提取文案")
        v = await resolver(source_url)
        pre_cached = cached_path(v.export_id) is not None
        path = await export(v)
        loop = asyncio.get_running_loop()
        text = await loop.run_in_executor(asr.EXECUTOR, asr.transcribe_file, str(path), None)
    except Exception as e:  # noqa: BLE001
        _item_set(item_id, text_status="failed", text_error=str(e)[:250])
        return
    finally:
        if path is not None and not pre_cached:
            storage._unlink_quietly(Path(path))   # 只删本次为提取而新下的文件（不留视频）
    if (text or "").strip():
        _item_set(item_id, text_status="done", content_text=text.strip(), text_error="")
    else:
        _item_set(item_id, text_status="failed", text_error="未识别到文本（可能是纯音乐/无口播视频）")


# ---------- 配置引导（前端 bootstrap） ----------

@router.get("/config")
def wb_config(user: User = Depends(get_current_user)):
    from app.tools.ai_proxy.chat_service import allowed_chat_models
    return {
        "models": allowed_chat_models(),
        "default_model": store.get_str("wb_default_chat_model", settings.wb_default_chat_model) or "qwen-plus",
        "hot_enabled": False,   # 今日热点通道已停用，见模块 docstring
        "import_daily_limit": int(store.get_float("wb_import_daily_limit", float(settings.wb_import_daily_limit))),
    }


# ---------- 今日热点（数据商通道已停用；下面两个接口仅兼容老版桌面端） ----------

@router.get("/hot")
def wb_hot(user: User = Depends(get_current_user)):
    """通道已停用，恒返回空。老版桌面端据此把「今日热点」Tab 显示为「暂未开放」。"""
    return {"enabled": False, "items": []}


class HotQuoteIn(BaseModel):
    title: str
    summary: str = ""
    source: str = ""
    url: str = ""


@router.post("/hot/quote")
def wb_hot_quote(body: HotQuoteIn, user: User = Depends(get_current_user)):
    """一键引用：把热点复制为当前用户的素材条目（合规：热点榜单不落库，引用产物有属主）。"""
    title = (body.title or "").strip()
    if not title:
        raise HTTPException(400, "热点标题不能为空")
    summary = (body.summary or "").strip()
    with get_session() as s:
        it = WbItem(user_id=user.id, platform="news", source_url=(body.url or "")[:1024],
                    title=title[:512], author_name=(body.source or "")[:100],
                    content_text=summary or title, text_status="done", source_channel="hot_ref")
        s.add(it); s.commit(); s.refresh(it)
        return {"item": _item_out(it)}


# ---------- 导入（通道 D：链接 / 文本） ----------

class ImportUrlIn(BaseModel):
    url: str
    extract_text: bool = False


@router.post("/import/url")
async def wb_import_url(body: ImportUrlIn, user: User = Depends(get_current_user)):
    """链接导入：识别平台 → 既有解析器取标题/作者/封面 → 只存元数据（不存直链、不落文件）。"""
    from app.tools import registry
    from app.resolve.resolver import CookieExpired
    platform, url = _ordinary_link(body.url)
    extract_note = ""
    with get_session() as s:
        # 幂等：同用户同链接返回既有条目
        existed = s.exec(select(WbItem).where(
            WbItem.user_id == user.id, WbItem.source_url == url[:1024])).first()
        if existed:
            return {"item": _item_out(existed), "existed": True}
        _import_limit_guard(s, user)
    resolver = registry.get_resolver(_TOOL_BY_PLATFORM[platform])
    if not resolver:
        raise HTTPException(422, "暂不支持该平台链接，可改用「粘贴文本」导入")
    try:
        v = await resolver(url)
    except CookieExpired as e:
        raise HTTPException(503, f"解析服务暂不可用：{e}") from e
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, f"解析失败（{str(e)[:120]}），可改用「粘贴文本」导入") from e
    with get_session() as s:
        it = WbItem(user_id=user.id, platform=platform, source_url=url[:1024],
                    title=(v.title or url)[:512], author_name=(v.nickname or "")[:100],
                    cover_url=(v.cover or "")[:1024], source_channel="user_import")
        if body.extract_text:
            from app.tools.video_rewrite import asr
            from app.core import billing
            ok, reason = asr.available()
            vip = user.is_admin or billing.has_all_vip(s, user.id)
            if ok and vip:
                it.text_status = "extracting"
            else:
                extract_note = reason if not ok else "提取文案为会员功能，导入成功但未提取（可开通会员后重试）"
        s.add(it); s.commit(); s.refresh(it)
        item_id = it.id
        out = _item_out(it)
    if out["text_status"] == "extracting":
        asyncio.create_task(_run_extract_text(item_id, url, platform))
    return {"item": out, "existed": False, "extract_note": extract_note}


class ImportTextIn(BaseModel):
    title: str
    content: str
    platform: str = "manual"


@router.post("/import/text")
def wb_import_text(body: ImportTextIn, user: User = Depends(get_current_user)):
    """文本导入：手动粘贴标题+正文，零外部调用、零计费（解析失败/无解析器平台的兜底）。"""
    title = (body.title or "").strip()
    content = (body.content or "").strip()
    if not title or not content:
        raise HTTPException(400, "标题与文案正文均不能为空")
    with get_session() as s:
        it = WbItem(user_id=user.id, platform="manual", title=title[:512],
                    content_text=content[:60000], text_status="done", source_channel="manual")
        s.add(it); s.commit(); s.refresh(it)
        return {"item": _item_out(it)}


# ---------- 内容池 ----------

@router.get("/items")
def wb_items(platform: str = "", keyword: str = "", page: int = 1, page_size: int = 20,
             user: User = Depends(get_current_user)):
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    with get_session() as s:
        cond = [WbItem.user_id == user.id]
        if platform.strip():
            cond.append(WbItem.platform == platform.strip())
        if keyword.strip():
            kw = f"%{keyword.strip()}%"
            cond.append(WbItem.title.like(kw))  # type: ignore[attr-defined]
        total = s.exec(select(func.count(WbItem.id)).where(*cond)).one()
        total = int(total if not isinstance(total, tuple) else total[0])
        rows = s.exec(select(WbItem).where(*cond).order_by(WbItem.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
        return {"items": [_item_out(r) for r in rows], "total": total}


@router.get("/items/{item_id}")
def wb_item_detail(item_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        return {"item": _item_out(_get_own_item(s, user, item_id))}


@router.delete("/items/{item_id}")
def wb_item_delete(item_id: int, user: User = Depends(get_current_user)):
    """物理删除（留存最小化）；创作任务因素材快照不受影响。"""
    with get_session() as s:
        it = _get_own_item(s, user, item_id)
        s.delete(it); s.commit()
        return {"ok": True}


@router.post("/items/{item_id}/extract-text")
async def wb_extract_text(item_id: int, user: User = Depends(get_current_user)):
    """提取文案（会员，免费）：重新解析拿新鲜直链 → 本机 ASR 转写 → 写回 content_text。

    async def 是必须的：asyncio.create_task 需要运行中的事件循环（同步端点跑在线程池里没有）。
    """
    from app.tools.video_rewrite import asr
    _vip_guard_for_extract(user)
    ok, reason = asr.available()
    if not ok:
        raise HTTPException(503, reason)
    with get_session() as s:
        it = _get_own_item(s, user, item_id)
        _ordinary_link(it.source_url, it.platform)
        if not it.source_url or it.platform not in _TOOL_BY_PLATFORM:
            raise HTTPException(400, "该素材不是可提取的链接视频（可直接编辑粘贴文案）")
        if it.text_status == "extracting":
            raise HTTPException(409, "正在提取中，请稍候")
        it.text_status = "extracting"
        it.text_error = ""
        s.add(it); s.commit()
        url, platform = it.source_url, it.platform
    asyncio.create_task(_run_extract_text(item_id, url, platform))
    return {"ok": True, "text_status": "extracting"}


# ---------- 体裁模板 ----------

def _rules(t: WbTemplate) -> dict:
    try:
        return json.loads(t.output_rules_json or "{}")
    except Exception:  # noqa: BLE001
        return {}


@router.get("/templates")
def wb_templates(user: User = Depends(get_current_user)):
    """用户侧模板列表：不含 template_text 原文（Prompt 是平台资产，服务端组装）。"""
    with get_session() as s:
        rows = s.exec(select(WbTemplate).where(WbTemplate.status == "on")
                      .order_by(WbTemplate.sort)).all()
        return {"templates": [{"key": t.key, "name": t.name, "output_rules": _rules(t)} for t in rows]}


@router.get("/admin/templates")
def wb_admin_templates(admin: User = Depends(require_admin)):
    with get_session() as s:
        rows = s.exec(select(WbTemplate).order_by(WbTemplate.sort)).all()
        return {"templates": [{"id": t.id, "key": t.key, "name": t.name,
                               "template_text": t.template_text,
                               "output_rules_json": t.output_rules_json,
                               "status": t.status, "sort": t.sort} for t in rows]}


class TemplateUpdateIn(BaseModel):
    name: str | None = None
    template_text: str | None = None
    output_rules_json: str | None = None
    status: str | None = None
    sort: int | None = None


@router.put("/admin/templates/{tid}")
def wb_admin_template_update(tid: int, body: TemplateUpdateIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        t = s.get(WbTemplate, tid)
        if not t:
            raise HTTPException(404, "模板不存在")
        if body.output_rules_json is not None:
            try:
                json.loads(body.output_rules_json or "{}")
            except Exception as e:  # noqa: BLE001
                raise HTTPException(400, "output_rules_json 不是合法 JSON") from e
        for k in ("name", "template_text", "output_rules_json", "sort"):
            v = getattr(body, k)
            if v is not None:
                setattr(t, k, v)
        if body.status in ("on", "off"):
            t.status = body.status
        s.add(t); s.commit()
        return {"ok": True}


# ---------- AI 生成（体裁 × 模式 × 素材，钱包按 tokens 计费） ----------

MODES = ("single", "fusion", "imitate")


def _load_template(s, key: str) -> WbTemplate:
    t = s.exec(select(WbTemplate).where(WbTemplate.key == key, WbTemplate.status == "on")).first()
    if not t:
        raise HTTPException(400, "体裁模板不存在或已停用")
    return t


def _snapshot(items: list[WbItem]) -> list[dict]:
    return [{"title": it.title, "content": it.content_text, "platform": it.platform} for it in items]


def _pick_model(model: str) -> str:
    return (model or "").strip() or store.get_str(
        "wb_default_chat_model", settings.wb_default_chat_model) or "qwen-plus"


def _load_style(s, style_id: int) -> WbStyleCard:
    """加载风格卡（生成用）：必须存在且已上架——匿名化约束下用户只持有 id，服务端兜底校验。"""
    c = s.get(WbStyleCard, int(style_id))
    if not c or c.status != "published":
        raise HTTPException(400, "所选风格不可用（可能已下架），请重新选择")
    return c


def _chat_generate(s, user: User, template: WbTemplate, mode: str, model: str,
                   user_prompt: str, style: WbStyleCard | None = None) -> tuple[dict, dict]:
    """调用 chat 计费内核（402/502 直接抛出）。返回 (结构化内容, 原始结果含 cost/tokens)。

    style 传入时把 skill_prompt 注入 system（三层组装的风格 Skill 位）。
    注意：钱包函数内部有自己的提交节奏，所以「先生成、后落任务/版本」——失败时不留半截记录。
    """
    from app.tools.ai_proxy.chat_service import chat_complete
    system = prompts.SYSTEM_BASE + ("\n\n" + style.skill_prompt if style else "")
    r = chat_complete(s, user, model=model, system=system, user_text=user_prompt,
                      note=f"{template.name} · {mode}",
                      title=f"爆款工作台 · {template.name}")
    return prompts.parse_output(r["content"]), r


def _save_version(s, creation_id: int, template: WbTemplate, content: dict, r: dict,
                  model: str, parent_id: int | None = None, instruction: str = "",
                  style_id: int | None = None) -> dict:
    ver = WbCreationVersion(creation_id=creation_id, parent_id=parent_id,
                            template_key=template.key, instruction=instruction[:500],
                            content_json=json.dumps(content, ensure_ascii=False),
                            model=model, total_tokens=r["total_tokens"], cost=r["cost"],
                            status="done", style_id=style_id)
    s.add(ver); s.commit(); s.refresh(ver)
    out = _version_out(ver)
    out["total_balance"] = r["total_balance"]
    return out


def _version_out(v: WbCreationVersion) -> dict:
    try:
        content = json.loads(v.content_json or "{}")
    except Exception:  # noqa: BLE001
        content = {"title": "", "body": v.content_json, "tags": []}
    return {"id": v.id, "creation_id": v.creation_id, "parent_id": v.parent_id,
            "template_key": v.template_key, "instruction": v.instruction,
            "content": content, "model": v.model, "total_tokens": v.total_tokens,
            "cost": v.cost, "status": v.status, "style_id": v.style_id,
            "created_at": str(v.created_at)}


def _attach_style_names(s, versions: list[dict]) -> None:
    """给版本回显匿名风格名（含已下架卡——历史可追溯）；只取卡名，不带任何博主信息。"""
    ids = {v["style_id"] for v in versions if v.get("style_id")}
    if not ids:
        return
    names = {c.id: c.name for c in s.exec(select(WbStyleCard).where(WbStyleCard.id.in_(ids))).all()}  # type: ignore[attr-defined]
    for v in versions:
        if v.get("style_id"):
            v["style_name"] = names.get(v["style_id"], "")


class CreationIn(BaseModel):
    item_ids: list[int]
    template_key: str
    mode: str = "single"
    topic: str = ""
    extra_instruction: str = ""
    model: str = ""
    style_id: int | None = None   # M2 风格卡（与 imitate 互斥）


@router.post("/creations")
def wb_create(body: CreationIn, user: User = Depends(get_current_user)):
    mode = (body.mode or "single").strip()
    if mode not in MODES:
        raise HTTPException(400, "未知创作模式")
    ids = [int(i) for i in (body.item_ids or [])][:10]
    if not ids:
        raise HTTPException(400, "请先选择素材")
    if mode == "single" and len(ids) != 1:
        raise HTTPException(400, "单条改写模式请选择 1 条素材")
    if mode == "fusion" and len(ids) < 2:
        raise HTTPException(400, "融合创作请选择至少 2 条素材")
    if mode == "imitate":
        if body.style_id:
            raise HTTPException(400, "仿写模式与风格卡不可同时使用（仿写以所选素材为风格骨架）")
        if len(ids) > 2:
            raise HTTPException(400, "仿写模式最多选 2 条素材（第 1 条=风格骨架，第 2 条=信息源）")
        if len(ids) == 1 and not (body.topic or "").strip():
            raise HTTPException(400, "仿写模式请填写「我的新主题」，或再选 1 条素材作为信息源")

    with get_session() as s:
        items = [_get_own_item(s, user, i) for i in ids]
        for it in items:
            if not (it.content_text or "").strip():
                raise HTTPException(400, f"素材「{(it.title or '')[:20]}」还没有文案正文，请先提取文案或粘贴正文")
        template = _load_template(s, (body.template_key or "").strip())
        model = _pick_model(body.model)
        snapshot = _snapshot(items)
        topic = (body.topic or "").strip()[:200]
        extra = (body.extra_instruction or "").strip()[:1000]
        style = _load_style(s, body.style_id) if body.style_id else None
        user_prompt = prompts.build_generate(template.template_text, snapshot, mode,
                                             topic=topic, extra=extra)
        # 先生成、后落任务：402（余额不足）/502（调用失败已退款）时不留空任务
        content, r = _chat_generate(s, user, template, mode, model, user_prompt, style=style)
        creation = WbCreation(user_id=user.id, mode=mode, topic=topic, extra_instruction=extra,
                              items_snapshot_json=json.dumps(snapshot, ensure_ascii=False))
        s.add(creation); s.commit(); s.refresh(creation)
        ver = _save_version(s, creation.id, template, content, r, model,
                            style_id=style.id if style else None)
        return {"creation": _creation_out(creation, s), "version": ver}


def _creation_out(c: WbCreation, s=None, with_versions: bool = False) -> dict:
    out = {"id": c.id, "mode": c.mode, "topic": c.topic,
           "extra_instruction": c.extra_instruction, "created_at": str(c.created_at)}
    try:
        out["items_snapshot"] = json.loads(c.items_snapshot_json or "[]")
    except Exception:  # noqa: BLE001
        out["items_snapshot"] = []
    if with_versions and s is not None:
        vers = s.exec(select(WbCreationVersion).where(WbCreationVersion.creation_id == c.id)
                      .order_by(WbCreationVersion.id)).all()
        out["versions"] = [_version_out(v) for v in vers]
    return out


@router.get("/creations")
def wb_creations(page: int = 1, page_size: int = 20, user: User = Depends(get_current_user)):
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    with get_session() as s:
        total = s.exec(select(func.count(WbCreation.id)).where(WbCreation.user_id == user.id)).one()
        total = int(total if not isinstance(total, tuple) else total[0])
        rows = s.exec(select(WbCreation).where(WbCreation.user_id == user.id)
                      .order_by(WbCreation.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
        out = []
        for c in rows:
            d = _creation_out(c)
            last = s.exec(select(WbCreationVersion).where(WbCreationVersion.creation_id == c.id)
                          .order_by(WbCreationVersion.id.desc()).limit(1)).first()
            if last:
                lv = _version_out(last)
                d["latest"] = {"template_key": lv["template_key"],
                               "title": lv["content"].get("title") or (lv["content"].get("body") or "")[:40]}
            total_cost = s.exec(select(func.coalesce(func.sum(WbCreationVersion.cost), 0.0))
                                .where(WbCreationVersion.creation_id == c.id)).one()
            d["total_cost"] = float(total_cost if not isinstance(total_cost, tuple) else total_cost[0])
            d["version_count"] = len(s.exec(select(WbCreationVersion.id)
                                            .where(WbCreationVersion.creation_id == c.id)).all())
            out.append(d)
        return {"creations": out, "total": total}


def _get_own_creation(s, user: User, cid: int) -> WbCreation:
    c = s.get(WbCreation, cid)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "创作不存在")
    return c


@router.get("/creations/{cid}")
def wb_creation_detail(cid: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        c = _get_own_creation(s, user, cid)
        out = _creation_out(c, s, with_versions=True)
        _attach_style_names(s, out.get("versions") or [])
        return {"creation": out}


@router.delete("/creations/{cid}")
def wb_creation_delete(cid: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        c = _get_own_creation(s, user, cid)
        for v in s.exec(select(WbCreationVersion).where(WbCreationVersion.creation_id == c.id)).all():
            s.delete(v)
        s.delete(c); s.commit()
        return {"ok": True}


class RefineIn(BaseModel):
    parent_version_id: int
    instruction: str
    model: str = ""


@router.post("/creations/{cid}/refine")
def wb_refine(cid: int, body: RefineIn, user: User = Depends(get_current_user)):
    """对话式微调：父版本全文 + 修改指令 → 新版本（挂父版本下，体裁不变）。"""
    instruction = (body.instruction or "").strip()
    if not instruction:
        raise HTTPException(400, "请填写修改要求")
    with get_session() as s:
        c = _get_own_creation(s, user, cid)
        parent = s.get(WbCreationVersion, int(body.parent_version_id))
        if not parent or parent.creation_id != c.id:
            raise HTTPException(404, "版本不存在")
        template = _load_template(s, parent.template_key)
        model = _pick_model(body.model)
        # 微调继承父版本风格：卡已下架则明确报错（不静默漂移风格）
        style = None
        if parent.style_id:
            card = s.get(WbStyleCard, parent.style_id)
            if not card or card.status != "published":
                raise HTTPException(400, "该版本使用的风格已下架，无法继续微调；可用「转体裁」换个风格重新生成")
            style = card
        prev = _version_out(parent)["content"]
        user_prompt = prompts.build_refine(template.template_text, prev, instruction)
        content, r = _chat_generate(s, user, template, c.mode, model, user_prompt, style=style)
        ver = _save_version(s, c.id, template, content, r, model,
                            parent_id=parent.id, instruction=instruction,
                            style_id=parent.style_id)
        return {"version": ver}


class ConvertIn(BaseModel):
    template_key: str
    parent_version_id: int | None = None
    model: str = ""
    style_id: int | None = None   # None=沿用被转版本的风格；0=去掉风格；>0=换用该风格卡


@router.post("/creations/{cid}/convert")
def wb_convert(cid: int, body: ConvertIn, user: User = Depends(get_current_user)):
    """一键转体裁：同素材快照 + 新体裁模板 → 新版本（parent 指向被转版本，便于追溯）。"""
    with get_session() as s:
        c = _get_own_creation(s, user, cid)
        template = _load_template(s, (body.template_key or "").strip())
        parent = None
        if body.parent_version_id:
            p = s.get(WbCreationVersion, int(body.parent_version_id))
            if p and p.creation_id == c.id:
                parent = p
        try:
            snapshot = json.loads(c.items_snapshot_json or "[]")
        except Exception:  # noqa: BLE001
            snapshot = []
        if not snapshot:
            raise HTTPException(400, "该创作无素材快照，无法转体裁")
        # 风格：None=沿用被转版本；0=去掉；>0=换风格卡（imitate 任务不叠加风格卡）
        effective_style_id = body.style_id if body.style_id is not None \
            else (parent.style_id if parent else None)
        if c.mode == "imitate" and effective_style_id:
            raise HTTPException(400, "仿写任务以素材为风格骨架，不可叠加风格卡")
        style = _load_style(s, effective_style_id) if effective_style_id else None
        model = _pick_model(body.model)
        user_prompt = prompts.build_generate(template.template_text, snapshot, c.mode,
                                             topic=c.topic, extra=c.extra_instruction)
        content, r = _chat_generate(s, user, template, c.mode, model, user_prompt, style=style)
        ver = _save_version(s, c.id, template, content, r, model,
                            parent_id=parent.id if parent else None,
                            instruction=f"转体裁：{template.name}",
                            style_id=style.id if style else None)
        return {"version": ver}
