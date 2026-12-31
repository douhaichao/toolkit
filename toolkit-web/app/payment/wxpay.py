"""微信支付 V3 · JSAPI（小程序下单）。

为什么不复用虎皮椒：虎皮椒返回的是一个 H5 收银台 URL，小程序里既不能跳外部 H5，
也没有「扫码」这一说。小程序内付款只有一条合规路径 —— 商户自己接微信支付 JSAPI，
用 openid 下单拿 prepay_id，再由前端 wx.requestPayment 拉起收银台。

签名机制（V3 与虎皮椒的 md5 完全不同）：
  - 请求签名：RSA-SHA256(私钥) 对 `METHOD\\nURL\\ntimestamp\\nnonce\\nbody\\n` 签名，
    放进 Authorization: WECHATPAY2-SHA256-RSA2048 ...
  - 回调解密：AES-256-GCM，密钥是商户平台设置的 APIv3 密钥。
    GCM 是「带认证的加密」——能解开就说明对方持有 APIv3 密钥，等价于验签通过，
    所以本模块不再额外下载微信平台证书做验签（那条路要维护证书轮换，收益为零）。

配置（.env，全部 WXV_ 前缀）：
  WXV_WXMP_APPID          小程序 AppID
  WXV_WXMP_SECRET         小程序 AppSecret
  WXV_WXPAY_MCHID         微信支付商户号
  WXV_WXPAY_SERIAL_NO     商户 API 证书序列号
  WXV_WXPAY_PRIVATE_KEY   商户 API 私钥（apiclient_key.pem 全文，或其文件路径）
  WXV_WXPAY_APIV3_KEY     APIv3 密钥（32 位）
"""
from __future__ import annotations

import base64
import json
import logging
import secrets
import time
from pathlib import Path
from typing import Optional

import httpx

from app.core.config import settings

logger = logging.getLogger("wxpay")

API_BASE = "https://api.mch.weixin.qq.com"
JSAPI_PATH = "/v3/pay/transactions/jsapi"


class WxPayError(Exception):
    """微信支付相关错误；message 是可以直接给用户看的文案。"""

    def __init__(self, message: str, code: int = 502):
        super().__init__(message)
        self.message = message
        self.code = code


# ---------------------------------------------------------------- 配置读取

def _conf(name: str, default: str = "") -> str:
    """配置优先级：数据库 setting 表 > .env。与项目其它运营配置口径一致。"""
    try:
        from app.core import settings_store as store
        v = store.get_str(name, getattr(settings, name, default))
    except Exception:  # noqa: BLE001 —— 建表前/无库时也要能读到 .env 值
        v = getattr(settings, name, default)
    return (v or "").strip()


def _private_key_pem() -> str:
    """私钥支持两种写法：直接贴 PEM 全文，或给一个文件路径。"""
    raw = _conf("wxpay_private_key")
    if not raw:
        return ""
    if raw.startswith("-----BEGIN"):
        return raw.replace("\\n", "\n")
    p = Path(raw)
    if p.exists():
        return p.read_text(encoding="utf-8")
    return ""


def is_configured() -> bool:
    return all([
        _conf("wxmp_appid"),
        _conf("wxpay_mchid"),
        _conf("wxpay_serial_no"),
        _private_key_pem(),
        _conf("wxpay_apiv3_key"),
    ])


def _require_configured() -> None:
    if not is_configured():
        raise WxPayError("小程序支付未配置，请联系管理员", 501)


# ---------------------------------------------------------------- 签名

def _sign(message: str) -> str:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    pem = _private_key_pem()
    if not pem:
        raise WxPayError("未配置商户 API 私钥", 501)
    key = serialization.load_pem_private_key(pem.encode("utf-8"), password=None)
    sig = key.sign(message.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(sig).decode()


def _auth_header(method: str, url_path: str, body: str) -> str:
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16).upper()
    message = f"{method}\n{url_path}\n{ts}\n{nonce}\n{body}\n"
    signature = _sign(message)
    return (
        'WECHATPAY2-SHA256-RSA2048 '
        f'mchid="{_conf("wxpay_mchid")}",'
        f'nonce_str="{nonce}",'
        f'signature="{signature}",'
        f'timestamp="{ts}",'
        f'serial_no="{_conf("wxpay_serial_no")}"'
    )


# ---------------------------------------------------------------- 下单

async def create_jsapi_order(order_no: str, total_fen: int, description: str,
                             openid: str, notify_url: str) -> dict:
    """JSAPI 下单，返回可直接交给 wx.requestPayment 的参数包。

    total_fen 必须是整数分 —— 传浮点元会因为精度问题偶发少收一分钱。
    """
    _require_configured()
    if total_fen <= 0:
        raise WxPayError("支付金额必须大于 0", 422)
    if not openid:
        raise WxPayError("缺少 openid，请重新登录后再试", 401)

    body_obj = {
        "appid": _conf("wxmp_appid"),
        "mchid": _conf("wxpay_mchid"),
        "description": description[:127],
        "out_trade_no": order_no,
        "notify_url": notify_url,
        "amount": {"total": int(total_fen), "currency": "CNY"},
        "payer": {"openid": openid},
    }
    # 签名用的 body 必须和实际发出去的字节完全一致，所以这里只序列化一次
    body = json.dumps(body_obj, ensure_ascii=False, separators=(",", ":"))
    headers = {
        "Authorization": _auth_header("POST", JSAPI_PATH, body),
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "xiats-toolkit/1.0",
    }
    async with httpx.AsyncClient(timeout=20, trust_env=False) as c:
        r = await c.post(API_BASE + JSAPI_PATH, content=body.encode("utf-8"), headers=headers)
    if r.status_code != 200:
        detail = ""
        try:
            detail = r.json().get("message", "")
        except Exception:  # noqa: BLE001
            detail = r.text[:200]
        logger.warning("wxpay jsapi 下单失败 %s: %s", r.status_code, detail)
        raise WxPayError(f"下单失败：{detail or r.status_code}")

    prepay_id = (r.json() or {}).get("prepay_id")
    if not prepay_id:
        raise WxPayError("下单失败：未返回 prepay_id")
    return build_pay_params(prepay_id)


def build_pay_params(prepay_id: str) -> dict:
    """把 prepay_id 组装成 wx.requestPayment 要的五个字段（需要二次签名）。"""
    appid = _conf("wxmp_appid")
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16).upper()
    package = f"prepay_id={prepay_id}"
    paysign = _sign(f"{appid}\n{ts}\n{nonce}\n{package}\n")
    return {
        "appId": appid,
        "timeStamp": ts,
        "nonceStr": nonce,
        "package": package,
        "signType": "RSA",
        "paySign": paysign,
    }


# ---------------------------------------------------------------- 回调解密

def decrypt_notify(resource: dict) -> Optional[dict]:
    """解密回调 resource。返回 None 表示解密失败 —— 即「不是微信发来的」，必须拒绝。

    AES-256-GCM 自带完整性校验：能解开就证明对方持有 APIv3 密钥，
    因此不需要再额外验签。
    """
    key = _conf("wxpay_apiv3_key")
    if not key or not resource:
        return None
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        aesgcm = AESGCM(key.encode("utf-8"))
        plaintext = aesgcm.decrypt(
            (resource.get("nonce") or "").encode("utf-8"),
            base64.b64decode(resource.get("ciphertext") or ""),
            (resource.get("associated_data") or "").encode("utf-8"),
        )
        return json.loads(plaintext.decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        logger.warning("wxpay 回调解密失败：%s", e)
        return None
