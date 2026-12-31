"""统一计费：按次（per_use）与按等级订阅（subscription）两种模式。

网页导出端点与开放平台端点共用本模块：
  grant = check(session, user, tool_id)   # 事前校验，不足则抛 BillingError
  ...实际执行工具...
  consume(session, user, tool_id, grant)  # 事后扣减（扣余额 或 自增已用次数）

订阅按「工具」维度：每个 user+tool 一条 Entitlement。
  - free：终身 N 次（N=registry.tool_free_quota(tool)，按工具配置，默认 0），不做月度重置。
          视频号（video-download）恒为 0——仅付费可用（愿者上钩），不给免费试用。
  - 付费：有效期内每月重置 used；配额实时读 Plan（后台改动即时生效）；
          过期自动回落 free。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.i18n import display_name

from app.core import db as core_db
from app.core.db import (Entitlement, MembershipRecord, PayOrder, RechargeRecord,
                         User, get_plan)
from app.payment import wechat_xpay
from app.tools import registry


class BillingError(Exception):
    """计费校验失败（余额不足 / 次数用尽 / 未开通）。code 供上层映射 HTTP。"""

    def __init__(self, message: str, code: int = 402):
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class Grant:
    mode: str                 # per_use / subscription
    billing: str              # per_use / free / subscription（记入 UsageRecord）
    cost: float = 0.0         # per_use：本次扣费
    plan_code: str = ""       # subscription：命中的档位
    entitlement_id: Optional[int] = None
    daily_free: bool = False  # 本次走「非会员每日免费下载额度」（见 app/core/free_download.py）：
                              # 调用方据此跳过 OSS 存储费，否则「免费开放」名不副实


def _add_month(dt: datetime) -> datetime:
    """加一个自然月（用于月度重置的周期推进）。"""
    y, m = dt.year, dt.month + 1
    if m > 12:
        y, m = y + 1, 1
    day = min(dt.day, [31, 29 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 28,
                       31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1])
    return dt.replace(year=y, month=m, day=day)


def get_or_create_entitlement(
    session: Session, user_id: int, tool: str, *, commit: bool = True
) -> Entitlement:
    ent = session.exec(
        select(Entitlement).where(Entitlement.user_id == user_id, Entitlement.tool == tool)
    ).first()
    if not ent:
        ent = Entitlement(user_id=user_id, tool=tool, plan_code="free",
                          cycle_start=datetime.utcnow(), used=0)
        session.add(ent)
        if commit:
            session.commit()
        else:
            session.flush()
        session.refresh(ent)
    return ent


def _refresh_state(session: Session, ent: Entitlement) -> Entitlement:
    """惰性维护：付费过期回落 free；付费在有效期内做月度重置。"""
    now = datetime.utcnow()
    if ent.plan_code != "free":
        if ent.expire_at and now >= ent.expire_at:
            # 过期回落 free（保留终身免费额度为已用满，避免过期后又白嫖）
            ent.plan_code = "free"
            ent.period = "monthly"
            ent.status = "active"
            ent.used = 0
            ent.cycle_start = now
            ent.updated_at = now
            session.add(ent); session.commit(); session.refresh(ent)
        else:
            # 月度重置：把 cycle_start 推进到包含 now 的当前月窗口
            changed = False
            while now >= _add_month(ent.cycle_start):
                ent.cycle_start = _add_month(ent.cycle_start)
                ent.used = 0
                changed = True
            if changed:
                ent.updated_at = now
                session.add(ent); session.commit(); session.refresh(ent)
    return ent


def _active_all(session: Session, user_id: int) -> Optional[Entitlement]:
    """返回已生效的全平台VIP entitlement（tool='all'、不限次数、未过期），否则 None。

    不创建行——避免给免费用户凭空写一条 all 记录。
    """
    ent = session.exec(
        select(Entitlement).where(Entitlement.user_id == user_id, Entitlement.tool == "all")
    ).first()
    if not ent:
        return None
    ent = _refresh_state(session, ent)   # 过期会被回落成 free
    if ent.plan_code == "all":
        plan = get_plan(session, "all")
        if plan and (plan.is_unlimited or plan.monthly_quota < 0):
            return ent
    return None


def has_all_vip(session: Session, user_id: int) -> bool:
    """当前用户是否持有效「全平台VIP」（tool='all'、不限次数、未过期）。供门禁类接口复用。"""
    return _active_all(session, user_id) is not None


def active_membership(session: Session, user_id: int) -> Optional[Entitlement]:
    """当前生效的全平台VIP entitlement（含 expire_at），无则 None。供展示到期时间用。"""
    return _active_all(session, user_id)


def user_level(session: Session, user: User) -> str:
    """三级身份：
      - guest：未开通/会员已过期（等同游客，无下载与开放平台）
      - vip  ：会员有效但未开 SVIP（可提取文本，不能下载/开放平台）
      - svip ：会员有效 + is_svip 已开（可下载 + 用开放平台）

    管理员恒为 svip。会员一旦过期立即掉回 guest——即使 is_svip 仍开着也不再授予
    权限（规则：会员到期 = 游客）。
    """
    if getattr(user, "is_admin", False):
        return "svip"
    if not has_all_vip(session, user.id):
        return "guest"
    return "svip" if getattr(user, "is_svip", False) else "vip"


def entitlement_view(session: Session, user_id: int, tool: str) -> dict:
    """给前端/接口展示：当前档位、配额、已用、剩余、到期。全平台VIP 优先覆盖单平台。"""
    all_ent = _active_all(session, user_id)
    if all_ent is not None:
        plan = get_plan(session, "all")
        return {
            "tool": tool,
            "plan_code": "all",
            "plan_name": display_name(plan.name, plan.name_en, plan.code) if plan else display_name("全平台VIP"),
            "period": all_ent.period,
            "unlimited": True,
            "quota": -1,
            "used": 0,
            "remaining": -1,
            "expire_at": all_ent.expire_at.isoformat() if all_ent.expire_at else None,
        }
    ent = _refresh_state(session, get_or_create_entitlement(session, user_id, tool))
    plan = get_plan(session, ent.plan_code) or get_plan(session, "free")
    unlimited = bool(plan and (plan.is_unlimited or plan.monthly_quota < 0))
    if unlimited:
        quota = -1
    elif ent.plan_code == "free":
        quota = registry.tool_free_quota(tool)   # 免费额度按工具（视频号=0）
    else:
        quota = plan.monthly_quota if plan else 0
    remaining = -1 if unlimited else max(0, quota - ent.used)
    return {
        "tool": tool,
        "plan_code": ent.plan_code,
        "plan_name": display_name(plan.name, plan.name_en, plan.code) if plan else ent.plan_code,
        "period": ent.period,
        "unlimited": unlimited,
        "quota": quota,
        "used": ent.used,
        "remaining": remaining,
        "expire_at": ent.expire_at.isoformat() if ent.expire_at else None,
    }


def check(session: Session, user: User, tool_id: str) -> Grant:
    """事前校验，返回 Grant；不足抛 BillingError。"""
    mode = registry.tool_billing_mode(tool_id)
    if mode == "per_use":
        cost = registry.tool_price(tool_id)
        if user.balance + user.commission_balance < cost:
            raise BillingError(
                f"余额不足（需 {cost}，当前 {round(user.balance + user.commission_balance, 2)}），请先充值")
        return Grant(mode="per_use", billing="per_use", cost=cost)

    # subscription
    # 全平台VIP 优先：命中即对任一工具放行（不限次数）
    all_ent = _active_all(session, user.id)
    if all_ent is not None:
        return Grant(mode="subscription", billing="subscription",
                     plan_code="all", entitlement_id=all_ent.id)
    ent = _refresh_state(session, get_or_create_entitlement(session, user.id, tool_id))
    plan = get_plan(session, ent.plan_code) or get_plan(session, "free")
    unlimited = bool(plan and (plan.is_unlimited or plan.monthly_quota < 0))
    if unlimited:
        return Grant(mode="subscription", billing="subscription",
                     plan_code=ent.plan_code, entitlement_id=ent.id)
    # 免费额度按工具（视频号=0）；付费档读 Plan 配额
    quota = registry.tool_free_quota(tool_id) if ent.plan_code == "free" else (plan.monthly_quota if plan else 0)
    if ent.used >= quota:
        # 下载严格只给会员：免费次数用完不再提供「按次付费下载」兜底，直接提示开通会员。
        if ent.plan_code == "free":
            raise BillingError("下载需开通会员，请先开通会员后使用", code=402)
        raise BillingError(f"本月次数已用完（{quota} 次），请升级套餐或等待下月重置")
    billing = "free" if ent.plan_code == "free" else "subscription"
    return Grant(mode="subscription", billing=billing,
                 plan_code=ent.plan_code, entitlement_id=ent.id)


def consume(session: Session, user: User, tool_id: str, grant: Grant) -> None:
    """事后扣减：per_use 扣余额（先分销后真实）；subscription 自增已用。"""
    if grant.mode == "per_use":
        u = session.get(User, user.id)
        # 金额一律四舍五入到分：浮点累减会漂出 40.809999999999995 这种余额
        use_comm = round(min(u.commission_balance, grant.cost), 2)
        u.commission_balance = round(u.commission_balance - use_comm, 2)
        u.balance = round(u.balance - (grant.cost - use_comm), 2)
        session.add(u)
        session.commit()
        return
    # subscription
    if grant.entitlement_id is not None:
        ent = session.get(Entitlement, grant.entitlement_id)
        if ent:
            ent.used += 1
            ent.updated_at = datetime.utcnow()
            session.add(ent)
            session.commit()


def activate_subscription(session: Session, user_id: int, tool: str,
                          plan_code: str, period: str, *,
                          source: str = "paid", amount: float = 0.0,
                          order_no: str = "", commit: bool = True) -> Entitlement:
    """开通 / 续费订阅：同一档位且未过期 → 从原到期时间往后延长；换档位或已过期 → 从现在起算。

    每次开通都会在 membershiprecord 落一条流水（含本次起止时间），供后台审计与到期追溯。
    """
    now = datetime.utcnow()
    ent = get_or_create_entitlement(session, user_id, tool, commit=commit)
    months = 12 if period == "yearly" else 1
    # 再次购买同档位且未过期 = 续费，往后叠加时长；否则重新起算并重置计数
    renew = (ent.plan_code == plan_code and ent.expire_at is not None and ent.expire_at > now)
    start = ent.expire_at if renew else now   # 本次开通生效起点（续费=接在原到期后）
    exp = start
    for _ in range(months):
        exp = _add_month(exp)
    ent.plan_code = plan_code
    ent.period = period
    ent.expire_at = exp
    ent.status = "active"
    if not renew:
        ent.cycle_start = now
        ent.used = 0
    ent.updated_at = now
    session.add(ent)
    # 逐笔留痕：本次开通/续费的起止时间与来源
    plan = get_plan(session, plan_code)
    u = session.get(User, user_id)
    # 缴费自动开 SVIP（后台开关，默认关）：真实缴费开通/续费会员即置 is_svip=True。
    # 仅对真实付费来源生效（排除 test/admin/backfill 这些非缴费动作）。
    if u and not u.is_svip and source not in ("test", "admin", "backfill"):
        from app.core import settings_store as store
        if store.get_bool("paid_auto_svip", False):
            u.is_svip = True
            session.add(u)
    session.add(MembershipRecord(
        user_id=user_id, username=(u.username if u else ""),
        tool=tool, plan_code=plan_code, plan_name=(plan.name if plan else plan_code),
        period=period, action=("renew" if renew else "open"),
        source=source, amount=amount, order_no=order_no,
        start_at=start, expire_at=exp,
    ))
    if commit:
        session.commit()
    else:
        session.flush()
    session.refresh(ent)
    return ent


def _locked_xpay_order(session: Session, order_no: str) -> PayOrder:
    order = session.exec(
        select(PayOrder).where(PayOrder.order_no == order_no).with_for_update()
    ).first()
    if order is None:
        raise wechat_xpay.XPayError("虚拟支付订单不存在", 404)
    return order


def _lock_xpay_user(session: Session, user_id: int) -> User:
    user = session.exec(
        select(User).where(User.id == user_id).with_for_update()
    ).first()
    if user is None:
        raise wechat_xpay.XPayError("虚拟支付订单用户不存在")
    return user


def _amount_fen(amount: float) -> int:
    try:
        fen = Decimal(str(amount)) * 100
    except (InvalidOperation, ValueError):
        raise wechat_xpay.XPayError("虚拟支付订单金额无效") from None
    if not fen.is_finite() or fen != fen.to_integral_value():
        raise wechat_xpay.XPayError("虚拟支付订单金额无效")
    return int(fen)


def _validate_xpay_order(order: PayOrder):
    if order.method != "wx_xpay":
        raise wechat_xpay.XPayError("订单支付方式无效")
    if order.kind not in ("subscription", "recharge"):
        raise wechat_xpay.XPayError("订单类型无效")
    product = wechat_xpay.product_for(order.product_id)
    # 订单类型必须与商品类型一致：会员商品不能结算成充值，反之亦然
    if order.kind != product.kind:
        raise wechat_xpay.XPayError("订单类型无效")
    if product.kind == "recharge":
        # 充值商品的 plan/period 是空串，订单里也必须是空 —— 有值说明订单被改过
        if (order.tool, order.plan_code, order.period) != ("", "", ""):
            raise wechat_xpay.XPayError("订单商品配置无效")
    elif (order.tool, order.plan_code, order.period) != (
        product.plan, product.plan, product.period,
    ):
        raise wechat_xpay.XPayError("订单商品配置无效")
    # The environment persisted at order creation is historical payment data.
    # Live configuration may switch between sandbox and production before a
    # delayed delivery/refund arrives and must not invalidate the old order.
    if type(order.xpay_env) is not int or order.xpay_env not in (0, 1):
        raise wechat_xpay.XPayError("订单支付环境无效")
    if _amount_fen(order.amount) != product.price_fen:
        raise wechat_xpay.XPayError("订单金额与商品配置不一致")
    return product


def _credit_xpay_recharge(session: Session, order: PayOrder, user: User) -> None:
    """充值发货：加余额 + 记一条充值流水 + 给上线返佣。

    与虎皮椒 / JSAPI 那两条充值通道走的是同一套入账口径（见 app/api/main.py 的
    _settle 与 _pay_commission），后台的收入统计、分销结算因此不用为虚拟支付另开一套。
    """
    # 延迟导入避开 core → api 的模块级反向依赖；wx_miniapp._settle 也是这么做的。
    from app.api.main import _pay_commission

    user.balance = round(user.balance + order.amount, 2)
    session.add(user)
    session.add(RechargeRecord(user_id=user.id, amount=order.amount, method="wx_xpay",
                               note=f"微信虚拟支付 {order.order_no}"))
    _pay_commission(session, user, order.amount)


def settle_xpay_order(
    session: Session, order_no: str, provider_id: str, paid_fen: int
) -> PayOrder:
    """锁定并发放一笔 XPay 订单（会员开通 或 余额充值）；终态回调不会重复发货。"""
    try:
        if not core_db.xpay_transaction_uniqueness_ready():
            raise wechat_xpay.XPayError("虚拟支付交易唯一性校验未就绪", 503)
        order = _locked_xpay_order(session, order_no)
        product = _validate_xpay_order(order)
        user = _lock_xpay_user(session, order.user_id)
        if type(paid_fen) is not int or paid_fen != product.price_fen:
            raise wechat_xpay.XPayError("支付金额与商品配置不一致")
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise wechat_xpay.XPayError("支付交易标识无效")
        provider_id = provider_id.strip()

        if order.status in ("paid", "refunded"):
            claimed_transaction = order.xpay_transaction_id or order.provider_id
            if claimed_transaction != provider_id:
                raise wechat_xpay.XPayError("支付交易标识不匹配")
            session.commit()
            return order
        if order.status != "pending":
            raise wechat_xpay.XPayError("订单状态无效")

        legacy_claim = (
            PayOrder.xpay_transaction_id.is_(None)
            & (PayOrder.method == "wx_xpay")
            & PayOrder.status.in_(("pending", "paid", "refunded"))
            & (PayOrder.provider_id != "")
            & (PayOrder.provider_id == provider_id)
        )
        claimed_order = session.exec(select(PayOrder).where(
            PayOrder.id != order.id,
            (PayOrder.xpay_transaction_id == provider_id) | legacy_claim,
        ).with_for_update()).first()
        if claimed_order is not None:
            raise wechat_xpay.XPayError("支付交易标识已被使用")
        order.xpay_transaction_id = provider_id
        session.add(order)
        session.flush()
        delivered_at = datetime.utcnow()
        if product.kind == "recharge":
            # 充值没有权益区间，entitlement_start_at / expire_at 保持为空
            _credit_xpay_recharge(session, order, user)
        else:
            activate_subscription(
                session, order.user_id, product.plan, product.plan, product.period,
                source="wx_xpay", amount=order.amount, order_no=order.order_no,
                commit=False,
            )
            records = list(session.exec(select(MembershipRecord).where(
                MembershipRecord.order_no == order.order_no,
                MembershipRecord.source == "wx_xpay",
            )).all())
            if len(records) != 1 or records[0].expire_at is None:
                raise wechat_xpay.XPayError("订单权益记录无效")
            record = records[0]
            order.entitlement_start_at = record.start_at
            order.entitlement_expire_at = record.expire_at
        order.status = "paid"
        order.provider_id = provider_id
        order.paid_at = delivered_at
        order.delivered_at = delivered_at
        session.add(order)
        session.commit()
        return order
    except IntegrityError:
        session.rollback()
        raise wechat_xpay.XPayError("支付交易标识已被使用") from None
    except Exception:
        session.rollback()
        raise


def _reverse_xpay_recharge(session: Session, order: PayOrder, user: User) -> None:
    """充值退款：把这笔钱从余额里扣回来。

    余额可能已经花掉了 —— 这时**扣到 0 为止**，不把余额做成负数：负余额会把账号卡死
    （所有按量计费的工具都用不了），而虚拟支付的退款只能由商户在微信后台手动发起，
    不存在用户自助刷单的路径，风险与代价不对等。少扣的部分写进流水备注，运营能对出来。

    返佣不回收：上线的佣金余额可能早就用掉了，倒扣同样会做出负数。
    这类情况按人工处理，不在回调里自动做。
    """
    balance = round(user.balance, 2)
    deducted = round(min(max(balance, 0.0), order.amount), 2)
    shortfall = round(order.amount - deducted, 2)
    user.balance = round(balance - deducted, 2)
    session.add(user)
    note = f"微信虚拟支付退款 {order.order_no}"
    if shortfall > 0:
        note += f"（余额不足，实扣 ¥{deducted:g}，差 ¥{shortfall:g}）"
    # 负数流水 = 退款，与充值流水同表，后台账目能直接对上
    session.add(RechargeRecord(user_id=user.id, amount=-deducted, method="wx_xpay", note=note))


def refund_xpay_order(
    session: Session, order_no: str, now: Optional[datetime] = None
) -> PayOrder:
    """撤销一笔已发货的 XPay 订单：会员按精确区间回收，充值按金额扣回余额。"""
    try:
        order = _locked_xpay_order(session, order_no)
        product = _validate_xpay_order(order)
        user = _lock_xpay_user(session, order.user_id)
        if order.status == "refunded":
            session.commit()
            return order
        if order.status != "paid":
            raise wechat_xpay.XPayError("订单尚未支付")
        if now is None:
            now = datetime.utcnow()
        if not isinstance(now, datetime):
            raise wechat_xpay.XPayError("退款处理时间无效")

        if product.kind == "recharge":
            _reverse_xpay_recharge(session, order, user)
            order.status = "refunded"
            order.refunded_at = now
            session.add(order)
            session.commit()
            return order

        records = list(session.exec(select(MembershipRecord).where(
            MembershipRecord.order_no == order.order_no,
            MembershipRecord.source == "wx_xpay",
            MembershipRecord.user_id == order.user_id,
            MembershipRecord.tool == product.plan,
            MembershipRecord.plan_code == product.plan,
        )).all())
        if len(records) != 1:
            raise wechat_xpay.XPayError("订单权益记录无效")
        record = records[0]
        if record.expire_at is None or record.expire_at <= record.start_at:
            raise wechat_xpay.XPayError("订单权益记录无效")

        entitlement = session.exec(select(Entitlement).where(
            Entitlement.user_id == order.user_id,
            Entitlement.tool == product.plan,
        ).with_for_update()).first()
        if (
            entitlement is None
            or entitlement.plan_code != product.plan
            or entitlement.expire_at is None
        ):
            raise wechat_xpay.XPayError("当前订单权益状态无效")

        current_chain_start = session.exec(select(MembershipRecord).where(
            MembershipRecord.user_id == order.user_id,
            MembershipRecord.tool == product.plan,
            MembershipRecord.plan_code == product.plan,
            MembershipRecord.action == "open",
        ).order_by(MembershipRecord.id.desc())).first()
        if current_chain_start is None:
            raise wechat_xpay.XPayError("当前订单权益链无效")

        if record.id >= current_chain_start.id:
            contribution = record.expire_at - record.start_at
            entitlement.expire_at = max(now, entitlement.expire_at - contribution)
            entitlement.updated_at = now
            session.add(entitlement)
        order.status = "refunded"
        order.refunded_at = now
        session.add(order)
        session.commit()
        return order
    except Exception:
        session.rollback()
        raise


def subscription_price(session: Session, plan_code: str, period: str) -> float:
    """套餐应付金额：月付=monthly_price；年付=monthly_price*12*annual_discount。"""
    plan = get_plan(session, plan_code)
    if not plan:
        raise BillingError("套餐不存在", code=404)
    if plan.monthly_price <= 0:
        raise BillingError("免费套餐无需支付", code=400)
    if period == "yearly":
        return round(plan.monthly_price * 12 * plan.annual_discount, 2)
    return round(plan.monthly_price, 2)
