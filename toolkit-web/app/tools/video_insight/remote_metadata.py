"""Read container headers only: 8 Range requests, 8 MiB and 10 seconds maximum.

No codecs, subprocesses, disk cache, full-download fallback or redirect following.
Connections are pinned to an already validated public IP, retaining TLS SNI.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import math
import re
import socket
import struct
from contextlib import contextmanager
from contextvars import ContextVar
from urllib.parse import urlsplit

import httpx

MAX_REQUESTS = 8
MAX_BYTES = 8 * 1024 * 1024
MAX_SECONDS = 10
WINDOW = 64 * 1024
GUIDANCE = '无法安全读取视频元数据，请使用桌面端处理，或重新上传 MP4/MOV/WebM 视频。'
_private_network = ContextVar('video_insight_private_network', default=False)


class _NetworkLogFilter(logging.Filter):
    def filter(self, record):
        return not _private_network.get()


# HTTPX logs complete request URLs; HTTPCore debug output includes response
# headers. Suppress these only within this task's sensitive network scope.
_network_filter = _NetworkLogFilter()
for _logger_name in ('httpx', 'httpcore.connection', 'httpcore.http11', 'httpcore.http2', 'httpcore.proxy', 'httpcore.socks'):
    logging.getLogger(_logger_name).addFilter(_network_filter)


@contextmanager
def private_network_logs():
    token = _private_network.set(True)
    try:
        yield
    finally:
        _private_network.reset(token)


class RemoteMediaError(ValueError):
    def __init__(self, code='remote_metadata_unreadable', message=GUIDANCE):
        self.code = code
        super().__init__(message)


async def _resolve_host(host, port):
    return await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)


async def _public_address(url):
    parsed = urlsplit(url)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname
            or parsed.username or parsed.password or parsed.port not in (None, 80, 443)
            or parsed.fragment):
        raise RemoteMediaError('remote_source_unsafe')
    host = parsed.hostname
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        addresses = await _resolve_host(host, parsed.port or (443 if parsed.scheme == 'https' else 80))
        ips = [ipaddress.ip_address(item[4][0]) for item in addresses]
    else:
        ips = [literal]
    if not ips or any(not ip.is_global or (getattr(ip, 'ipv4_mapped', None) and not ip.ipv4_mapped.is_global) for ip in ips):
        raise RemoteMediaError('remote_source_unsafe')
    return str(ips[0]), host, parsed.netloc


class _Ranges:
    def __init__(self, client, url, host, authority):
        self.client, self.url, self.host, self.authority = client, url, host, authority
        self.requests = 0
        self.received = 0
        self.total = None
        self.etag = None
        self.cache = []

    async def read(self, offset, size):
        if offset < 0 or size < 1 or size > MAX_BYTES:
            raise RemoteMediaError()
        for start, data in self.cache:
            if start <= offset and offset + size <= start + len(data):
                return data[offset - start:offset - start + size]
        if self.total is not None and offset + size > self.total:
            raise RemoteMediaError()
        if self.requests >= MAX_REQUESTS:
            raise RemoteMediaError('remote_metadata_budget')
        count = max(WINDOW, size)
        if self.total is not None:
            count = min(count, self.total - offset)
        if count > MAX_BYTES - self.received:
            raise RemoteMediaError('remote_metadata_budget')
        self.requests += 1
        headers = {'Range': f'bytes={offset}-{offset + count - 1}', 'Accept-Encoding': 'identity', 'Host': self.authority}
        if self.etag:
            headers['If-Match'] = self.etag
        async with self.client.stream('GET', self.url, headers=headers, extensions={'sni_hostname': self.host}) as response:
            # Check before reading anything: a server ignoring Range may send gigabytes.
            if response.status_code != 206 or response.headers.get('content-encoding', 'identity') != 'identity':
                raise RemoteMediaError('remote_range_unsupported')
            etag = response.headers.get('etag')
            if self.etag and etag != self.etag:
                raise RemoteMediaError('remote_source_changed')
            if self.total is None and etag and not etag.startswith('W/'):
                self.etag = etag
            match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('content-range', ''))
            if not match:
                raise RemoteMediaError()
            start, end, total = map(int, match.groups())
            if start != offset or end < start or end >= total or end >= offset + count or (self.total is not None and total != self.total):
                raise RemoteMediaError()
            expected = end - start + 1
            declared = response.headers.get('content-length')
            if declared is not None and int(declared) != expected:
                raise RemoteMediaError('remote_range_unsupported')
            self.total = total
            body = bytearray()
            async for chunk in response.aiter_raw(chunk_size=16384):
                self.received += len(chunk)
                if len(body) + len(chunk) > expected or self.received > MAX_BYTES:
                    raise RemoteMediaError('remote_metadata_budget')
                body.extend(chunk)
            if len(body) != expected or len(body) < size:
                raise RemoteMediaError()
        data = bytes(body)
        self.cache.append((offset, data))
        return data[:size]


def _boxes(data):
    offset = 0
    while offset < len(data):
        if offset + 8 > len(data):
            raise RemoteMediaError()
        size, kind = struct.unpack_from('>I4s', data, offset)
        header = 8
        if size == 1:
            if offset + 16 > len(data):
                raise RemoteMediaError()
            size, = struct.unpack_from('>Q', data, offset + 8)
            header = 16
        if size == 0:
            size = len(data) - offset
        if size < header or offset + size > len(data):
            raise RemoteMediaError()
        yield kind, data[offset + header:offset + size]
        offset += size


def _movie_duration(data):
    duration, video = None, False
    for kind, body in _boxes(data):
        if kind == b'mvhd':
            if len(body) < 20 or body[0] not in (0, 1):
                raise RemoteMediaError()
            offset, fmt = (20, '>IQ') if body[0] == 1 else (12, '>II')
            if len(body) < offset + struct.calcsize(fmt):
                raise RemoteMediaError()
            scale, units = struct.unpack_from(fmt, body, offset)
            if scale:
                duration = units * 1000 / scale
        elif kind == b'trak':
            for track_kind, track in _boxes(body):
                if track_kind == b'mdia':
                    for media_kind, media in _boxes(track):
                        if media_kind == b'hdlr' and len(media) >= 12 and media[8:12] == b'vide':
                            video = True
    if not video or duration is None:
        raise RemoteMediaError()
    return duration


async def _mp4(reader):
    offset = 0
    while reader.total is None or offset + 8 <= reader.total:
        head = await reader.read(offset, 8)
        size, kind = struct.unpack('>I4s', head)
        header = 8
        if size == 1:
            size, = struct.unpack('>Q', await reader.read(offset + 8, 8))
            header = 16
        if size == 0:
            size = reader.total - offset
        if size < header or offset + size > reader.total:
            raise RemoteMediaError()
        if kind == b'moov':
            return _movie_duration(await reader.read(offset + header, size - header))
        offset += size  # Skip mdat without reading its content, including tail moov.
    raise RemoteMediaError()


def _vint(data, offset, *, identifier=False):
    if offset >= len(data) or data[offset] == 0:
        raise RemoteMediaError()
    width = 1
    while width <= 8 and not data[offset] & (1 << (8 - width)):
        width += 1
    if width > (4 if identifier else 8) or offset + width > len(data):
        raise RemoteMediaError()
    value = int.from_bytes(data[offset:offset + width], 'big')
    if not identifier:
        value &= (1 << (7 * width)) - 1
        if value == (1 << (7 * width)) - 1:
            value = None
    return value, width


def _elements(data):
    offset = 0
    while offset < len(data):
        kind, width = _vint(data, offset, identifier=True)
        size, count = _vint(data, offset + width)
        start = offset + width + count
        if size is None or start + size > len(data):
            raise RemoteMediaError()
        yield kind, data[start:start + size]
        offset = start + size


async def _element_header(reader, offset):
    # EBML headers use up to 4 ID bytes and 8 size bytes.
    head = await reader.read(offset, min(12, reader.total - offset))
    kind, width = _vint(head, 0, identifier=True)
    size, count = _vint(head, width)
    return kind, size, offset + width + count


async def _webm(reader):
    kind, size, start = await _element_header(reader, 0)
    if kind != 0x1A45DFA3 or size is None:
        raise RemoteMediaError()
    header = await reader.read(start, size)
    if not any(k == 0x4282 and v in (b'webm', b'matroska') for k, v in _elements(header)):
        raise RemoteMediaError()
    kind, size, start = await _element_header(reader, start + size)
    if kind != 0x18538067:
        raise RemoteMediaError()
    end = reader.total if size is None else start + size
    if end > reader.total:
        raise RemoteMediaError()
    scale, duration, video = 1000000, None, False
    offset = start
    while offset < end:
        kind, size, start = await _element_header(reader, offset)
        if size is None or start + size > end:
            raise RemoteMediaError()
        if kind in (0x1549A966, 0x1654AE6B):
            body = await reader.read(start, size)
            for key, value in _elements(body):
                if kind == 0x1549A966:
                    if key == 0x2AD7B1:
                        scale = int.from_bytes(value, 'big')
                    elif key == 0x4489 and len(value) in (4, 8):
                        duration, = struct.unpack('>f' if len(value) == 4 else '>d', value)
                elif key == 0xAE:
                    video |= any(k == 0x83 and int.from_bytes(v, 'big') == 1 for k, v in _elements(value))
        if duration is not None and video:
            return duration * scale / 1000000
        offset = start + size
    raise RemoteMediaError()


async def probe_remote_metadata(url: str) -> dict:
    async def probe():
        ip, host, authority = await _public_address(url)
        # Never let HTTPX resolve the original host again after the safety check.
        target = httpx.URL(url).copy_with(host=ip)
        async with httpx.AsyncClient(timeout=MAX_SECONDS, follow_redirects=False, trust_env=False) as client:
            reader = _Ranges(client, target, host, authority)
            head = await reader.read(0, 8)
            container = 'webm' if head[:4] == b'\x1a\x45\xdf\xa3' else 'mp4'
            duration = await (_webm(reader) if container == 'webm' else _mp4(reader))
            if not math.isfinite(duration) or duration <= 0 or duration > 300000:
                raise RemoteMediaError('remote_duration_invalid', '视频须为 5 分钟以内；请使用桌面端处理或上传符合要求的视频。')
            return {'duration_ms': max(1, round(duration)), 'size': reader.total, 'container': container, 'etag': reader.etag}
    try:
        with private_network_logs():
            return await asyncio.wait_for(probe(), timeout=MAX_SECONDS)
    except asyncio.CancelledError:
        raise
    except RemoteMediaError:
        raise
    except Exception:
        # HTTP errors can contain complete signed URLs; expose no raw exception.
        raise RemoteMediaError() from None
