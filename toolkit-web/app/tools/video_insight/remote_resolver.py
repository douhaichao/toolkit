"""Cloud-only link resolution. Never enters collection, browser or export paths.

Supports bounded Douyin share-page JSON, Bilibili's single-file public API and
configured JSON parse APIs. All HTTP requests are public-IP pinned. Shortlinks
and media redirects read headers only. No generic resolver fallback is permitted.
"""
from __future__ import annotations

import asyncio
import json
import re
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx

from app.core import cookies, settings_store
from app.resolve.resolver import ResolvedVideo
from .remote_metadata import RemoteMediaError, _public_address, private_network_logs
from .share_links import HOSTS

RESOLVE_SECONDS = 10
MAX_REDIRECTS = 3
MAX_REQUESTS = 8
MAX_JSON_BYTES = 512 * 1024
_MOBILE_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) '
              'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1')
PARSE_APIS = {
    platform: f'{platform}_parse_api'
    for platform in ('douyin', 'bilibili', 'xhs', 'kuaishou', 'tiktok')
}
_IDS = {
    'douyin': re.compile(r'/(?:video|note|share/(?:video|note|slides))/(\d+)'),
    'bilibili': re.compile(r'/video/(BV[0-9A-Za-z]{10}|av\d+)(?:/|$)'),
    'xhs': re.compile(r'/(?:explore|discovery/item|item)/([0-9a-fA-F]{16,})'),
    'kuaishou': re.compile(r'/(?:short-video|photo)/([0-9a-zA-Z_-]+)'),
    'tiktok': re.compile(r'/(?:video|photo|v)/(\d+)'),
}


def _platform_url(platform, url):
    parsed = urlsplit(url)
    if (parsed.scheme not in ('http', 'https') or parsed.username or parsed.password
            or parsed.port not in (None, 80, 443) or '\\' in url or len(url) > 2048
            or not any(parsed.hostname == host or (parsed.hostname or '').endswith('.' + host)
                       for host in HOSTS.get(platform, ()))):
        raise RemoteMediaError('remote_source_unsafe')
    return parsed


def _resource_id(platform, url):
    match = _IDS[platform].search(urlsplit(url).path)
    return match.group(1) if match else ''


class _ResolverHTTP:
    def __init__(self, client):
        self.client = client
        self.requests = 0
        self.received = 0

    async def target(self, url):
        if self.requests >= MAX_REQUESTS:
            raise RemoteMediaError('remote_resolver_budget')
        ip, host, authority = await _public_address(url)
        self.requests += 1
        # Pinned URLs use IP hosts: never let an IP-scoped Set-Cookie received
        # from one origin be sent to another origin sharing that address.
        self.client.cookies.clear()
        return httpx.URL(url).copy_with(host=ip), {
            'Host': authority, 'Accept-Encoding': 'identity',
            'User-Agent': _MOBILE_UA,
        }, {'sni_hostname': host}

    async def expand(self, platform, url):
        for redirects in range(MAX_REDIRECTS + 1):
            _platform_url(platform, url)
            # Validate even a final URL that will only be sent to a parsing API.
            await _public_address(url)
            if _resource_id(platform, url):
                return url
            target, headers, extensions = await self.target(url)
            async with self.client.stream('GET', target, headers=headers, extensions=extensions) as response:
                # Context exit closes the stream without reading even one body byte.
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get('location')
                    if not location or redirects == MAX_REDIRECTS:
                        raise RemoteMediaError('remote_redirect_unsupported')
                    url = urljoin(url, location)
                elif response.status_code == 200:
                    return url
                else:
                    raise RemoteMediaError('remote_source_unavailable')
        raise RemoteMediaError('remote_redirect_unsupported')

    async def get_json(self, url, params=None):
        if params:
            url = str(httpx.URL(url).copy_merge_params(params))
        target, headers, extensions = await self.target(url)
        headers['Accept'] = 'application/json'
        async with self.client.stream('GET', target, headers=headers, extensions=extensions) as response:
            content_type = response.headers.get('content-type', '').split(';')[0].strip().lower()
            if (response.status_code != 200 or content_type != 'application/json'
                    or response.headers.get('content-encoding', 'identity') != 'identity'):
                raise RemoteMediaError('remote_resolver_response_invalid')
            body = await self.read_body(response)
            data = json.loads(body)
            if not isinstance(data, dict):
                raise RemoteMediaError('remote_resolver_response_invalid')
            return data

    async def read_body(self, response):
        declared = response.headers.get('content-length')
        if declared is not None and not 0 <= int(declared) <= MAX_JSON_BYTES:
            raise RemoteMediaError('remote_resolver_budget')
        body = bytearray()
        async for chunk in response.aiter_raw(chunk_size=16384):
            self.received += len(chunk)
            if len(body) + len(chunk) > MAX_JSON_BYTES or self.received > 2 * MAX_JSON_BYTES:
                raise RemoteMediaError('remote_resolver_budget')
            body.extend(chunk)
        return body

    async def douyin_html(self, video_id):
        # Exact platform endpoint, no arbitrary HTML fetch and no JS execution.
        url = f'https://www.iesdouyin.com/share/video/{video_id}/'
        target, headers, extensions = await self.target(url)
        headers['Accept'] = 'text/html'
        headers['Referer'] = 'https://www.douyin.com/'
        # This fixed official-host request is the only credential-bearing call.
        # Redirects are rejected here; media/CDN and parse API calls never receive it.
        cookie = cookies.get_cookie('douyin')
        if cookie:
            headers['Cookie'] = cookie
        async with self.client.stream('GET', target, headers=headers, extensions=extensions) as response:
            if (response.status_code != 200 or response.headers.get('content-type', '').split(';')[0].strip().lower() != 'text/html'
                    or response.headers.get('content-encoding', 'identity') != 'identity'):
                raise RemoteMediaError('remote_resolver_response_invalid')
            return (await self.read_body(response)).decode('utf-8')

    async def media_target(self, url):
        for redirects in range(MAX_REDIRECTS + 1):
            target, headers, extensions = await self.target(url)
            headers['Range'] = 'bytes=0-0'
            async with self.client.stream('GET', target, headers=headers, extensions=extensions) as response:
                # Close without consuming the video, even if Range is ignored.
                if response.status_code in (200, 206):
                    return url
                if response.status_code not in (301, 302, 303, 307, 308):
                    raise RemoteMediaError('remote_source_unavailable')
                location = response.headers.get('location')
                if not location or redirects == MAX_REDIRECTS:
                    raise RemoteMediaError('remote_redirect_unsupported')
                url = urljoin(url, location)
        raise RemoteMediaError('remote_redirect_unsupported')


