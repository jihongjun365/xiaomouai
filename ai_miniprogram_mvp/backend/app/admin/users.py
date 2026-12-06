"""运营管理后台：用户列表 / 详情（含积分余额与最近流水）."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.pagination import build_page_url
from app.admin.templating import templates
from app.core.admin_auth import require_admin
from app.db.session import get_db
from app.models.admin import AdminUser
from app.models.credit import CreditLedger
from app.models.user import User

router = APIRouter(prefix="/admin", tags=["运营后台-用户"])

PAGE_SIZE = 20


@router.get("/users", summary="用户列表")
async def list_users_page(
    request: Request,
    keyword: str | None = Query(default=None, description="按昵称或openid搜索"),
    page: int = Query(default=1, ge=1),
    current_admin: AdminUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """用户列表：分页展示，支持按昵称 / openid 关键词搜索。"""
    conditions = []
    if keyword:
        conditions.append(or_(User.nickname.ilike(f"%{keyword}%"), User.openid.ilike(f"%{keyword}%")))

    total = (await db.execute(select(func.count()).select_from(User).where(*conditions))).scalar_one()
    result = await db.execute(
        select(User)
        .where(*conditions)
        .order_by(User.created_at.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    )
    users = result.scalars().all()

    has_prev = page > 1
    has_next = page * PAGE_SIZE < total

    return templates.TemplateResponse(
        request,
        "users.html",
        {
            "current_admin": current_admin,
            "active_nav": "users",
            "users": users,
            "keyword": keyword or "",
            "page": page,
            "total": total,
            "has_prev": has_prev,
            "has_next": has_next,
            "prev_url": build_page_url("/admin/users", page - 1, keyword=keyword) if has_prev else None,
            "next_url": build_page_url("/admin/users", page + 1, keyword=keyword) if has_next else None,
        },
    )


@router.get("/users/{user_id}", summary="用户详情")
async def user_detail_page(
    request: Request,
    user_id: int,
    current_admin: AdminUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """用户详情：展示基础信息、当前积分余额，以及最近20条积分流水。"""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")

    ledger_result = await db.execute(
        select(CreditLedger)
        .where(CreditLedger.user_id == user_id)
        .order_by(CreditLedger.created_at.desc())
        .limit(20)
    )
    ledgers = ledger_result.scalars().all()

    return templates.TemplateResponse(
        request,
        "user_detail.html",
        {
            "current_admin": current_admin,
            "active_nav": "users",
            "user": user,
            "ledgers": ledgers,
        },
    )
