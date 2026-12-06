"""个人中心 - 作品管理路由."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.work import Work
from app.schemas.common import Page
from app.schemas.work import WorkOut

router = APIRouter(prefix="/api/works", tags=["个人中心"])


@router.get("", response_model=Page[WorkOut], summary="我的作品列表")
async def list_works(
    type: str | None = Query(default=None, description="按作品类型筛选，如 text / image / article"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Page[WorkOut]:
    """分页查询当前用户的作品，支持按类型筛选."""
    conditions = [Work.user_id == current_user.id, Work.is_deleted.is_(False)]
    if type:
        conditions.append(Work.type == type)

    total_result = await db.execute(select(func.count()).select_from(Work).where(*conditions))
    total = total_result.scalar_one()

    result = await db.execute(
        select(Work)
        .where(*conditions)
        .order_by(Work.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = result.scalars().all()
    return Page[WorkOut](items=list(items), total=total, page=page, page_size=page_size)


@router.delete("/{work_id}", status_code=status.HTTP_204_NO_CONTENT, summary="删除作品")
async def delete_work(
    work_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """软删除指定作品（仅允许删除自己的作品）."""
    result = await db.execute(select(Work).where(Work.id == work_id, Work.user_id == current_user.id))
    work = result.scalar_one_or_none()
    if work is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="作品不存在")
    work.is_deleted = True
    await db.commit()
