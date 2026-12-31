"""WeChat mini-program XPay request construction and signing.

This module deliberately has no network or order-database dependency.  The
order endpoint supplies its server-authoritative amount and one-time
``session_key``; this module validates and signs the request parameters that
are returned to ``wx.requestVirtualPayment``.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import json
import time
from typing import Any, Mapping

from app.core.config import settings


class XPayError(Exception):
    """Safe error for XPay callers; it never embeds secret configuration."""

    def __init__(self, message: str, code: int = 422):
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class Product:
    """Server-side catalog entry used to validate a paid membership plan.

    ``kind='recharge'`` 的档位不涉及套餐，``plan`` / ``period`` 留空，
    到账金额就是 ``price_fen``。
    """

    product_id: str
    plan: str
    period: str
    price_fen: int
    kind: str = "subscription"          # subscription 会员 / recharge 余额充值


# 商品白名单。product_id 必须和微信后台「虚拟支付 → 商品管理」里建的商品**逐字一致**，
# 价格也必须一致，否则拉起收银台时微信直接判参数错误。
#
# ⚠️ 余额充值只能是下面这几个固定档位：虚拟支付「道具直购」的价格是写死在微信后台商品上的，
#    协议里没有「让用户填任意金额」这种玩法（signData 里的 goodsPrice 要和商品对得上）。
#    要加/改档位：先去微信后台建商品并发布，再回来改这张表，两边必须同时改。
PRODUCTS: dict[str, Product] = {
    "vip_month": Product("vip_month", "all", "monthly", 3990),
    "vip_year": Product("vip_year", "all", "yearly", 39900),
    "recharge_10": Product("recharge_10", "", "", 1000, kind="recharge"),
    "recharge_30": Product("recharge_30", "", "", 3000, kind="recharge"),
    "recharge_50": Product("recharge_50", "", "", 5000, kind="recharge"),
    "recharge_100": Product("recharge_100", "", "", 10000, kind="recharge"),
    "recharge_200": Product("recharge_200", "", "", 20000, kind="recharge"),
    "recharge_500": Product("recharge_500", "", "", 50000, kind="recharge"),
}

CALLBACK_TIMESTAMP_WINDOW_SECONDS = 300


@dataclass(frozen=True)
class XPayConfig:
    """XPay settings, including the two server-only app keys."""

    enabled: bool
    offer_id: str
    sandbox_app_key: str
    prod_app_key: str
    env: int

    def require_app_key(self) -> str:
        """Validate configuration and return only the key selected by ``env``."""
        if not self.enabled:
            raise XPayError("小程序虚拟支付未启用", 501)
        if type(self.env) is not int or self.env not in (0, 1):
            raise XPayError("小程序虚拟支付环境配置无效", 501)
        if not self.offer_id.strip():
            raise XPayError("小程序虚拟支付 OfferID 未配置", 501)
        app_key = self.sandbox_app_key if self.env == 1 else self.prod_app_key
        if not app_key.strip():
            raise XPayError("小程序虚拟支付 AppKey 未配置", 501)
        return app_key


def recharge_products() -> list[Product]:
    """充值档位，按金额升序 —— 小程序充值弹层照着它渲染，不在前端另抄一份价格。"""
    return sorted(
        (p for p in PRODUCTS.values() if p.kind == "recharge"),
        key=lambda p: p.price_fen,
    )


def product_for(product_id: str) -> Product:
    """Return a whitelisted product without reflecting arbitrary input in errors."""
    product = PRODUCTS.get(product_id)
    if product is None:
        raise XPayError("不支持的虚拟支付商品")
    return product


def stable_sign_data(payload: Mapping[str, Any]) -> str:
    """Serialize once, compactly, preserving the payload's insertion order."""
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _hmac_sha256_hex(message: str, key: str) -> str:
    return hmac.new(key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def pay_sig(uri: str, sign_data: str, app_key: str) -> str:
    """Generate WeChat's request signature for an already-serialized payload."""
    return _hmac_sha256_hex(f"{uri}&{sign_data}", app_key)


def user_signature(sign_data: str, session_key: str) -> str:
    """Generate the user-bound signature from the one-time code2session key."""
    return _hmac_sha256_hex(sign_data, session_key)


def _setting(name: str, default: Any) -> Any:
    """Read the DB-backed setting when available, with safe .env fallback."""
    try:
        from app.core import settings_store as store

        return store.get(name, default)
    except ImportError:
        return default


def load_config() -> XPayConfig:
    """Load current XPay settings without ever emitting credential values."""
    return XPayConfig(
        enabled=bool(_setting("wx_xpay_enabled", settings.wx_xpay_enabled)),
        offer_id=str(_setting("wx_xpay_offer_id", settings.wx_xpay_offer_id) or "").strip(),
        sandbox_app_key=str(
            _setting("wx_xpay_sandbox_app_key", settings.wx_xpay_sandbox_app_key) or ""
        ).strip(),
        prod_app_key=str(_setting("wx_xpay_prod_app_key", settings.wx_xpay_prod_app_key) or "").strip(),
        env=_setting("wx_xpay_env", settings.wx_xpay_env),
    )


def callback_token() -> str:
    """Load the secret used by WeChat's plaintext message-push signature.

    The WeChat backend message-encryption mode must be ``明文模式`` for this
    phase.  This token verifies inbound callbacks; XPay AppKeys remain
    outbound request-signing keys and are deliberately not used here.
    """
    return str(
        _setting("wx_xpay_callback_token", settings.wx_xpay_callback_token) or ""
    ).strip()


def callback_now() -> float:
    """Clock seam for deterministic callback-freshness tests."""
    return time.time()


def callback_timestamp_is_fresh(
    timestamp: str | None, *, now: float | None = None
) -> bool:
    """Return whether a callback is first seen inside the accepted window."""
    if (
        not isinstance(timestamp, str)
        or not timestamp
        or len(timestamp) > 20
        or not timestamp.isascii()
        or not timestamp.isdigit()
    ):
        return False
    current = callback_now() if now is None else now
    if isinstance(current, bool) or not isinstance(current, (int, float)):
        return False
    return abs(int(timestamp) - int(current)) <= CALLBACK_TIMESTAMP_WINDOW_SECONDS


def verify_callback_signature(
    signature: str | None,
    timestamp: str | None,
    nonce: str | None,
    *,
    now: float | None = None,
    require_fresh: bool = True,
) -> bool:
    """Verify shape and SHA-1, plus freshness unless retry lookup will decide."""
    if (
        not isinstance(signature, str)
        or len(signature) != 40
        or not signature.isascii()
        or any(char not in "0123456789abcdefABCDEF" for char in signature)
        or not isinstance(timestamp, str)
        or not timestamp
        or len(timestamp) > 20
        or not timestamp.isascii()
        or not timestamp.isdigit()
        or (require_fresh and not callback_timestamp_is_fresh(timestamp, now=now))
        or not isinstance(nonce, str)
        or not nonce
        or len(nonce.encode("utf-8")) > 128
    ):
        return False
    token = callback_token()
    if not token:
        return False
    expected = hashlib.sha1(
        "".join(sorted((token, timestamp, nonce))).encode("utf-8")
    ).hexdigest()
    return hmac.compare_digest(signature, expected)


def build_payment(
    product_id: str,
    order_no: str,
    session_key: str,
    amount_fen: int,
) -> dict[str, Any]:
    """Build a signed request parameter object for ``wx.requestVirtualPayment``."""
    product = product_for(product_id)
    if isinstance(amount_fen, bool) or not isinstance(amount_fen, int) or amount_fen != product.price_fen:
        raise XPayError("支付金额与商品配置不一致")
    if not order_no:
        raise XPayError("缺少商户订单号")
    if not session_key:
        raise XPayError("登录态已失效，请重新登录", 401)

    config = load_config()
    app_key = config.require_app_key()
    payload = {
        "env": config.env,
        "offerId": config.offer_id,
        "currencyType": "CNY",
        "buyQuantity": 1,
        "productId": product.product_id,
        "goodsPrice": product.price_fen,
        "outTradeNo": order_no,
        "attach": product.product_id,
    }
    sign_data = stable_sign_data(payload)
    return {
        **payload,
        "signData": sign_data,
        "paySig": pay_sig("requestVirtualPayment", sign_data, app_key),
        "signature": user_signature(sign_data, session_key),
    }
