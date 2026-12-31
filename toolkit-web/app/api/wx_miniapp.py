"""微信小程序专用接口（toolkit-miniapp 用）：登录 + 微信支付 JSAPI。

为什么单独一套而不复用现有接口：
  · 登录：小程序没有「输账号密码」的习惯，也拿不到 cookie。标准做法是
    wx.login() 拿 code → 服务端 code2session 换 openid → 查绑定发 token。
    首次进来没有账号时，用「手机号快速验证」建号（比让用户想一个用户名靠谱）。
  · 支付：小程序内不能跳虎皮椒的 H5 收银台。必须用自有商户号走微信支付 JSAPI。

入账逻辑（加余额 / 开会员 / 返佣）与虎皮椒回调完全复用同一套，
所以两条支付通道产生的订单、流水、会员记录在后台看起来是一样的。
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import secrets
import time
from datetime import datetime
from typing import Optional
from xml.etree.ElementTree import ParseError

import httpx
from defusedxml import ElementTree as SafeElementTree
from defusedxml.common import DefusedXmlException
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.db import (User, Entitlement, MembershipRecord, PayOrder, RechargeRecord,
                         UsageRecord, WxMpUser, XPayCallbackReplay, get_session,
                         gen_referral_code, get_plan)
from app.core import billing
from app.core import guest as guest_store
from app.core import session_store
from app.core import user_lock
from app.core import settings_store as store
from app.payment import wechat_xpay, wxpay
from app.payment.wxpay import WxPayError
from app.tools import registry

logger = logging.getLogger("wx_miniapp")

router = APIRouter(prefix="/api/wx", tags=["wx-miniapp"])

RECHARGE_MIN = 5.0
RECHARGE_MAX = 1000.0


# ============================================================ 微信开放接口

def _mp_appid() -> str:
    return (store.get_str("wxmp_appid", settings.wxmp_appid) or "").strip()


def _mp_secret() -> str:
    return (store.get_str("wxmp_secret", settings.wxmp_secret) or "").strip()


# 微信开放接口 errcode → 给用户看的、能照着做的中文提示。
# 没列到的 errcode 仍按「微信登录失败（xxx）」兜底 —— 报错里保留原始码，便于对着微信文档查。
#
# ⚠️ 40164 是最容易踩、也最容易误判成「代码坏了」的一条：微信要求**服务器出口 IP**
#    出现在小程序后台的 IP 白名单里，否则连 code2session 都直接拒绝。换服务器、加机器、
#    出口走了 NAT / 弹性 IP 变更，都会让全站微信登录在没有任何代码改动的情况下一起挂掉。
#    修法不在代码里：微信公众平台 → 开发管理 → 开发设置 → IP白名单，把出口 IP 加进去。
#    出口 IP 是多少？跑一次后台「运维面板 → 小程序登录自检」，微信会把它告诉你。
WX_ERR_HINT = {
    "-1": "微信服务繁忙，请稍后再试",
    "40029": "微信登录凭证已失效，请退出小程序后重进再试",
    "40125": "小程序 AppSecret 不正确，请联系管理员在后台重新配置",
    "40164": "服务器 IP 不在小程序 IP 白名单内，请联系管理员添加后重试",
    "40226": "该微信账号被微信安全策略拦截，暂时无法登录",
    "45011": "微信登录请求过于频繁，请稍后再试",
}


def _wx_fail(data: dict, default: str, status: int = 401) -> HTTPException:
    """把微信的错误响应翻译成 HTTPException，并留下够用的日志。

    `default` 是没命中 WX_ERR_HINT 时的兜底文案，用 `{code}` 占位原始 errcode。

    只记 errcode / errmsg 两个字段，不整包落日志 —— 异常响应也可能携带 session_key。
    errmsg 必须记：40164 时它形如 `invalid ip 1.2.3.4 ipv6 ..., not in whitelist`，
    是拿到「该把哪个 IP 加进白名单」的唯一线索。
    """
    code_str = str(data.get("errcode", "unknown"))
    logger.warning("微信接口失败 errcode=%s errmsg=%s", code_str, data.get("errmsg", ""))
    hint = WX_ERR_HINT.get(code_str)
    return HTTPException(status, hint or default.format(code=code_str))


async def _code2session(code: str) -> dict:
    """用 wx.login 的 code 换 openid / unionid / session_key。"""
    if not (_mp_appid() and _mp_secret()):
        raise HTTPException(501, "小程序登录未配置，请联系管理员")
    async with httpx.AsyncClient(timeout=10, trust_env=False) as c:
        r = await c.get(
            "https://api.weixin.qq.com/sns/jscode2session",
            params={
                "appid": _mp_appid(),
                "secret": _mp_secret(),
                "js_code": code,
                "grant_type": "authorization_code",
            },
        )
    data = r.json() if r.status_code == 200 else {}
    if not data.get("openid"):
        # 40029 = code 无效（常见于 code 被用过一次，或前后端 appid 不一致）
        # 40164 = 出口 IP 不在小程序 IP 白名单（见 WX_ERR_HINT）
        raise _wx_fail(data, "微信登录失败（{code}），请重试")
    return data


async def diagnose() -> dict:
    """小程序登录链路自检（后台运维面板调用，管理员可见）。

    做法：拿一个**故意无效**的 js_code 去打一次 code2session。微信是先校验调用方 IP、
    再校验 code，所以返回的 errcode 正好把三种状态分得干干净净：
      · 40029 → 白名单和 AppID/Secret 都没问题（只是 code 是假的），登录链路是通的
      · 40164 → 出口 IP 不在小程序 IP 白名单；errmsg 里带着微信看到的那个 IP，抄进后台即可
      · 40125 → AppSecret 填错了
    假 code 不会消耗任何配额，也不会产生登录态。
    """
    appid, secret = _mp_appid(), _mp_secret()
    if not (appid and secret):
        missing = "AppID" if not appid else "AppSecret"
        return {"ok": False, "configured": False,
                "message": f"小程序 {missing} 未配置（后台『系统设置 → 支付』填写）"}

    try:
        async with httpx.AsyncClient(timeout=10, trust_env=False) as c:
            r = await c.get(
                "https://api.weixin.qq.com/sns/jscode2session",
                params={"appid": appid, "secret": secret,
                        "js_code": "diagnose-invalid-code",
                        "grant_type": "authorization_code"},
            )
        data = r.json() if r.status_code == 200 else {}
    except httpx.HTTPError as e:
        return {"ok": False, "configured": True,
                "message": f"连不上微信接口（{type(e).__name__}），请检查服务器出网与 DNS"}

    code_str = str(data.get("errcode", "unknown"))
    errmsg = str(data.get("errmsg", ""))
    result = {"ok": False, "configured": True, "errcode": code_str, "appid": appid}

    if code_str == "40029":
        # 假 code 被拒 = 前面的关卡全过了，这正是我们要的「一切正常」
        result.update(ok=True, message="小程序登录链路正常：AppID/AppSecret 有效，出口 IP 已在白名单内")
        return result
    if code_str == "40164":
        ips = re.findall(r"\d{1,3}(?:\.\d{1,3}){3}", errmsg)
        ip = ips[0] if ips else "（见服务器日志）"
        result.update(egress_ip=ip, message=(
            f"服务器出口 IP {ip} 不在小程序 IP 白名单内 —— 这就是微信登录报 40164 的原因。"
            f"到「微信公众平台 → 开发管理 → 开发设置 → IP白名单」把它加进去，即时生效"))
        return result
    if code_str == "40125":
        result.update(message="小程序 AppSecret 不正确，请在后台『系统设置 → 支付』重新填写")
        return result
    if code_str == "40013":
        result.update(message="小程序 AppID 不正确，请核对后台『系统设置 → 支付』的 AppID")
        return result
    result.update(message=f"微信返回 errcode={code_str}：{errmsg or '无 errmsg'}")
    return result


# access_token 有效期 7200 秒，微信侧对获取频率有限制，必须缓存。
# 单进程内存缓存足够：多 worker 时各自持有一份，重复获取不会导致旧 token 失效
# （微信在过期前会同时保留新旧 token）。
_token_cache: dict = {"value": "", "expire_at": 0.0}


async def _access_token() -> str:
    now = time.time()
    if _token_cache["value"] and _token_cache["expire_at"] > now + 60:
        return _token_cache["value"]
    async with httpx.AsyncClient(timeout=10, trust_env=False) as c:
        r = await c.get(
            "https://api.weixin.qq.com/cgi-bin/token",
            params={
                "grant_type": "client_credential",
                "appid": _mp_appid(),
                "secret": _mp_secret(),
            },
        )
    data = r.json() if r.status_code == 200 else {}
    tok = data.get("access_token")
    if not tok:
        raise _wx_fail(data, "微信接口暂时不可用（{code}），请稍后重试", status=502)
    _token_cache["value"] = tok
    _token_cache["expire_at"] = now + int(data.get("expires_in", 7200))
    return tok


async def _get_phone(phone_code: str) -> str:
    """手机号快速验证：用 button open-type=getPhoneNumber 回调里的 code 换手机号。"""
    tok = await _access_token()
    async with httpx.AsyncClient(timeout=10, trust_env=False) as c:
        r = await c.post(
            "https://api.weixin.qq.com/wxa/business/getuserphonenumber",
            params={"access_token": tok},
            json={"code": phone_code},
        )
    data = r.json() if r.status_code == 200 else {}
    if data.get("errcode") not in (0, None):
        raise _wx_fail(data, "手机号验证失败（{code}），请重试或改用账号密码注册", status=400)
    phone = ((data.get("phone_info") or {}).get("purePhoneNumber") or "").strip()
    if not phone:
        raise HTTPException(400, "未获取到手机号，请重试")
    return phone


# ============================================================ 登录

class MpLoginIn(BaseModel):
    code: str                                  # wx.login 的 code
    phone_code: Optional[str] = None           # getPhoneNumber 的 code（首次建号才需要）
    referral_code: Optional[str] = None        # 邀请码（扫码/分享进来时带）


def _unique_username(s, base: str) -> str:
    """手机号可能已被别的账号占用（比如早先用手机号当用户名注册过网页版），
    这时追加随机后缀，避免建号直接失败。"""
    name = base
    for _ in range(5):
        if not s.exec(select(User).where(User.username == name)).first():
            return name
        name = f"{base}_{secrets.token_hex(2)}"
    raise HTTPException(409, "用户名冲突，请稍后重试")


def _reclaimable_shell(s, user_id: int) -> bool:
    """该账号是否是「可放弃的空壳号」—— 只发生过微信一键登录建号那一下，之后什么都没做过。

    用途见 mp_bind：把绑在空壳号上的 openid 转移到用户真正的账号，修掉「一人两号」。
    判定从严，下面任何一条沾边就不算空壳（宁可让用户走人工，也不能把有资产的号丢了）：
    管理员 / 有余额或佣金 / 开过付费订阅 / 有过会员流水 / 有过用量 / 有过充值 /
    有已支付订单 / 名下有下线。
    """
    u = s.get(User, user_id)
    if not u or u.is_admin:
        return False
    if round(u.balance, 2) > 0 or round(u.commission_balance, 2) > 0:
        return False
    checks = (
        select(Entitlement).where(Entitlement.user_id == user_id,
                                  Entitlement.plan_code != "free"),
        select(MembershipRecord).where(MembershipRecord.user_id == user_id),
        select(UsageRecord).where(UsageRecord.user_id == user_id),
        select(RechargeRecord).where(RechargeRecord.user_id == user_id),
        select(PayOrder).where(PayOrder.user_id == user_id, PayOrder.status == "paid"),
        select(User).where(User.referrer_id == user_id),
    )
    return not any(s.exec(q).first() for q in checks)


class MpGuestIn(BaseModel):
    code: str                                  # wx.login 的 code（静默取，不需要用户授权）


@router.post("/mp/guest")
async def mp_guest(body: MpGuestIn):
    """游客身份：小程序启动时静默换一个 guest token，**不建账号、不算注册**。

    2026-09 小程序免费开放后，未登录也能解析并保存视频（每天 N 次，额度矩阵的 anon 档）。
    额度必须挂在一个换不掉的标识上，否则清缓存就能刷出无限次——openid 正好合适：
    wx.login 不需要用户授权、拿不到任何个人信息，只是「这台微信上的这个人」的稳定编号。

    返回：
      guest_token  随后请求带 X-Guest-Token 上行（见 app/core/guest.py）
      bound        该 openid 是否已经绑过平台账号 —— 小程序据此提示「你已注册，去登录」，
                   但**不自动登录**：登录要用户自己点，且要先勾选用户协议。
      quota        今日免费额度，首页直接显示，省一次请求
    """
    sess = await _code2session(body.code)
    openid = sess["openid"]
    g = guest_store.ensure(openid, sess.get("unionid"), client="miniapp")
    with get_session() as s:
        bound = bool(s.exec(select(WxMpUser).where(WxMpUser.openid == openid)).first())
    return {"guest_token": g["token"], "bound": bound,
            "quota": guest_store.quota_view(g)}


@router.post("/mp/login")
async def mp_login(body: MpLoginIn):
    """小程序登录。

    两段式：
      1) 只传 code：已绑定 → 直接发 token；未绑定 → 返回 {token: null, need_phone: true}，
         前端据此展示「手机号快速验证」按钮。
      2) 传 code + phone_code：换手机号 → 建号 + 建绑定 → 发 token。

    注意 code 是一次性的：第二段必须用新的 wx.login code（前端已按此实现）。
    """
    sess = await _code2session(body.code)
    openid = sess["openid"]
    unionid = sess.get("unionid")
    created = False          # 本次是否新建了账号（前端据此弹「默认密码」提示）


    with get_session() as s:
        bind = s.exec(select(WxMpUser).where(WxMpUser.openid == openid)).first()

        if not bind and not body.phone_code:
            # 没绑定也没给手机号：告诉前端「需要手机号」，而不是直接报错
            return {"token": None, "need_phone": True}

        if not bind:
            phone = await _get_phone(body.phone_code)
            # 同一手机号可能之前在网页端注册过 —— 优先复用那个账号，避免一人两号、
            # 余额和会员分散在两边。
            user = s.exec(select(User).where(User.username == phone)).first()
            if not user:
                if not store.feature_enabled("allow_register"):
                    raise HTTPException(403, "未开放注册")
                referrer_id = None
                if body.referral_code:
                    ref = s.exec(select(User).where(User.referral_code == body.referral_code)).first()
                    if ref:
                        referrer_id = ref.id
                # Set a password explicitly after account verification.
                ph, pwd_salt = "", ""
                user = User(
                    username=_unique_username(s, phone),
                    password_hash=ph,
                    salt=pwd_salt,
                    referrer_id=referrer_id,
                    referral_code=gen_referral_code(s),
                    is_svip=store.get_bool("reg_default_svip", settings.reg_default_svip),
                )
                s.add(user)
                s.commit()
                s.refresh(user)
                created = True

            bind = WxMpUser(openid=openid, unionid=unionid, user_id=user.id, phone=phone)
            s.add(bind)
            s.commit()
            s.refresh(bind)
        else:
            user = s.get(User, bind.user_id)
            if not user:
                # 绑定还在但账号被删了：清掉脏绑定，让用户重新走建号流程
                s.delete(bind)
                s.commit()
                raise HTTPException(404, "账号不存在，请重新登录")
            # 锁定账号不发 token。放在回写 last_login_at 之前：被锁的号不该刷新登录时间。
            if user_lock.is_locked(s, user.id):
                raise HTTPException(403, user_lock.LOCKED_DETAIL)
            if unionid and not bind.unionid:
                bind.unionid = unionid
            bind.last_login_at = datetime.utcnow()
            s.add(bind)
            s.commit()

        uid = user.id
        username = user.username
        is_admin = user.is_admin
        is_svip = user.is_svip
        balance = round(user.balance, 2)

    # 这个 openid 之前以游客身份用过的话，回填一笔归属，运营才看得到「游客→注册」的转化。
    guest_store.attach_user(openid, uid)

    tok = session_store.create(uid, "miniapp")
    return {
        "token": tok,
        "username": username,
        "balance": balance,
        "is_admin": is_admin,
        "is_svip": is_svip,

        # 复用已有账号或老用户登录时为 False，不打扰。
        "created": created,
        "phone": "",
    }


# ============================================================ 小程序码扫码登录（网页端用）
#
# 网页端不想输账号密码时，可以用小程序扫码登录：
#   1) 网页调 /qr/create 拿一张小程序码（scene=ticket）与 ticket
#   2) 网页开始轮询 /qr/status/{ticket}
#   3) 用户用微信扫码 → 拉起小程序的 pages/scan-login，小程序端（已登录）调 /qr/scan 标记「已扫」
#   4) 用户在小程序里点「确认登录」→ /qr/confirm 用**小程序当前账号**换一个网页端会话 token
#   5) 网页轮询到 confirmed，拿 token 落本地，登录完成
#
# 安全要点：
#   · ticket 一次性，确认后立刻作废（防重放）
#   · 只有登录态的小程序用户才能 scan/confirm —— 谁确认的就登录成谁
#   · 5 分钟过期；过期后网页端换一张新码
#   · token 只在 confirmed 那一次返回，取走即从存储里抹掉

_QR_PREFIX = "wxqr:"
_QR_TTL = 300                       # 二维码有效期（秒）
_mem_qr: dict[str, tuple[dict, float]] = {}   # 无 Redis 时的进程内兜底（仅单进程 dev 有效）


def _qr_redis():
    """复用登录态那套 Redis 客户端；没配 WXV_REDIS_URL 时返回 None，走进程内兜底。"""
    try:
        return session_store._redis()      # noqa: SLF001 —— 有意复用同一个连接池
    except Exception:  # noqa: BLE001
        return None


def _qr_set(ticket: str, data: dict) -> None:
    r = _qr_redis()
    if r is not None:
        r.setex(_QR_PREFIX + ticket, _QR_TTL, json.dumps(data, ensure_ascii=False))
        return
    _mem_qr[ticket] = (data, time.time() + _QR_TTL)
    # 兜底存储没有 TTL，顺手清掉过期项，别让进程内字典无限涨
    for k in [k for k, (_, exp) in _mem_qr.items() if exp < time.time()]:
        _mem_qr.pop(k, None)


def _qr_get(ticket: str) -> Optional[dict]:
    r = _qr_redis()
    if r is not None:
        raw = r.get(_QR_PREFIX + ticket)
        if not raw:
            return None
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return None
    row = _mem_qr.get(ticket)
    if not row:
        return None
    data, exp = row
    if exp < time.time():
        _mem_qr.pop(ticket, None)
        return None
    return data


def _qr_del(ticket: str) -> None:
    r = _qr_redis()
    if r is not None:
        r.delete(_QR_PREFIX + ticket)
        return
    _mem_qr.pop(ticket, None)


async def _wxacode_unlimited(scene: str, page: str) -> bytes:
    """生成小程序码（getwxacodeunlimit）。成功返回图片字节，失败抛 HTTPException。

    check_path=False + env_version：小程序还没发布正式版时也能生成能扫开的码，
    否则未发布的页面会直接报「path 不存在」。
    """
    tok = await _access_token()
    env_version = store.get_str("wxmp_env_version", settings.wxmp_env_version) or "release"
    async with httpx.AsyncClient(timeout=15, trust_env=False) as c:
        r = await c.post(
            "https://api.weixin.qq.com/wxa/getwxacodeunlimit",
            params={"access_token": tok},
            json={
                "scene": scene,
                "page": page,
                "check_path": False,
                "env_version": env_version,
                "width": 280,
                "auto_color": False,
                "is_hyaline": False,
            },
        )
    ctype = (r.headers.get("content-type") or "").lower()
    # 微信这个接口成功时回二进制图片、失败时回 JSON，只能靠 content-type 分辨
    if r.status_code == 200 and "json" not in ctype:
        return r.content
    detail = ""
    try:
        body = r.json()
        detail = f"{body.get('errcode')} {body.get('errmsg', '')}".strip()
    except Exception:  # noqa: BLE001
        detail = r.text[:200]
    logger.warning("生成小程序码失败：%s", detail)
    raise HTTPException(502, f"生成小程序码失败（{detail}），请稍后重试或改用账号密码登录")


@router.post("/qr/create")
async def qr_create():
    """网页端请求一张扫码登录用的小程序码。公开接口 —— 这时用户还没登录。"""
    if not (_mp_appid() and _mp_secret()):
        raise HTTPException(501, "小程序登录未配置，请联系管理员")
    # scene 最长 32 字符，hex(16) 正好 32
    ticket = secrets.token_hex(16)
    page = (store.get_str("wxmp_scan_login_page", settings.wxmp_scan_login_page)
            or "pages/scan-login/scan-login")
    img = await _wxacode_unlimited(ticket, page)
    _qr_set(ticket, {"status": "pending", "user_id": 0, "token": "",
                     "created_at": int(time.time())})
    return {
        "ticket": ticket,
        "expires_in": _QR_TTL,
        "image": "data:image/png;base64," + base64.b64encode(img).decode(),
    }


@router.get("/qr/status/{ticket}")
def qr_status(ticket: str):
    """网页端轮询。confirmed 时返回 token，并**立刻作废** ticket（一次性）。"""
    data = _qr_get(ticket)
    if not data:
        return {"status": "expired"}
    st = data.get("status") or "pending"
    if st != "confirmed":
        return {"status": st}
    token = data.get("token") or ""
    username = data.get("username") or ""
    _qr_del(ticket)                      # 取走即焚，防止同一张码被重复兑换
    return {"status": "confirmed", "token": token, "username": username}


class QrTicketIn(BaseModel):
    ticket: str


def _qr_load_active(ticket: str) -> dict:
    data = _qr_get((ticket or "").strip())
    if not data:
        raise HTTPException(410, "二维码已过期，请在网页端刷新后重新扫码")
    if data.get("status") == "confirmed":
        raise HTTPException(409, "这张二维码已经用过了，请刷新后重新扫码")
    return data


@router.post("/qr/scan")
def qr_scan(body: QrTicketIn, user: User = Depends(get_current_user)):
    """小程序扫码后先标记「已扫」，网页端据此把二维码改成「请在手机上确认」。"""
    data = _qr_load_active(body.ticket)
    data["status"] = "scanned"
    _qr_set(body.ticket.strip(), data)
    return {"ok": True, "status": "scanned", "username": user.username}


@router.post("/qr/confirm")
def qr_confirm(body: QrTicketIn, user: User = Depends(get_current_user)):
    """用户在小程序里点「确认登录」：用当前小程序账号签发一个**网页端**会话 token。

    channel 传 web —— 单点登录开关打开时，这次登录只顶掉网页端的旧会话，
    小程序自己这一端不掉线。
    """
    ticket = (body.ticket or "").strip()
    data = _qr_load_active(ticket)
    tok = session_store.create(user.id, "web")
    data.update({"status": "confirmed", "user_id": user.id,
                 "token": tok, "username": user.username})
    _qr_set(ticket, data)
    return {"ok": True, "status": "confirmed"}


@router.post("/qr/cancel")
def qr_cancel(body: QrTicketIn, user: User = Depends(get_current_user)):
    """用户在小程序里点「取消」：直接作废，网页端轮询到 expired 会提示重新扫码。"""
    _qr_del((body.ticket or "").strip())
    return {"ok": True, "status": "canceled"}


@router.get("/mp/bound")
def mp_bound(user: User = Depends(get_current_user)):
    """当前账号是否已绑定微信（「设置」页展示用）。"""
    with get_session() as s:
        u = s.get(User, user.id)
        bind = s.exec(select(WxMpUser).where(WxMpUser.user_id == user.id)).first()
        return {
            "bound": bool(bind),
            "phone": (bind.phone if bind else ""),
            # 解绑的前置条件：没密码就解绑等于把自己锁死，前端据此先引导设密码
            "has_password": bool(u and u.password_hash),
        }


class MpBindIn(BaseModel):
    code: str                                  # wx.login 的 code


@router.post("/mp/bind")
async def mp_bind(body: MpBindIn, user: User = Depends(get_current_user)):
    """把当前登录账号与当前微信绑定。

    解决的问题：网页端用「非手机号」用户名注册的老用户（如 zhangsan），在小程序里
    只能用账号密码登录，拿不到 openid —— 既用不了微信一键登录，也付不了款
    （/pay/jsapi 需要 openid）。让他们登录后主动绑一次即可。

    规则（有意从严，避免产生说不清的账号关系）：
      · 一个账号只能绑一个微信；已绑别的微信 → 拒绝，让用户先解绑
      · 一个微信只能绑一个账号；该微信已被别人绑 → 一般拒绝，**只有对方是空壳号时才转移**
        （见下方 _reclaimable_shell；这是修「一人两号」的关键，不涉及任何资产合并）
      · 重复绑同一个微信 → 幂等返回成功，不报错
    账号合并（把另一个号的余额/会员并过来）仍不在此处理，需要人工。
    """
    sess = await _code2session(body.code)
    openid = sess["openid"]
    unionid = sess.get("unionid")

    with get_session() as s:
        mine = s.exec(select(WxMpUser).where(WxMpUser.user_id == user.id)).first()
        if mine:
            if mine.openid == openid:
                if unionid and not mine.unionid:
                    mine.unionid = unionid
                    s.add(mine); s.commit()
                return {"ok": True, "bound": True, "phone": mine.phone}
            raise HTTPException(409, "当前账号已绑定另一个微信，请先解绑后再试")

        other = s.exec(select(WxMpUser).where(WxMpUser.openid == openid)).first()
        if other:
            # 高频误操作：用户先点「微信一键登录」，后端按手机号没匹配到他的老账号
            # （老账号用户名不是手机号），于是建了个空壳号并把 openid 绑上去；用户随后才
            # 用账号密码登进老号。此时若一律 409，他永远绑不上，还落下一人两号。
            # 只要那个号确实什么都没发生过，就把绑定转移到当前账号——空壳没有资产，
            # 转移不等于合并，不会丢任何东西。
            if _reclaimable_shell(s, other.user_id):
                logger.warning("微信绑定转移：openid=%s… 空壳账号 user_id=%s → user_id=%s",
                               openid[:8], other.user_id, user.id)
                other.user_id = user.id
                other.last_login_at = datetime.utcnow()
                s.add(other)
                s.commit()
                return {"ok": True, "bound": True, "phone": other.phone, "moved": True}
            raise HTTPException(409, "该微信已绑定其它账号，请先在那个账号里解绑")

        bind = WxMpUser(openid=openid, unionid=unionid, user_id=user.id,
                        phone="", last_login_at=datetime.utcnow())
        s.add(bind)
        try:
            s.commit()
        except Exception:  # noqa: BLE001
            # openid 上有唯一索引：两个请求同时走到这里时，后提交的会撞唯一键。
            # 这是并发下的正常结果，按「已被别人绑」处理，不是 500。
            s.rollback()
            raise HTTPException(409, "该微信已绑定其它账号，请先在那个账号里解绑")

    return {"ok": True, "bound": True, "phone": ""}


@router.post("/mp/unbind")
def mp_unbind(user: User = Depends(get_current_user)):
    """解除当前账号的微信绑定。

    ⚠️ 必须先有密码才允许解绑：微信一键登录建的账号 password_hash 为空，解绑之后
    既没有微信入口、也没有密码可登，等于把自己锁在门外。先去 /api/me/password
    设一个密码（该接口对无密码账号免校验原密码）。
    """
    with get_session() as s:
        u = s.get(User, user.id)
        if not u:
            raise HTTPException(404, "账号不存在")
        if not u.password_hash:
            raise HTTPException(400, "当前账号还没有设置密码，解绑后将无法登录。请先在「设置 → 密码」里设置密码")
        bind = s.exec(select(WxMpUser).where(WxMpUser.user_id == user.id)).first()
        if not bind:
            return {"ok": True, "bound": False}
        s.delete(bind)
        s.commit()
    return {"ok": True, "bound": False}


# ============================================================ 支付


class XPayOrderIn(BaseModel):
    """The only client-controlled XPay order inputs."""

    model_config = ConfigDict(extra="forbid")

    product_id: str
    code: str


def _raise_xpay(error: wechat_xpay.XPayError) -> None:
    raise HTTPException(error.code, error.message) from None


def _delete_pending_xpay_order(order_no: str, user_id: int) -> None:
    """Remove an unusable order after signed payment construction fails."""
    with get_session() as s:
        order = s.exec(select(PayOrder).where(
            PayOrder.order_no == order_no,
            PayOrder.user_id == user_id,
            PayOrder.method == "wx_xpay",
            PayOrder.status == "pending",
        )).first()
        if order is not None:
            s.delete(order)
            s.commit()


@router.post("/xpay/order")
async def xpay_order(body: XPayOrderIn, user: User = Depends(get_current_user)):
    """Create a server-authoritative XPay subscription order."""
    try:
        product = wechat_xpay.product_for(body.product_id)
    except wechat_xpay.XPayError as error:
        _raise_xpay(error)

    # A fresh wx.login code is exchanged for every order.  session_key is
    # used in-memory for the user signature and is never persisted or logged.
    wx_session = await _code2session(body.code)
    openid = wx_session.get("openid")
    session_key = wx_session.get("session_key")
    if not isinstance(openid, str) or not openid.strip():
        raise HTTPException(401, "微信登录态无效，请重试")
    if not isinstance(session_key, str) or not session_key.strip():
        raise HTTPException(401, "微信登录态已失效，请重新登录")
    openid = openid.strip()

    with get_session() as s:
        binding = s.exec(select(WxMpUser).where(
            WxMpUser.user_id == user.id,
            WxMpUser.openid == openid,
        )).first()
        if binding is None:
            raise HTTPException(403, "当前微信身份未绑定到登录账号")
        if product.kind == "recharge":
            # 充值档位的价格就在商品表里（与微信后台的商品一一对应），没有第二处可比对
            amount_fen = product.price_fen
            amount = round(amount_fen / 100, 2)
        else:
            try:
                amount = billing.subscription_price(s, product.plan, product.period)
            except billing.BillingError as error:
                raise HTTPException(error.code, error.message) from None
            amount_fen = int(round(amount * 100))
            if amount_fen != product.price_fen:
                raise HTTPException(422, "套餐价格与虚拟支付商品配置不一致")
        try:
            config = wechat_xpay.load_config()
            config.require_app_key()
        except wechat_xpay.XPayError as error:
            _raise_xpay(error)

        order_no = f"XP{int(time.time() * 1000)}{secrets.token_hex(4)}"
        s.add(PayOrder(
            order_no=order_no,
            user_id=user.id,
            amount=amount,
            method="wx_xpay",
            status="pending",
            kind=product.kind,
            # 充值订单不带套餐字段：发货时 _validate_xpay_order 会按 kind 反过来校验，
            # 带了值就说明订单被改过
            tool=product.plan,
            plan_code=product.plan,
            period=product.period,
            product_id=product.product_id,
            xpay_env=config.env,
        ))
        s.commit()

    try:
        payment = wechat_xpay.build_payment(
            product.product_id, order_no, session_key, amount_fen
        )
    except wechat_xpay.XPayError as error:
        _delete_pending_xpay_order(order_no, user.id)
        _raise_xpay(error)
    except Exception:  # noqa: BLE001 - response/logs must never expose credentials
        _delete_pending_xpay_order(order_no, user.id)
        raise HTTPException(502, "虚拟支付参数构造失败") from None
    if (
        not isinstance(payment, dict)
        or type(payment.get("env")) is not int
        or payment["env"] != config.env
    ):
        _delete_pending_xpay_order(order_no, user.id)
        raise HTTPException(503, "虚拟支付环境已变更，请重新发起支付")

    return {
        "order_no": order_no,
        "product_id": product.product_id,
        "amount": round(amount, 2),
        "payment": payment,
    }


@router.get("/xpay/status/{order_no}")
def xpay_status(order_no: str, user: User = Depends(get_current_user)):
    """Return the current user's order status without exposing order facts."""
    with get_session() as s:
        order = s.exec(select(PayOrder).where(
            PayOrder.order_no == order_no,
            PayOrder.user_id == user.id,
        )).first()
        if order is None:
            raise HTTPException(404, "订单不存在")
        return {
            "order_no": order.order_no,
            "status": order.status,
            "paid_at": order.paid_at,
            "refunded_at": order.refunded_at,
        }


