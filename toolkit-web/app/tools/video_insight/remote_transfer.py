"""Bounded, public-IP-pinned platform stream -> private OSS object.

No source file is cached. Two workers per process stream at most 64 KiB per read;
the 120 second deadline includes queueing, with bounded socket/cleanup draining.
"""
from __future__ import annotations

import asyncio
import logging
import secrets
import threading
import time

import httpx

from app.core import oss
from app.core.config import settings
from .remote_metadata import RemoteMediaError, _network_filter, _public_address, private_network_logs

TRANSFER_SECONDS = 120
IO_SECONDS = 10
MAX_BYTES = 256 * 1024 * 1024
CHUNK = 64 * 1024
_slots = threading.BoundedSemaphore(2)
GUIDANCE = '视频地址无法被模型读取，请上传本地视频或用Desktop。'


def _check(cancel, deadline):
    if cancel.is_set() or time.monotonic() >= deadline:
        raise RemoteMediaError('remote_transfer_timeout', GUIDANCE)


def _bucket():
    import oss2  # Load the SDK's originating loggers before constructing a bucket.
    cfg = oss._cfg()
    oss._ensure_configured(cfg)
    # The OSS SDK's debug records contain authentication headers and URLs.
    # Filters must be attached to originating loggers, not only their parents.
    for name in list(logging.Logger.manager.loggerDict):
        if name == 'oss2' or name.startswith(('oss2.', 'urllib3.')):
            logging.getLogger(name).addFilter(_network_filter)
    bucket = oss._bucket(cfg)
    bucket.timeout = IO_SECONDS
    return bucket


class _Reader:
    def __init__(self, response, size, cancel, deadline):
        # HTTPX's chunk_size adapter can aggregate arbitrarily many tiny raw
        # receives before yielding, hiding deadline/cancellation checks. Observe
        # each raw receive; the reader itself fills bounded OSS read requests.
        self.parts = iter(response.iter_raw())
        self.size, self.cancel, self.deadline = size, cancel, deadline
        self.pending = b''
        self.received = 0

    def __len__(self):
        return self.size

    def _next(self):
        _check(self.cancel, self.deadline)
        part = next(self.parts, b'')
        _check(self.cancel, self.deadline)
        return part

    def read(self, amount=-1):
        _check(self.cancel, self.deadline)
        # OSS's CRC adapter advances by requested length, so arbitrary short
        # reads can skip bytes. Its HTTP transport requests 8/16 KiB blocks.
        # Fill each bounded request exactly; reject unbounded SDK reads.
        if amount is None or amount < 0 or amount > CHUNK:
            raise RemoteMediaError('remote_transfer_read_budget', GUIDANCE)
        if not amount:
            return b''
        data = bytearray()
        while len(data) < amount:
            _check(self.cancel, self.deadline)
            if not self.pending:
                self.pending = self._next()
            if not self.pending:
                break
            count = min(amount - len(data), len(self.pending))
            data.extend(self.pending[:count])
            self.pending = self.pending[count:]
        part = bytes(data)
        self.received += len(part)
        if self.received > self.size:
            raise RemoteMediaError('remote_transfer_size', GUIDANCE)
        if not part and self.received != self.size:
            raise RemoteMediaError('remote_transfer_truncated', GUIDANCE)
        return part

    def finish(self):
        _check(self.cancel, self.deadline)
        if self.received != self.size or self.pending or self._next():
            raise RemoteMediaError('remote_transfer_size', GUIDANCE)


