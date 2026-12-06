"""积分账本路由：余额查询、流水查询."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.credit import CreditLedger
from app.models.user import User
from app.schemas.common import Page
from app.schemas.credit import BalanceOut, LedgerOut

router = APIRouter(prefix="/api/credits", tags=["积分账本"])


@router.get("/balance", response_model=BalanceOut, summary="查询积分余额")
async def get_balance(current_user: User = Depends(get_current_user)) -> BalanceOut:
    """返回当前用户的可用积分余额."""
    return BalanceOut(user_id=current_user.id, credit_balance=current_user.credit_balance)


@router.get("/ledger", response_model=Page[LedgerOut], summary="查询积分流水")
async def get_ledger(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Page[LedgerOut]:
    """分页查询当前用户的积分流水（结算 / 释放 / 充值等）."""
    total_result = await db.execute(
        select(func.count()).select_from(CreditLedger).where(CreditLedger.user_id == current_user.id)
    )
    total = total_result.scalar_one()

    result = await db.execute(
        select(CreditLedger)
        .where(CreditLedger.user_id == current_user.id)
        .order_by(CreditLedger.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = result.scalars().all()
    return Page[LedgerOut](items=list(items), total=total, page=page, page_size=page_size)
