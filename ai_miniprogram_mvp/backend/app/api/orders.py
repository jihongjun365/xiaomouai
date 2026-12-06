"""订单与会员套餐路由：套餐列表、创建订单（含微信支付参数）、订单查询、支付回调、我的订单列表.

注意：`POST /api/pay/notify` 是微信支付服务器直接回调的地址，不能走 JWT 鉴权依赖
（微信服务器不会带小程序用户的 Authorization 头），它自己在 PaymentService.handle_pay_notify
里做回调签名校验（见该方法里的 `_verify_notify_signature`）。
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.plans import list_plans
from app.core.redis_client import get_redis
from app.db.session import get_db
from app.models.order import Order
from app.models.user import User
from app.schemas.common import Page
from app.schemas.order import OrderCreateIn, OrderCreateOut, OrderOut, PlanOut, WxPayParamsOut
from app.services.payment_service import (
    InvalidWxPayNotifySignatureError,
    OrderNotFoundError,
    PaymentService,
    PlanNotFoundError,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["支付订单"])


@router.get("/api/plans", response_model=list[PlanOut], summary="会员套餐列表")
async def get_plans() -> list[PlanOut]:
    """返回月卡/季卡/年卡三档会员套餐（名称、价格、赠送积分）。无需登录即可查看。"""
    return [
        PlanOut(
            plan_id=plan.plan_id,
            code=plan.code,
            name=plan.name,
            amount=plan.amount,
            amount_yuan=plan.amount_yuan,
            bonus_credits=plan.bonus_credits,
            period_days=plan.period_days,
        )
        for plan in list_plans()
    ]


@router.post("/api/orders", response_model=OrderCreateOut, summary="创建订单（会员购买）")
async def create_order(
    payload: OrderCreateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> OrderCreateOut:
    """创建一个待支付订单，并返回小程序 wx.requestPayment 所需的支付参数.

    PREVIEW_MODE=true 时返回的 pay_params 是占位值，前端应改用
    `POST /api/orders/{id}/mock-pay` 模拟支付成功，详见 README「支付订单模块」。
    """
    service = PaymentService(db, redis)
    try:
        order = await service.create_order(current_user.id, payload.plan_id)
    except PlanNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PLAN_NOT_FOUND", "message": "套餐不存在"},
        )

    try:
        pay_params = await service.build_wx_pay_params(order, current_user.openid)
    except Exception as exc:  # noqa: BLE001 - 需要把微信支付调用失败的原因透传给前端排查
        logger.exception("组装微信支付参数失败: order_id=%s", order.id)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "WX_PAY_ORDER_FAILED", "message": f"微信支付下单失败: {exc}"},
        )

    return OrderCreateOut(
        order=OrderOut.model_validate(order),
        pay_params=WxPayParamsOut(**pay_params),
        preview_mode=settings.preview_mode,
    )


@router.get("/api/orders/{order_id}", response_model=OrderOut, summary="查询订单状态")
async def get_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    """查询指定订单状态，前端支付完成后可轮询此接口确认是否到账（status 是否已变为 paid）."""
    result = await db.execute(select(Order).where(Order.id == order_id, Order.user_id == current_user.id))
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
    return OrderOut.model_validate(order)


@router.get("/api/orders", response_model=Page[OrderOut], summary="我的订单列表")
async def list_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Page[OrderOut]:
    """分页查询当前用户的订单历史."""
    total_result = await db.execute(
        select(func.count()).select_from(Order).where(Order.user_id == current_user.id)
    )
    total = total_result.scalar_one()

    result = await db.execute(
        select(Order)
        .where(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = result.scalars().all()
    return Page[OrderOut](items=[OrderOut.model_validate(i) for i in items], total=total, page=page, page_size=page_size)


@router.post("/api/pay/notify", summary="微信支付回调通知（微信服务器直接调用，不走JWT鉴权）")
async def pay_notify(
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> dict:
    """接收微信支付回调通知.

    必须读取**原始请求体字节**（而不是先被 FastAPI/Pydantic 解析再序列化回去）用于签名校验，
    因为微信服务器计算签名时用的就是它实际发出的原始字节，任何重新序列化都可能导致字节不完全
    一致从而验签失败（例如 key 顺序、空白字符差异）。
    """
    raw_body = await request.body()
    service = PaymentService(db, redis)
    try:
        result = await service.handle_pay_notify(raw_body, dict(request.headers))
    except InvalidWxPayNotifySignatureError:
        logger.warning("微信支付回调签名校验失败，拒绝处理")
        # 返回非 2xx，微信支付服务器会按退避策略重试；若持续失败请检查平台证书配置。
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "FAIL", "message": "签名校验失败"},
        )
    except Exception:  # noqa: BLE001 - 回调处理异常需要让微信重试，不能吞掉
        logger.exception("处理微信支付回调异常")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "FAIL", "message": "处理失败"},
        )
    return result


@router.post(
    "/api/orders/{order_id}/mock-pay",
    response_model=OrderOut,
    summary="【仅PREVIEW_MODE可用】模拟支付成功",
)
async def mock_pay(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> OrderOut:
    """本地预览专用：跳过真实微信支付，直接把订单置为 paid 并发放积分.

    !!! 仅在 PREVIEW_MODE=true 时可用，生产环境该接口必须被禁用或彻底删除 !!!
    （否则任何登录用户都可以免费把自己的订单标记为已支付，是严重的资金安全漏洞）。
    下面的 404 拦截是双重保险：即使这个路由意外注册到了生产服务上，非预览模式下也会直接拒绝。
    """
    if not settings.preview_mode:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

    result = await db.execute(select(Order).where(Order.id == order_id, Order.user_id == current_user.id))
    order = result.scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")

    service = PaymentService(db, redis)
    try:
        paid_order = await service.mock_pay(order_id)
    except OrderNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")
    return OrderOut.model_validate(paid_order)