def _transfer(url, address, metadata, cancel, deadline):
    acquired = False
    bucket = None
    started = False
    size = metadata['size']
    container = metadata.get('container', 'mp4')
    suffix = 'webm' if container == 'webm' else 'mp4'
    key = f'ephemeral/vi-{secrets.token_hex(20)}.{suffix}'
    try:
        acquired = _slots.acquire(timeout=max(0, deadline - time.monotonic()))
        _check(cancel, deadline)
        if not acquired:
            raise RemoteMediaError('remote_transfer_busy', GUIDANCE)
        with private_network_logs():
            bucket = _bucket()
            ip, host, authority = address
            target = httpx.URL(url).copy_with(host=ip)
            headers = {'Host': authority, 'Accept-Encoding': 'identity', 'Range': f'bytes=0-{size-1}'}
            if metadata.get('etag'):
                headers['If-Match'] = metadata['etag']
            with httpx.Client(timeout=IO_SECONDS, follow_redirects=False, trust_env=False) as client:
                with client.stream('GET', target, headers=headers, extensions={'sni_hostname': host}) as response:
                    if response.status_code not in (200, 206) or response.headers.get('content-encoding', 'identity') != 'identity':
                        raise RemoteMediaError('remote_transfer_unreadable', GUIDANCE)
                    if response.headers.get('content-length') != str(size):
                        raise RemoteMediaError('remote_transfer_size', GUIDANCE)
                    if metadata.get('etag') and response.headers.get('etag') != metadata['etag']:
                        raise RemoteMediaError('remote_source_changed', GUIDANCE)
                    content_range = response.headers.get('content-range')
                    if (response.status_code == 206 or content_range is not None) and content_range != f'bytes 0-{size-1}/{size}':
                        raise RemoteMediaError('remote_transfer_range', GUIDANCE)
                    reader = _Reader(response, size, cancel, deadline)
                    _check(cancel, deadline)
                    started = True
                    bucket.put_object(key, reader, headers={'Content-Length': str(size), 'Content-Type': f'video/{suffix}'})
                    reader.finish()
            _check(cancel, deadline)
            if bucket.head_object(key).content_length != size:
                raise RemoteMediaError('remote_transfer_size', GUIDANCE)
            signed = bucket.sign_url('GET', key, 3600, slash_safe=True)
            _check(cancel, deadline)
            return {'object_key': key, 'media_url': signed, 'size': size}
    except BaseException as error:
        if started:
            with private_network_logs():
                try:
                    bucket.delete_object(key)
                except Exception:
                    error.cleanup_object_key = key
        raise
    finally:
        if acquired:
            _slots.release()


def delete_transferred_object(key):
    """Delete only this operation's generated flat ephemeral key."""
    import re
    if not re.fullmatch(r'ephemeral/vi-[0-9a-f]{40}\.(mp4|webm)', key):
        raise RemoteMediaError('remote_transfer_object_invalid', GUIDANCE)
    with private_network_logs():
        _bucket().delete_object(key)


async def transfer_remote_media(url: str, metadata: dict) -> dict:
    size = metadata.get('size')
    if type(size) is not int or not 0 < size <= min(MAX_BYTES, settings.media_max_mb * 1024 * 1024):
        raise RemoteMediaError('remote_transfer_size', GUIDANCE)
    deadline = time.monotonic() + TRANSFER_SECONDS
    cancel = threading.Event()
    worker = None
    try:
        address = await asyncio.wait_for(_public_address(url), TRANSFER_SECONDS)
        with private_network_logs():
            worker = asyncio.create_task(asyncio.to_thread(_transfer, url, address, metadata, cancel, deadline))
            return await asyncio.wait_for(asyncio.shield(worker), max(0, deadline - time.monotonic()))
    except BaseException as error:
        cancel.set()
        cleanup_key = getattr(error, 'cleanup_object_key', None)
        if worker is not None:
            completed = None
            try:
                completed = await asyncio.shield(worker)
                # Cancellation can race the worker's successful return.
                await asyncio.to_thread(delete_transferred_object, completed['object_key'])
            except Exception as cleanup_error:
                cleanup_key = getattr(cleanup_error, 'cleanup_object_key', cleanup_key)
                if completed is not None:
                    cleanup_key = completed['object_key']
        if isinstance(error, asyncio.CancelledError):
            if cleanup_key:
                error.cleanup_object_key = cleanup_key
            raise
        if not isinstance(error, Exception):
            raise
        safe_error = RemoteMediaError('remote_transfer_unreadable', GUIDANCE)
        if cleanup_key:
            safe_error.cleanup_object_key = cleanup_key
        raise safe_error from None
