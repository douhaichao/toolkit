"""Durable attachment preparation only. Does not perform AI or model billing."""

import asyncio
import json
import re
from datetime import datetime
from sqlmodel import select
from app.core.db import (
    User,
    OssUsage,
    WalletTransaction,
    EphemeralMediaRef,
    VideoInsightJob as Job,
    VideoInsightMediaPreparation as Preparation,
)
from app.core import oss_billing, wallet
from . import repository as repo, billing, media


def _public_result(result):
    public = {
        k: v for k, v in result.items() if k not in ("local_path", "attachment_id")
    }
    public["expires_at"] = repo.wire(result["expires_at"])
    public.setdefault("attachment_cost", 0)
    return public


def _checkpoint_result(user_id, reference, result):
    """Persist usable output before wallet settlement, including the native crash window."""
    prep_match = re.fullmatch(r"vi-preparation:(\d+)", reference)
    job_match = re.fullmatch(r"vi-job:(\d+):(\d+)", reference)
    with repo.get_session() as s:
        if prep_match:
            row = s.get(Preparation, int(prep_match[1]))
            if not row or row.user_id != user_id or row.status != "running":
                raise ValueError("媒体准备归属或状态已变化")
            row.result_json = repo.dump(_public_result(result))
            row.attachment_id = result.get("attachment_id")
        elif job_match:
            row = s.get(Job, int(job_match[1]))
            if not row or row.user_id != user_id or row.attempt_no != int(job_match[2]):
                raise ValueError("视频任务归属或尝试已变化")
            row.media_url = result["media_url"]
            row.duration_ms = result["duration_ms"]
            row.expires_at = result["expires_at"]
            row.title = str(result.get("title", "视频理解"))[:255]
        else:
            raise ValueError("未知附件流水引用")
        row.updated_at = datetime.utcnow()
        s.add(row)
        s.commit()


def recover_attachment(user_id, reference, *, completed=False):
    """Reconcile only this internal operation's quota and pending wallet holds.

    Call at startup before dispatching workers. A completed caller must first verify
    its durable media checkpoint. Settled legacy debits are never rewritten.
    """
    if not re.fullmatch(r"vi-(?:preparation:\d+|job:\d+:\d+)", reference):
        raise ValueError("未知附件流水引用")
    with repo.locked(f"attachment:{user_id}:{reference}"), repo.get_session() as s:
        tickets = s.exec(
            select(OssUsage).where(
                OssUsage.user_id == user_id,
                OssUsage.title == reference,
                OssUsage.kind == "video-insight",
                OssUsage.status == "used",
            )
        ).all()
        for ticket in tickets:
            if completed:
                oss_billing.settle(s, ticket.id)
            else:
                oss_billing.void(s, ticket.id)
        # charge_attachment commits pre_consume before inserting OssUsage. That
        # crash leaves no ticket at all, so reconcile the deterministic title too.
        pending = s.exec(
            select(WalletTransaction).where(
                WalletTransaction.user_id == user_id,
                WalletTransaction.biz == oss_billing.BIZ,
                WalletTransaction.title == reference,
                WalletTransaction.status == "pending",
            )
        ).all()
        for txn in pending:
            wallet.refund(s, txn.id, reason="视频媒体准备中断，未完成附件预扣退回")


def _valid_checkpoint(user_id, public):
    if not isinstance(public, dict) or type(public.get("duration_ms")) is not int:
        return False
    with repo.get_session() as s:
        ref = s.get(EphemeralMediaRef, public.get("file_id", ""))
    return bool(
        ref
        and ref.user_id == user_id
        and not ref.deleted
        and ref.expires_at > datetime.utcnow()
        and ref.duration_ms == public["duration_ms"] > 0
        and ref.media_url == public.get("media_url")
        and repo.wire(ref.expires_at) == public.get("expires_at")
    )


def recover_preparations():
    """Finish a durable validated output, or refund an interrupted preparation."""
    with repo.get_session() as s:
        ids = s.exec(
            select(Preparation.id).where(Preparation.status == "running")
        ).all()
    for preparation_id in ids:
        with repo.locked(f"preparation:{preparation_id}"):
            with repo.get_session() as s:
                row = s.get(Preparation, preparation_id)
                if not row or row.status != "running":
                    continue
                try:
                    public = json.loads(row.result_json)
                except (ValueError, TypeError):
                    public = {}
                user_id = row.user_id
            completed = _valid_checkpoint(user_id, public)
            recover_attachment(
                user_id, f"vi-preparation:{preparation_id}", completed=completed
            )
            with repo.get_session() as s:
                row = s.get(Preparation, preparation_id)
                row.status = "success" if completed else "failed"
                row.error = (
                    ""
                    if completed
                    else "媒体准备中断，未完成的附件预扣已退回；请重新准备"
                )
                if not completed:
                    row.result_json = "{}"
                row.updated_at = datetime.utcnow()
                s.add(row)
                s.commit()


