"""虎皮椒（xunhupay V3）支付对接。

改造自官方 SDK：下单 payment/do.html，异步回调验签。
签名：md5( unquote_plus(urlencode(ksort(参数,去掉hash))) + AppSecret )
"""
from __future__ import annotations

import hashlib
import hmac
from app.core.secret_guard import safe_json
import time
from urllib.parse import urlencode, unquote_plus

import httpx

from app.core.config import settings

PAY_URL = "https://api.xunhupay.com/payment/do.html"


def _ksort_items(d: dict):
    return [(k, d[k]) for k in sorted(d.keys())]


def sign(params: dict, secret: str) -> str:
    items = _ksort_items({k: v for k, v in params.items() if k != "hash"})
    raw = unquote_plus(urlencode(items))
    return hashlib.md5((raw + secret).encode("utf-8")).hexdigest()


def verify(params: dict, secret: str) -> bool:
    if not secret.strip():
        return False
    got = params.get("hash", "")
    calc = sign(params, secret)
    return isinstance(got, str) and got.isascii() and hmac.compare_digest(got.lower(), calc.lower())


async def create_payment(order_no: str, total_fee: str, title: str,
                         payment: str = "wechat") -> dict:
    """发起下单，返回虎皮椒响应（含 url / url_qrcode / oderid / errcode）。"""
    from app.core import settings_store as store
    domain = store.get_str("site_domain", settings.site_domain).rstrip("/")
    secret = store.get_str("hupijiao_secret").strip()
    if not secret or not store.get_str("hupijiao_appid").strip():
        raise RuntimeError("Payment is not configured")
    data = {
        "version": "1.1",
        "lang": "zh-cn",
        "plugins": "fastapi",
        "appid": store.get_str("hupijiao_appid"),
        "trade_order_id": order_no,
        "payment": payment,          # wechat / alipay
        "is_app": "Y",               # 返回 JSON（含支付 url）
        "total_fee": str(total_fee),
        "title": title,
        "description": "",
        "time": str(int(time.time())),
        "notify_url": f"{domain}/api/pay/notify",
        "return_url": f"{domain}/?pay=done",
        "callback_url": f"{domain}/?pay=fail",
        "nonce_str": str(int(time.time() * 1000)),
    }
    data["hash"] = sign(data, secret)
    headers = {"Referer": domain}
    async with httpx.AsyncClient(timeout=20, trust_env=False) as c:
        r = await c.post(PAY_URL, data=data, headers=headers)
        try:
            return safe_json(r)
        except Exception:  # noqa: BLE001
            return {"errcode": -1, "errmsg": "Invalid payment response"}
