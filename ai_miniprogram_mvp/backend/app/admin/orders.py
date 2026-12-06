"""运营管理后台：订单列表（分页、按状态筛选）/ 订单详情."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.pagination import build_page_url
from app.admin.templating import templates
from app.core.admin_auth import require_admin
from app.db.session import get_db
from app.models.admin import AdminUser
from app.models.order import Order

router = APIRouter(prefix="/admin", tags=["运营后台-订单"])

PAGE_SIZE = 20
VALID_STATUSES = {"pending", "paid", "closed", "refunded"}


@router.get("/orders", summary="订单列表")
async def list_orders_page(
    request: Request,
    status_filter: str | None = Query(default=None, alias="status", description="pending/paid/closed/refunded"),
    page: int = Query(default=1, ge=1),
    current_admin: AdminUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """订单列表：按创建时间倒序，支持按状态筛选；金额以"元"展示（库内按分存储）。"""
    conditions = []
    if status_filter and status_filter in VALID_STATUSES:
        conditions.append(Order.status == status_filter)

    total = (await db.execute(select(func.count()).select_from(Order).where(*conditions))).scalar_one()
    result = await db.execute(
        select(Order)
        .where(*conditions)
        .order_by(Order.created_at.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    )
    orders = result.scalars().all()

    has_prev = page > 1
    has_next = page * PAGE_SIZE < total

    return templates.TemplateResponse(
        request,
        "orders.html",
        {
            "current_admin": current_admin,
            "active_nav": "orders",
            "orders": orders,
            "status_filter": status_filter or "",
            "valid_statuses": sorted(VALID_STATUSES),
            "page": page,
            "total": total,
            "has_prev": has_prev,
            "has_next": has_next,
            "prev_url": build_page_url("/admin/orders", page - 1, status=status_filter) if has_prev else None,
            "next_url": build_page_url("/admin/orders", page + 1, status=status_filter) if has_next else None,
        },
    )


@router.get("/orders/{order_id}", summary="订单详情")
async def order_detail_page(
    request: Request,
    order_id: int,
    current_admin: AdminUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """订单详情页。"""
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="订单不存在")

    return templates.TemplateResponse(
        request,
        "order_detail.html",
        {
            "current_admin": current_admin,
            "active_nav": "orders",
            "order": order,
        },
    )
