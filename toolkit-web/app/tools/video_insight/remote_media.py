"""Prepare model-readable remote media with bounded streaming OSS transfer."""
from __future__ import annotations

import asyncio
import json
import re
import secrets
from datetime import datetime, timedelta
from pathlib import PurePosixPath

from fastapi import HTTPException
from sqlmodel import select

from app.core import oss_billing
from app.core.db import EphemeralMediaRef, OssUsage, User, VideoInsightQuote
from . import media, media_preparation, repository as repo
from .remote_metadata import RemoteMediaError, probe_remote_metadata
from .remote_resolver import resolve_remote_link
from .remote_transfer import transfer_remote_media, delete_transferred_object, GUIDANCE as TRANSFER_GUIDANCE


def _discard_checkpoint(user_id, reference, prepared, file_id):
    """Clear only the checkpoint produced by this failed preparation."""
    from app.core.db import VideoInsightJob, VideoInsightMediaPreparation
    with repo.get_session() as session:
        ref = session.get(EphemeralMediaRef, file_id) if file_id else None
        if ref and ref.user_id == user_id:
            ref.expires_at = datetime.utcnow() - timedelta(seconds=1)
            ref.media_url = ''
            session.add(ref)
        if reference.startswith('vi-job:'):
            _, job_id, attempt = reference.split(':')
            job = session.get(VideoInsightJob, int(job_id))
            if job and job.user_id == user_id and job.attempt_no == int(attempt) and job.media_url == prepared['media_url']:
                job.media_url = ''
                job.duration_ms = 0
                job.expires_at = None
                job.title = ''
                session.add(job)
        else:
            prep = session.get(VideoInsightMediaPreparation, int(reference.split(':')[1]))
            if prep and prep.user_id == user_id and json.loads(prep.result_json or '{}').get('media_url') == prepared['media_url']:
                prep.result_json = '{}'
                prep.attachment_id = None
                session.add(prep)
        session.commit()


async def prepare_remote_source(user_id: int, source: dict, reference: str) -> dict:
    try:
        return await _prepare_remote_source(user_id, source, reference)
    except (HTTPException, RemoteMediaError):
        raise
    except Exception:
        raise RemoteMediaError('remote_source_unavailable') from None


