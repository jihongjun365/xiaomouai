"""运营管理后台：技能管理（列表 / 新建 / 上下架），复用已有 Skill 模型."""
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.pagination import build_page_url
from app.admin.templating import templates
from app.core.admin_auth import require_admin
from app.db.session import get_db
from app.models.admin import AdminUser
from app.models.skill import Skill

router = APIRouter(prefix="/admin", tags=["运营后台-技能管理"])

PAGE_SIZE = 20


@router.get("/skills", summary="技能管理列表")
async def list_skills_page(
    request: Request,
    page: int = Query(default=1, ge=1),
    current_admin: AdminUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """技能列表：按创建时间倒序展示全部技能（含已下架），上下架状态一目了然。"""
    total = (await db.execute(select(func.count()).select_from(Skill))).scalar_one()
    result = await db.execute(
        select(Skill).order_by(Skill.created_at.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)
    )
    skills = result.scalars().all()

    has_prev = page > 1
    has_next = page * PAGE_SIZE < total

    return templates.TemplateResponse(
        request,
        "skills.html",
        {
            "current_admin": current_admin,
            "active_nav": "skills",
            "skills": skills,
            "page": page,
            "total": total,
            "has_prev": has_prev,
            "has_next": has_next,
            "prev_url": build_page_url("/admin/skills", page - 1) if has_prev else None,
            "next_url": build_page_url("/admin/skills", page + 1) if has_next else None,
        },
    )


@router.post("/skills/create", summary="新建技能")
async def create_skill_submit(
    name: str = Form(...),
    category: str = Form(...),
    description: str = Form(default=""),
    prompt_template: str = Form(...),
    current_admin: AdminUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    """新建一个技能，默认上架（is_active=True）、热度从0开始。"""
    skill = Skill(
        name=name.strip(),
        category=category.strip(),
        description=description.strip() or None,
        prompt_template=prompt_template,
        popularity=0,
        is_active=True,
    )
    db.add(skill)
    await db.commit()
    return RedirectResponse(url="/admin/skills", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/skills/{skill_id}/toggle-status", summary="技能上架/下架")
async def toggle_skill_status(
    skill_id: int,
    current_admin: AdminUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    """切换技能的上架/下架状态（`is_active`取反）。下架后小程序端的技能广场检索不会再返回它。"""
    skill = (await db.execute(select(Skill).where(Skill.id == skill_id))).scalar_one_or_none()
    if skill is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="技能不存在")

    skill.is_active = not skill.is_active
    await db.commit()
    return RedirectResponse(url="/admin/skills", status_code=status.HTTP_303_SEE_OTHER)