async def _douyin(http, url):
    from app.crawler.extractors import extract_douyin

    video_id = _resource_id('douyin', url)
    if not video_id:
        raise RemoteMediaError('remote_source_unsupported')
    html = await http.douyin_html(video_id)
    marker = re.search(r'window\._ROUTER_DATA\s*=\s*', html)
    if not marker:
        raise RemoteMediaError('remote_source_unavailable')
    data, _ = json.JSONDecoder().raw_decode(html[marker.end():])
    if not isinstance(data, dict):
        raise RemoteMediaError('remote_resolver_response_invalid')
    # The generic pure extractor has a "best candidate" fallback; restrict its
    # input to the requested aweme so related/recommended videos cannot win.
    stack, detail = [data], None
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if str(node.get('aweme_id') or node.get('awemeId') or '') == video_id:
                detail = node
                break
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    media = extract_douyin([detail], video_id) if detail else None
    if not media or not media.get('url') or media.get('images'):
        raise RemoteMediaError('remote_source_unavailable')
    media_url = media['url'].replace('/playwm/', '/play/').replace('/playwm?', '/play?')
    final_url = await http.media_target(media_url)
    return ResolvedVideo(url=final_url, export_id=video_id, title=str(media.get('title') or ''))


async def _bilibili(http, url):
    video_id = _resource_id('bilibili', url)
    if not video_id:
        raise RemoteMediaError('remote_source_unsupported')
    params = {'aid': video_id[2:]} if video_id.startswith('av') else {'bvid': video_id}
    view = await http.get_json('https://api.bilibili.com/x/web-interface/view', params)
    if view.get('code') != 0 or not isinstance(view.get('data'), dict):
        raise RemoteMediaError('remote_source_unavailable')
    data = view['data']
    page = int(parse_qs(urlsplit(url).query).get('p', ['1'])[0])
    cid = data.get('cid') if page == 1 else next(
        (item.get('cid') for item in data.get('pages', []) if item.get('page') == page), None
    )
    if not cid:
        raise RemoteMediaError('remote_source_unavailable')
    play = await http.get_json('https://api.bilibili.com/x/player/playurl', {
        **params, 'cid': str(cid), 'qn': '64', 'fnval': '1', 'platform': 'html5',
    })
    if play.get('code') != 0:
        raise RemoteMediaError('remote_source_unavailable')
    streams = (play.get('data') or {}).get('durl') or []
    if len(streams) != 1 or not streams[0].get('url'):
        # DASH and multi-segment results require merging, never a server fallback.
        raise RemoteMediaError('remote_transfer_required')
    return ResolvedVideo(url=streams[0]['url'], export_id=video_id, title=str(data.get('title') or ''))


async def resolve_remote_link(platform: str, url: str) -> ResolvedVideo:
    async def resolve():
        if platform not in PARSE_APIS:
            raise RemoteMediaError('remote_source_unsupported')
        _platform_url(platform, url)
        api = settings_store.get_str(PARSE_APIS[platform]).strip()
        if not api and platform not in ('bilibili', 'douyin'):
            raise RemoteMediaError('remote_safe_resolver_unavailable')
        async with httpx.AsyncClient(timeout=RESOLVE_SECONDS, follow_redirects=False, trust_env=False) as client:
            http = _ResolverHTTP(client)
            expanded = await http.expand(platform, url)
            if api:
                data = await http.get_json(api, {'url': expanded})
                body = data.get('data') or data
                if not isinstance(body, dict):
                    raise RemoteMediaError('remote_resolver_response_invalid')
                media_url = body.get('url') or body.get('video') or body.get('play_addr')
                if not isinstance(media_url, str) or not media_url or body.get('images') or body.get('decode_key'):
                    raise RemoteMediaError('remote_transfer_required')
                result = ResolvedVideo(url=media_url, export_id=_resource_id(platform, expanded),
                                       title=str(body.get('title') or body.get('desc') or ''))
            elif platform == 'douyin':
                result = await _douyin(http, expanded)
            else:
                result = await _bilibili(http, expanded)
            await _public_address(result.url)
            return result
    try:
        with private_network_logs():
            return await asyncio.wait_for(resolve(), timeout=RESOLVE_SECONDS)
    except RemoteMediaError:
        raise
    except Exception:
        raise RemoteMediaError('remote_source_unavailable') from None
