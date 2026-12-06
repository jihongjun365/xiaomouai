"""技能广场路由：检索、开启/关闭、我的技能."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.redis_client import get_redis
from app.db.session import get_db
from app.models.skill import Skill, UserSkill
from app.models.user import User
from app.schemas.common import Page
from app.schemas.skill import SkillOut, SkillToggleResponse

router = APIRouter(prefix="/api/skills", tags=["技能广场"])


@router.get("", response_model=Page[SkillOut], summary="技能检索")
async def list_skills(
    keyword: str | None = Query(default=None, description="按名称关键词搜索"),
    category: str | None = Query(default=None, description="按分类筛选"),
    sort: str = Query(default="popularity", pattern="^(popularity|created_at)$", description="排序方式"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> Page[SkillOut]:
    """支持关键词、分类、排序（热度/时间）的技能分页检索."""
    conditions = [Skill.is_active.is_(True)]
    if keyword:
        conditions.append(Skill.name.ilike(f"%{keyword}%"))
    if category:
        conditions.append(Skill.category == category)

    order_col = Skill.popularity.desc() if sort == "popularity" else Skill.created_at.desc()

    total_result = await db.execute(select(func.count()).select_from(Skill).where(*conditions))
    total = total_result.scalar_one()

    result = await db.execute(
        select(Skill).where(*conditions).order_by(order_col).offset((page - 1) * page_size).limit(page_size)
    )
    items = result.scalars().all()
    return Page[SkillOut](items=list(items), total=total, page=page, page_size=page_size)


@router.get("/mine", response_model=list[SkillOut], summary="我的已开启技能")
async def my_skills(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Skill]:
    """返回当前用户已开启的技能列表."""
    result = await db.execute(
        select(Skill)
        .join(UserSkill, UserSkill.skill_id == Skill.id)
        .where(UserSkill.user_id == current_user.id, UserSkill.enabled.is_(True))
    )
    return list(result.scalars().all())


@router.post("/{skill_id}/toggle", response_model=SkillToggleResponse, summary="开启/关闭技能")
async def toggle_skill(
    skill_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> SkillToggleResponse:
    """开启或关闭一个技能.

    使用 Redis 分布式锁 + 数据库事务校验当前已开启技能数量是否超过上限
    （settings.max_enabled_skills_per_user，默认10个），防止并发请求绕过限制。
    """
    skill_result = await db.execute(select(Skill).where(Skill.id == skill_id, Skill.is_active.is_(True)))
    skill = skill_result.scalar_one_or_none()
    if skill is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="技能不存在")

    lock = redis.lock(f"lock:user_skills:{current_user.id}", timeout=10, blocking_timeout=5)
    acquired = await lock.acquire()
    if not acquired:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="操作过于频繁，请重试")

    try:
        existing_result = await db.execute(
            select(UserSkill).where(UserSkill.user_id == current_user.id, UserSkill.skill_id == skill_id)
        )
        user_skill = existing_result.scalar_one_or_none()

        if user_skill is not None and user_skill.enabled:
            # 当前已开启 -> 关闭
            user_skill.enabled = False
            await db.commit()
            return SkillToggleResponse(skill_id=skill_id, enabled=False)

        # 当前未开启（不存在记录，或记录存在但 enabled=False） -> 尝试开启，先校验数量上限
        count_result = await db.execute(
            select(func.count())
            .select_from(UserSkill)
            .where(UserSkill.user_id == current_user.id, UserSkill.enabled.is_(True))
        )
        enabled_count = count_result.scalar_one()
        if enabled_count >= settings.max_enabled_skills_per_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "SKILL_LIMIT_EXCEEDED",
                    "message": f"已开启技能数量不能超过{settings.max_enabled_skills_per_user}个",
                },
            )

        if user_skill is None:
            user_skill = UserSkill(user_id=current_user.id, skill_id=skill_id, enabled=True)
            db.add(user_skill)
        else:
            user_skill.enabled = True
        await db.commit()
        return SkillToggleResponse(skill_id=skill_id, enabled=True)
    except HTTPException:
        await db.rollback()
        raise
    except Exception:
        await db.rollback()
        raise
    finally:
        await lock.release()