async def _prepare_remote_source(user_id: int, source: dict, reference: str) -> dict:
    if not re.fullmatch(r'vi-(?:preparation:\d+|job:\d+:\d+)', reference):
        raise RemoteMediaError('remote_reference_invalid')
    if source['source_kind'] == 'upload':
        # Ownership, expiry and completed-upload checks precede all network access.
        row = media.resolve_owned_file(user_id, source['file_id'])
        metadata = await probe_remote_metadata(row['media_url'])
        with repo.get_session() as session:
            ref = session.get(EphemeralMediaRef, source['file_id'])
            if not ref or ref.deleted or ref.user_id != user_id or ref.expires_at <= datetime.utcnow():
                raise RemoteMediaError('remote_source_expired')
            ref.duration_ms = metadata['duration_ms']
            session.add(ref)
            session.commit()
        return {
            'media_url': row['media_url'],
            'duration_ms': metadata['duration_ms'],
            # OSS references live for 24h, but newly signed URLs live for one hour.
            'expires_at': min(row['expires_at'], datetime.utcnow() + timedelta(seconds=3500)) if row['storage_kind'] == 'oss' else row['expires_at'],
            'file_id': source['file_id'],
            'title': PurePosixPath(row['object_key']).name,
        }

    with repo.get_session() as session:
        user = session.get(User, user_id)
    media.validate_source(user, source)
    ticket_id = None
    charge_started = False
    transferred = None
    file_id = None
    try:
        resolved = await resolve_remote_link(source['platform'], source['url'])
        if resolved.decode_key or resolved.images or not resolved.url:
            # Encrypted files, image slideshows and audio/video muxing require Desktop.
            raise RemoteMediaError('remote_transfer_required')
        metadata = await probe_remote_metadata(resolved.url)
        # The same reference deduplicates attachment quota and pending wallet holds.
        # Never hold funds before the bounded duration/container check succeeds.
        with repo.locked(f'attachment:{user_id}:{reference}'), repo.get_session() as session:
            quote = session.get(VideoInsightQuote, source.get('_quote_id'))
            if not quote or quote.user_id != user_id:
                raise RemoteMediaError('remote_quote_invalid', '报价已失效，请重新报价。')
            ceiling = json.loads(quote.snapshot_json)['attachment_max']
            if oss_billing.price_per_use() > ceiling:
                raise RemoteMediaError('remote_quote_changed', '附件价格已变更，请重新报价。')
            ticket = session.exec(select(OssUsage).where(
                OssUsage.user_id == user_id, OssUsage.title == reference,
                OssUsage.kind == 'video-insight', OssUsage.status == 'used',
            )).first()
            if ticket is None:
                charge_started = True
                ticket = oss_billing.charge_attachment(session, session.get(User, user_id), kind='video-insight', title=reference)
            ticket_id = ticket.id
            ticket_amount = ticket.amount
        # The source CDN may be restricted to this server's IP or referrer.
        # Transfer only platform links; uploaded objects already belong to OSS.
        transferred = await transfer_remote_media(resolved.url, metadata)
        file_id = secrets.token_hex(24)
        prepared = {
            'media_url': transferred['media_url'],
            'duration_ms': metadata['duration_ms'],
            'expires_at': datetime.utcnow() + timedelta(seconds=3500),
            'title': str(resolved.title or '视频理解')[:255],
            'file_id': file_id,
        }
        with repo.get_session() as session:
            session.add(EphemeralMediaRef(
                file_id=file_id, user_id=user_id, object_key=transferred['object_key'],
                media_url=transferred['media_url'], size=transferred['size'], storage_kind='oss',
                duration_ms=metadata['duration_ms'], expires_at=datetime.utcnow() + timedelta(hours=24),
            ))
            session.commit()
        with repo.locked(f'attachment:{user_id}:{reference}'), repo.get_session() as session:
            # Persist validated source before wallet settlement for crash recovery.
            media_preparation._checkpoint_result(user_id, reference, {
                **prepared, 'attachment_id': ticket_id, 'attachment_cost': ticket_amount,
            })
            oss_billing.settle(session, ticket_id)
        return prepared
    except BaseException as error:
        cleanup_key = getattr(error, 'cleanup_object_key', None)
        if cleanup_key and re.fullmatch(r'ephemeral/vi-[0-9a-f]{40}\.(mp4|webm)', cleanup_key):
            # An OSS outage may also prevent immediate deletion. Keep a private,
            # already-expired reference so the existing retention worker retries.
            try:
                with repo.get_session() as session:
                    session.add(EphemeralMediaRef(
                        file_id=secrets.token_hex(24), user_id=user_id, object_key=cleanup_key,
                        media_url='', size=metadata['size'], storage_kind='oss',
                        expires_at=datetime.utcnow() - timedelta(seconds=1),
                    ))
                    session.commit()
            except Exception:
                pass
        if transferred is not None:
            try:
                _discard_checkpoint(user_id, reference, transferred, file_id)
            except Exception:
                # A database error must not prevent object deletion and refund.
                pass
            finally:
                try:
                    await asyncio.to_thread(delete_transferred_object, transferred['object_key'])
                    with repo.get_session() as session:
                        ref = session.get(EphemeralMediaRef, file_id) if file_id else None
                        if ref and ref.user_id == user_id:
                            ref.deleted = True
                            session.add(ref)
                            session.commit()
                except Exception:
                    pass
        if charge_started and ticket_id is not None:
            with repo.get_session() as session:
                oss_billing.void(session, ticket_id)
        elif charge_started:
            # Covers pre_consume commit followed by failure inserting OssUsage.
            media_preparation.recover_attachment(user_id, reference, completed=False)
        if isinstance(error, (asyncio.CancelledError, RemoteMediaError)):
            raise
        if not isinstance(error, Exception):
            raise
        raise RemoteMediaError('remote_source_unavailable', TRANSFER_GUIDANCE) from None
