"""运营管理后台：概览仪表盘.

展示核心指标卡片：用户总数、今日新增用户、今日对话数、今日积分消耗总量、
待人工复核的内容审核拒绝记录数、今日订单数与金额。
"""
from datetime import datetime, time

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.templating import templates
from app.core.admin_auth import require_admin
from app.db.session import get_db
from app.models.admin import AdminUser
from app.models.audit import ContentAuditLog
from app.models.conversation import Conversation
from app.models.credit import CreditLedger
from app.models.order import Order
from app.models.user import User

router = APIRouter(prefix="/admin", tags=["运营后台-仪表盘"])


@router.get("/dashboard", summary="运营后台概览")
async def dashboard_page(
    request: Request,
    current_admin: AdminUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """汇总展示运营关心的当日核心指标。

    "今日"统一按服务器本地时间的 00:00:00 到当前时刻计算，用 Python 端算好的
    `datetime` 边界去过滤，避免 MySQL / SQLite 两种数据库方言在日期函数上的写法差异。
    """
    today_start = datetime.combine(datetime.now().date(), time.min)

    total_users = (await db.execute(select(func.count()).select_from(User))).scalar_one()

    new_users_today = (
        await db.execute(
            select(func.count()).select_from(User).where(User.created_at >= today_start)
        )
    ).scalar_one()

    conversations_today = (
        await db.execute(
            select(func.count()).select_from(Conversation).where(Conversation.created_at >= today_start)
        )
    ).scalar_one()

    # CreditLedger.type == "settle" 对应正式扣费流水，amount 为负数（减少余额），
    # 这里取绝对值展示为"消耗量"，更符合运营直觉。
    settle_sum = (
        await db.execute(
            select(func.coalesce(func.sum(CreditLedger.amount), 0)).where(
                CreditLedger.type == "settle", CreditLedger.created_at >= today_start
            )
        )
    ).scalar_one()
    credit_consumed_today = abs(settle_sum or 0)

    # ContentAuditLog 模型没有"是否已人工处理"的状态字段，这里用"全部拒绝记录数"
    # 近似表示"需要运营关注/复核"的数量；如果后续要精确区分"已读/未读"，需要给模型加字段。
    pending_reject_count = (
        await db.execute(
            select(func.count()).select_from(ContentAuditLog).where(ContentAuditLog.audit_result == "reject")
        )
    ).scalar_one()

    orders_today_count = (
        await db.execute(select(func.count()).select_from(Order).where(Order.created_at >= today_start))
    ).scalar_one()

    # 金额只统计已支付（status == "paid"）的订单，待支付订单还没有真实收到钱，
    # 不应该计入"今日订单金额"；Order.amount 单位是分，展示时换算成元。
    orders_today_amount_fen = (
        await db.execute(
            select(func.coalesce(func.sum(Order.amount), 0)).where(
                Order.status == "paid", Order.created_at >= today_start
            )
        )
    ).scalar_one()

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "current_admin": current_admin,
            "active_nav": "dashboard",
            "total_users": total_users,
            "new_users_today": new_users_today,
            "conversations_today": conversations_today,
            "credit_consumed_today": credit_consumed_today,
            "pending_reject_count": pending_reject_count,
            "orders_today_count": orders_today_count,
            "orders_today_amount_yuan": (orders_today_amount_fen or 0) / 100,
        },
    )
