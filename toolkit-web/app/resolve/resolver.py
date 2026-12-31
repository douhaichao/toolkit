from dataclasses import dataclass


class ResolveError(Exception):
    pass


class CookieExpired(ResolveError):
    pass


@dataclass
class ResolvedVideo:
    url: str
    export_id: str
    decode_key: int | None = None
    title: str = ""
    cover: str = ""
    nickname: str = ""
    images: list | None = None
    music: str = ""
    raw: dict | None = None


async def resolve(*args, **kwargs):
    raise ResolveError("Optional adapter is not bundled")


async def parse_share_url(*args, **kwargs):
    raise ResolveError("Optional adapter is not bundled")