def create_preparation(user_id, request_id, source, quote_id):
    with repo.locked(f"user:{user_id}"), repo.get_session() as s:
        old = s.exec(
            select(Preparation).where(
                Preparation.user_id == user_id, Preparation.request_id == request_id
            )
        ).first()
        if old:
            previous = json.loads(old.source_json)
            previous.pop("_quote_id", None)
            if previous != source:
                raise ValueError("请求标识已用于不同输入")
            return {"id": old.id, "status": old.status}
        billing.validate_quote(user_id, quote_id, source, "media")
        row = Preparation(
            user_id=user_id,
            request_id=request_id,
            source_json=repo.dump({**source, "_quote_id": quote_id}),
        )
        s.add(row)
        s.commit()
        s.refresh(row)
        return {"id": row.id, "status": "pending"}


def get_preparation(user_id, preparation_id):
    with repo.get_session() as s:
        row = s.get(Preparation, preparation_id)
    if not row or row.user_id != user_id:
        return None
    return {
        "id": row.id,
        "status": row.status,
        "error": row.error,
        **json.loads(row.result_json),
    }


async def prepare_source(user_id, source, reference):
    if source["source_kind"] == "upload":
        return await media.prepare_file(user_id, source["file_id"])
    from app.tools import registry
    from app.pipeline.exporter import export
    from app.tools.video_rewrite.api import _put_ephemeral, _ephemeral_use_mount

    with repo.get_session() as s:
        user = s.get(User, user_id)
    media.validate_source(user, source)
    resolved = await registry.get_resolver(source["platform"])(source["url"])
    path = await export(resolved)  # Shared resolver cache; never delete this source.
    await asyncio.to_thread(media.probe_duration, path)
    if path.stat().st_size > media.settings.media_max_mb * 1024 * 1024:
        raise ValueError("视频文件过大")
    title = reference[:120]
    with repo.locked(f"attachment:{user_id}:{reference}"), repo.get_session() as s:
        from app.core.db import VideoInsightQuote

        quote = s.get(VideoInsightQuote, source["_quote_id"])
        ceiling = json.loads(quote.snapshot_json)["attachment_max"]
        if oss_billing.price_per_use() > ceiling:
            raise ValueError("附件价格已变更，请重新报价")
        ticket = s.exec(
            select(OssUsage).where(
                OssUsage.user_id == user_id,
                OssUsage.title == title,
                OssUsage.status == "used",
            )
        ).first()
        if ticket is None:
            ticket = oss_billing.charge_attachment(
                s, s.get(User, user_id), kind="video-insight", title=title
            )
        ticket_id = ticket.id
    prepared = None
    try:
        result = await asyncio.to_thread(_put_ephemeral, path, path.suffix)
        ref = media.register_upload(
            user_id,
            name=result["name"],
            url=result["url"],
            size=path.stat().st_size,
            storage_kind="mount" if _ephemeral_use_mount() else "oss",
        )
        prepared = await media.prepare_file(user_id, ref["file_id"])
        prepared.update(
            title=resolved.title, attachment_cost=ticket.amount, attachment_id=ticket_id
        )
        _checkpoint_result(user_id, reference, prepared)
        with repo.get_session() as s:
            oss_billing.settle(s, ticket_id)
        return prepared
    except BaseException:
        with repo.get_session() as s:
            oss_billing.void(s, ticket_id)
        if prepared:
            media.release_local_copy(prepared["local_path"])
        raise


async def run_preparation(preparation_id):
    with repo.get_session() as s:
        row = s.get(Preparation, preparation_id)
        if not row or row.status != "pending":
            return
        row.status = "running"
        row.updated_at = datetime.utcnow()
        s.add(row)
        s.commit()
        user_id = row.user_id
        source = json.loads(row.source_json)
    result = None
    try:
        result = await prepare_source(
            user_id, source, f"vi-preparation:{preparation_id}"
        )
        public = _public_result(result)
        with repo.get_session() as s:
            row = s.get(Preparation, preparation_id)
            row.status = "success"
            row.result_json = repo.dump(public)
            row.attachment_id = result.get("attachment_id")
            s.add(row)
            s.commit()
    except BaseException:
        with repo.get_session() as s:
            row = s.get(Preparation, preparation_id)
            row.status = "failed"
            row.error = "媒体准备失败或中断，请重新准备"
            s.add(row)
            s.commit()
    finally:
        if result:
            media.release_local_copy(result["local_path"])