def _callback_message_format(content_type: str) -> str:
    return "xml" if "xml" in (content_type or "").lower() else "json"


def _callback_response(message_format: str, *, success: bool, status_code: int = 200):
    err_code = 0 if success else 1
    err_msg = "success" if success else "failed"
    if message_format == "xml":
        body = (
            f"<xml><ErrCode>{err_code}</ErrCode>"
            f"<ErrMsg><![CDATA[{err_msg}]]></ErrMsg></xml>"
        )
        return Response(body, status_code=status_code, media_type="application/xml")
    return JSONResponse(
        {"ErrCode": err_code, "ErrMsg": err_msg}, status_code=status_code
    )


def _parse_callback_xml(text: str) -> dict:
    root = SafeElementTree.fromstring(
        text, forbid_dtd=True, forbid_entities=True, forbid_external=True
    )
    if root.tag != "xml":
        raise ValueError("invalid XML root")

    # Reject duplicate sibling fields and structures deeper than the fixed
    # root -> object -> scalar callback schema before extracting any values.
    stack = [(root, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > 2:
            raise ValueError("XML nesting is too deep")
        seen: set[str] = set()
        for child in list(node):
            if child.tag in seen:
                raise ValueError("duplicate XML field")
            seen.add(child.tag)
            stack.append((child, depth + 1))

    top_scalar_fields = {
        "ToUserName", "FromUserName", "CreateTime", "MsgType", "Event",
        "OpenId", "OutTradeNo", "Env", "MchOrderId", "RetCode", "RetMsg",
    }
    nested_fields = {
        "WeChatPayInfo": {"MchOrderNo", "TransactionId", "PaidTime"},
        "GoodsInfo": {"ProductId", "Quantity", "OrigPrice", "ActualPrice", "Attach"},
    }
    payload: dict = {}
    for child in list(root):
        if child.tag in top_scalar_fields:
            if list(child):
                raise ValueError("invalid XML scalar")
            payload[child.tag] = child.text or ""
            continue
        allowed_nested = nested_fields.get(child.tag)
        if allowed_nested is None:
            continue
        value = {}
        for nested in list(child):
            if nested.tag in allowed_nested:
                if list(nested):
                    raise ValueError("invalid XML scalar")
                value[nested.tag] = nested.text or ""
        payload[child.tag] = value

    # XML has no scalar number type. Normalize only the documented numeric
    # fields; JSON must already provide actual integers.
    def normalize_int(container: dict, key: str) -> None:
        value = container.get(key)
        if isinstance(value, str) and value and value.isascii() and value.isdigit():
            container[key] = int(value)

    for key in ("CreateTime", "Env", "RetCode"):
        normalize_int(payload, key)
    goods = payload.get("GoodsInfo")
    if isinstance(goods, dict):
        for key in ("Quantity", "OrigPrice", "ActualPrice"):
            normalize_int(goods, key)
    return payload


def _parse_callback_body(raw: bytes, message_format: str) -> dict:
    if not raw or len(raw) > 256 * 1024:
        raise ValueError("invalid callback body")
    text = raw.decode("utf-8")
    if "\x00" in text:
        raise ValueError("callback body must be UTF-8")
    if text.startswith("\ufeff"):
        text = text[1:]
    if message_format == "xml":
        return _parse_callback_xml(text)

    def reject_duplicate_keys(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate JSON key")
            value[key] = item
        return value

    payload = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    if not isinstance(payload, dict):
        raise ValueError("invalid JSON message")
    return payload


def _callback_text(payload: dict, key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise wechat_xpay.XPayError("回调字段无效")
    return value.strip()


def _callback_int(payload: dict, key: str) -> int:
    value = payload.get(key)
    if type(value) is int:
        return value
    raise wechat_xpay.XPayError("回调字段无效")


def _callback_object(payload: dict, key: str) -> dict:
    value = payload.get(key)
    if not isinstance(value, dict):
        raise wechat_xpay.XPayError("回调字段无效")
    return value


def _callback_order(session, order_no: str) -> PayOrder:
    order = session.exec(select(PayOrder).where(
        PayOrder.order_no == order_no,
        PayOrder.method == "wx_xpay",
    )).first()
    if order is None:
        raise wechat_xpay.XPayError("虚拟支付订单不存在", 404)
    return order


def _validate_callback_owner(session, order: PayOrder, openid: str, env: int) -> None:
    if type(order.xpay_env) is not int or env != order.xpay_env:
        raise wechat_xpay.XPayError("回调支付环境不匹配")
    binding = session.exec(select(WxMpUser).where(
        WxMpUser.user_id == order.user_id,
        WxMpUser.openid == openid,
    )).first()
    if binding is None:
        raise wechat_xpay.XPayError("回调用户不匹配")


def _process_goods_callback(payload: dict) -> None:
    order_no = _callback_text(payload, "OutTradeNo")
    openid = _callback_text(payload, "OpenId")
    env = _callback_int(payload, "Env")
    pay_info = _callback_object(payload, "WeChatPayInfo")
    provider_id = _callback_text(pay_info, "TransactionId")
    goods = _callback_object(payload, "GoodsInfo")
    product_id = _callback_text(goods, "ProductId")
    quantity = _callback_int(goods, "Quantity")
    paid_fen = _callback_int(goods, "ActualPrice")

    with get_session() as s:
        order = _callback_order(s, order_no)
        _validate_callback_owner(s, order, openid, env)
        product = wechat_xpay.product_for(order.product_id)
        if product_id != order.product_id or quantity != 1:
            raise wechat_xpay.XPayError("回调商品信息不匹配")
        if paid_fen != product.price_fen or paid_fen != int(round(order.amount * 100)):
            raise wechat_xpay.XPayError("回调支付金额不匹配")
        billing.settle_xpay_order(s, order.order_no, provider_id, paid_fen)


def _process_refund_callback(payload: dict) -> None:
    # Pending or failed refund notifications are terminally acknowledged: only
    # RetCode == 0 is allowed to alter an entitlement.
    if _callback_int(payload, "RetCode") != 0:
        return
    order_no = _callback_text(payload, "MchOrderId")
    openid = _callback_text(payload, "OpenId")
    env = _callback_int(payload, "Env")
    with get_session() as s:
        order = _callback_order(s, order_no)
        _validate_callback_owner(s, order, openid, env)
        billing.refund_xpay_order(s, order.order_no)


def _redacted_identifier(value) -> str:
    if not isinstance(value, str) or not value:
        return "none"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:10]


def _reserve_callback_replay(
    signature: str,
    timestamp: str,
    nonce: str,
    method: str,
    body_sha256: str,
    *,
    allow_create: bool = True,
) -> tuple[int, bool]:
    """Atomically bind one signed triple to a method and exact body.

    Returns ``(record_id, already_succeeded)``. ``allow_create=False`` permits
    only an already-reserved byte-identical retry. Processing/failed identical
    retries are allowed through so the lifecycle transaction can complete;
    successful duplicates can be acknowledged without another mutation pass.
    """
    with get_session() as s:
        if allow_create:
            replay = XPayCallbackReplay(
                signature=signature,
                timestamp=timestamp,
                nonce=nonce,
                method=method,
                body_sha256=body_sha256,
                status="processing",
            )
            s.add(replay)
            try:
                s.commit()
                s.refresh(replay)
                return replay.id, False
            except IntegrityError:
                s.rollback()

        existing = s.exec(select(XPayCallbackReplay).where(
            XPayCallbackReplay.signature == signature,
            XPayCallbackReplay.timestamp == timestamp,
            XPayCallbackReplay.nonce == nonce,
        )).first()
        if existing is None:
            code = 401 if not allow_create else 503
            raise wechat_xpay.XPayError("回调防重状态不可用", code)
        if (
            existing.method != method
            or not secrets.compare_digest(existing.body_sha256, body_sha256)
        ):
            raise wechat_xpay.XPayError("回调重放校验失败", 401)
        if existing.status == "succeeded":
            return existing.id, True
        if existing.status not in ("processing", "failed"):
            raise wechat_xpay.XPayError("回调防重状态无效", 503)
        if existing.status == "failed":
            existing.status = "processing"
            s.add(existing)
            s.commit()
        return existing.id, False


def _mark_callback_replay(replay_id: int, status: str) -> None:
    if status not in ("succeeded", "failed"):
        raise ValueError("invalid replay status")
    with get_session() as s:
        replay = s.get(XPayCallbackReplay, replay_id)
        if replay is None:
            raise wechat_xpay.XPayError("回调防重状态不可用", 503)
        # Concurrent identical handlers may finish in either order. Once one
        # succeeds, a later failing peer must not reopen the completed replay.
        if status == "failed" and replay.status == "succeeded":
            return
        replay.status = status
        s.add(replay)
        s.commit()


def _mark_callback_failure_safely(replay_id: int) -> None:
    try:
        _mark_callback_replay(replay_id, "failed")
    except Exception as error:  # noqa: BLE001 - never expose signed query data
        logger.error("XPay 回调防重状态更新失败 exception_type=%s", type(error).__name__)


def _process_xpay_callback(payload: dict) -> None:
    event = payload.get("Event")
    if event == "xpay_goods_deliver_notify":
        _process_goods_callback(payload)
        return
    if event == "xpay_refund_notify":
        _process_refund_callback(payload)
        return

    # Never log arbitrary event text, callback bodies, OpenIds, or order IDs.
    event_label = "xpay_complaint_notify" if event == "xpay_complaint_notify" else "other"
    order_hint = payload.get("OutTradeNo") or payload.get("MchOrderId")
    logger.info(
        "忽略未处理的微信消息事件 event=%s order_hash=%s user_hash=%s",
        event_label,
        _redacted_identifier(order_hint),
        _redacted_identifier(payload.get("OpenId")),
    )


@router.get("/xpay/notify")
def xpay_notify_verify(
    signature: Optional[str] = None,
    timestamp: Optional[str] = None,
    nonce: Optional[str] = None,
    echostr: Optional[str] = None,
):
    """Verify WeChat's plaintext message-push URL and echo its challenge."""
    if (
        not isinstance(echostr, str)
        or not echostr
        or not wechat_xpay.verify_callback_signature(signature, timestamp, nonce)
    ):
        # 配置消息推送 URL 时微信会先打这个 GET。不记日志的话，「Token 填错」与
        # 「URL 根本没被访问到」在服务端看起来一模一样，只能靠猜。
        # 只记形状不记值：signature/nonce 是签名材料，落日志等于削弱验签。
        logger.warning(
            "XPay 回调 URL 校验失败 has_echostr=%s has_sig=%s has_ts=%s has_nonce=%s token_configured=%s",
            bool(echostr), bool(signature), bool(timestamp), bool(nonce),
            bool(wechat_xpay.callback_token()),
        )
        return PlainTextResponse("unauthorized", status_code=401)
    body_sha256 = hashlib.sha256(echostr.encode("utf-8")).hexdigest()
    try:
        replay_id, already_succeeded = _reserve_callback_replay(
            signature, timestamp, nonce, "GET", body_sha256
        )
        if not already_succeeded:
            _mark_callback_replay(replay_id, "succeeded")
    except wechat_xpay.XPayError as error:
        status_code = 401 if error.code == 401 else 503
        return PlainTextResponse("unauthorized", status_code=status_code)
    except Exception:
        return PlainTextResponse("unauthorized", status_code=503)
    return PlainTextResponse(echostr)


@router.post("/xpay/notify")
async def xpay_notify(
    request: Request,
    signature: Optional[str] = None,
    timestamp: Optional[str] = None,
    nonce: Optional[str] = None,
):
    """Process signed plaintext JSON/XML XPay message-push callbacks.

    Configure the WeChat backend message-encryption mode as ``明文模式`` for
    this phase.  Signature verification always precedes body parsing and any
    database access.
    """
    message_format = _callback_message_format(request.headers.get("content-type", ""))
    if not wechat_xpay.verify_callback_signature(
        signature, timestamp, nonce, require_fresh=False
    ):
        # 沙箱联调时最关键的一条日志：能区分「微信压根没推过来」和「推了但被我们拒了」。
        # 若这里反复出现且 has_sig=False，说明小程序虚拟支付的推送不带 query 签名，
        # 需要改用包体里的 PayEventSig（hmac_sha256(app_key, event+'&'+payload)）验签。
        logger.warning(
            "XPay 回调验签失败 format=%s has_sig=%s has_ts=%s has_nonce=%s token_configured=%s",
            message_format, bool(signature), bool(timestamp), bool(nonce),
            bool(wechat_xpay.callback_token()),
        )
        return _callback_response(message_format, success=False, status_code=401)

    raw_body = await request.body()
    try:
        replay_id, already_succeeded = _reserve_callback_replay(
            signature,
            timestamp,
            nonce,
            "POST",
            hashlib.sha256(raw_body).hexdigest(),
            allow_create=wechat_xpay.callback_timestamp_is_fresh(timestamp),
        )
    except wechat_xpay.XPayError as error:
        status_code = error.code if 400 <= error.code <= 599 else 400
        return _callback_response(message_format, success=False, status_code=status_code)
    except Exception as error:  # noqa: BLE001 - never expose signed query data
        logger.error("XPay 回调防重失败 exception_type=%s", type(error).__name__)
        return _callback_response(message_format, success=False, status_code=503)
    if already_succeeded:
        return _callback_response(message_format, success=True)

    try:
        payload = _parse_callback_body(raw_body, message_format)
        _process_xpay_callback(payload)
    except wechat_xpay.XPayError as error:
        _mark_callback_failure_safely(replay_id)
        status_code = error.code if 400 <= error.code <= 599 else 400
        return _callback_response(message_format, success=False, status_code=status_code)
    except (
        DefusedXmlException,
        ParseError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValueError,
    ):
        _mark_callback_failure_safely(replay_id)
        return _callback_response(message_format, success=False, status_code=400)
    except Exception as error:  # noqa: BLE001 - never log message/body/credentials
        _mark_callback_failure_safely(replay_id)
        logger.error("XPay 回调处理失败 exception_type=%s", type(error).__name__)
        return _callback_response(message_format, success=False, status_code=500)

    try:
        _mark_callback_replay(replay_id, "succeeded")
    except Exception as error:  # noqa: BLE001 - retry remains lifecycle-idempotent
        _mark_callback_failure_safely(replay_id)
        logger.error("XPay 回调防重确认失败 exception_type=%s", type(error).__name__)
        return _callback_response(message_format, success=False, status_code=500)

    return _callback_response(message_format, success=True)


# ============================================================ 微信支付 JSAPI

class JsapiIn(BaseModel):
    kind: str = "recharge"                 # recharge / subscription
    amount: Optional[float] = None         # recharge 用（元）
    tool: str = ""                         # subscription 用
    plan_code: str = ""
    period: str = "monthly"                # monthly / yearly


def _notify_url() -> str:
    domain = store.get_str("site_domain", settings.site_domain).rstrip("/")
    return f"{domain}/api/wx/pay/notify"


def _openid_of(user_id: int) -> str:
    with get_session() as s:
        bind = s.exec(select(WxMpUser).where(WxMpUser.user_id == user_id)).first()
        return bind.openid if bind else ""


@router.post("/pay/jsapi")
async def pay_jsapi(body: JsapiIn, user: User = Depends(get_current_user)):
    """小程序下单：建订单 + 微信 JSAPI 下单，返回 wx.requestPayment 参数。

    订单落 PayOrder（method='wxpay'），入账逻辑与虎皮椒共用回调分支，
    所以后台的收入统计/对账不需要为小程序另开一套。
    """
    openid = _openid_of(user.id)
    if not openid:
        # 用账号密码登录进小程序的用户没有 openid，付不了款。
        # ⚠️ 这里**不能**让他去「退出后重新用微信一键登录」—— 那条路会按手机号新建一个
        #    账号，导致一人两号、余额与会员分散。正确做法是就地绑定当前账号。
        raise HTTPException(400, "当前账号未绑定微信，无法使用微信支付。请到「我的 → 设置 → 微信绑定」绑定后再试")

    if body.kind == "subscription":
        if body.plan_code != "all" and registry.tool_billing_mode(body.tool) != "subscription":
            raise HTTPException(400, "该工具不支持套餐订阅")
        with get_session() as s:
            if not get_plan(s, body.plan_code):
                raise HTTPException(404, "套餐不存在")
            try:
                amount = billing.subscription_price(s, body.plan_code, body.period)
            except billing.BillingError as e:
                raise HTTPException(e.code, e.message)
            plan = get_plan(s, body.plan_code)
            plan_name = plan.name if plan else body.plan_code
            order_no = f"W{int(time.time())}{secrets.token_hex(3)}"
            s.add(PayOrder(order_no=order_no, user_id=user.id, amount=amount, method="wxpay",
                           kind="subscription", tool=body.tool or body.plan_code,
                           plan_code=body.plan_code, period=body.period))
            s.commit()
        title = f"{plan_name}-{'年付' if body.period == 'yearly' else '月付'}"
    else:
        amount = float(body.amount or 0)
        if not (RECHARGE_MIN <= amount <= RECHARGE_MAX):
            raise HTTPException(422, f"充值金额需在 {int(RECHARGE_MIN)}-{int(RECHARGE_MAX)} 元之间")
        order_no = f"W{int(time.time())}{secrets.token_hex(3)}"
        with get_session() as s:
            s.add(PayOrder(order_no=order_no, user_id=user.id, amount=amount,
                           method="wxpay", kind="recharge"))
            s.commit()
        title = f"充值{amount:g}元"

    # 元 → 分：必须整数，直接乘会因浮点精度偶发少收一分
    total_fen = int(round(amount * 100))
    try:
        params = await wxpay.create_jsapi_order(order_no, total_fen, title, openid, _notify_url())
    except WxPayError as e:
        # 下单失败的订单留着无害（永远停在 pending），但要让用户看到真实原因
        raise HTTPException(e.code, e.message)

    return {"order_no": order_no, "amount": round(amount, 2), "payment": params}


def _settle(order_no: str) -> None:
    """订单入账：加余额 / 开会员 + 返佣。幂等 —— 微信会重复回调直到收到成功应答。"""
    # 延迟导入避开循环依赖：main 在模块加载时 include 本路由，本函数则在运行时才被调用。
    from app.api.main import _pay_commission

    with get_session() as s:
        o = s.exec(select(PayOrder).where(PayOrder.order_no == order_no)).first()
        if not o:
            logger.warning("wxpay 回调命中未知订单 %s", order_no)
            return
        if o.status == "paid":
            return          # 幂等：重复回调直接放行
        o.status = "paid"
        o.paid_at = datetime.utcnow()
        s.add(o)
        if o.kind == "subscription":
            billing.activate_subscription(s, o.user_id, o.tool, o.plan_code, o.period,
                                          source="wxpay", amount=o.amount, order_no=order_no)
            s.add(RechargeRecord(user_id=o.user_id, amount=o.amount, method="wxpay",
                                 note=f"订阅 {o.tool}/{o.plan_code}/{o.period} {order_no}"))
        else:
            u = s.get(User, o.user_id)
            u.balance = round(u.balance + o.amount, 2)
            s.add(u)
            s.add(RechargeRecord(user_id=u.id, amount=o.amount, method="wxpay",
                                 note=f"微信支付 {order_no}"))
            _pay_commission(s, u, o.amount)
        s.commit()


@router.post("/pay/notify")
async def pay_notify(request: Request):
    """微信支付 V3 异步回调。

    应答约定：成功必须返回 200 + {"code":"SUCCESS"}；否则微信会按 15s/15s/30s… 重试。
    失败时要返回非 200，让它重试 —— 千万不要因为「怕重试」而把失败也答成功。
    """
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        return JSONResponse({"code": "FAIL", "message": "无效请求"}, status_code=400)

    data = wxpay.decrypt_notify(payload.get("resource") or {})
    if not data:
        # 解不开 = 不是微信发的（AES-GCM 自带认证），直接拒绝，绝不入账
        return JSONResponse({"code": "FAIL", "message": "验签失败"}, status_code=401)

    if data.get("trade_state") != "SUCCESS":
        # 关闭/退款等状态不入账，但要答成功，否则微信会一直重推
        return {"code": "SUCCESS"}

    order_no = data.get("out_trade_no") or ""
    paid_fen = int(((data.get("amount") or {}).get("total")) or 0)

    with get_session() as s:
        o = s.exec(select(PayOrder).where(PayOrder.order_no == order_no)).first()
    if not o:
        # 未知订单：答成功避免重试风暴（和虎皮椒回调同一策略）
        logger.warning("wxpay 回调未知订单 %s", order_no)
        return {"code": "SUCCESS"}
    # 金额核对：防止有人拿别的订单号 + 改过的金额来试探
    if paid_fen != int(round(o.amount * 100)):
        logger.error("wxpay 回调金额不符 order=%s 期望=%s 实收=%s",
                     order_no, int(round(o.amount * 100)), paid_fen)
        return JSONResponse({"code": "FAIL", "message": "金额不符"}, status_code=400)

    try:
        _settle(order_no)
    except Exception as e:  # noqa: BLE001
        # 入账失败要让微信重试，不能吞掉——否则用户付了钱余额不到账且没有第二次机会
        logger.exception("wxpay 入账失败 order=%s: %s", order_no, e)
        return JSONResponse({"code": "FAIL", "message": "处理失败"}, status_code=500)

    return {"code": "SUCCESS"}


@router.get("/pay/config")
def pay_config():
    """小程序端探测支付是否可用（未配置时前端只显示余额支付，不显示微信支付）。

    充值档位也从这里下发：金额写死在微信后台的虚拟支付商品上，服务端这张白名单是
    唯一权威来源，前端照着渲染即可，不在小程序里另抄一份价格。
    """
    try:
        wechat_xpay.load_config().require_app_key()
        xpay_enabled = True
    except wechat_xpay.XPayError:
        # 未启用/未配 OfferID/未配 AppKey：前端据此回退到「去网页版充值」
        xpay_enabled = False
    return {
        "wxpay_enabled": wxpay.is_configured(),
        "login_enabled": bool(_mp_appid() and _mp_secret()),
        "xpay_enabled": xpay_enabled,
        "recharge_products": [
            {"product_id": p.product_id, "amount": round(p.price_fen / 100, 2)}
            for p in wechat_xpay.recharge_products()
        ],
    }
