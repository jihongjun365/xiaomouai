"""运营管理后台：内容审核日志列表（分页、按direction/audit_result筛选）.

重点展示被拒绝（audit_result == "reject"）的记录内容，方便运营人工复核。
"""
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.pagination import build_page_url
from app.admin.templating import templates
from app.core.admin_auth import require_admin
from app.db.session import get_db
from app.models.admin import AdminUser
from app.models.audit import ContentAuditLog

router = APIRouter(prefix="/admin", tags=["运营后台-审核日志"])

PAGE_SIZE = 30
VALID_DIRECTIONS = {"input", "output"}
VALID_AUDIT_RESULTS = {"pass", "reject", "review"}


@router.get("/audit-logs", summary="内容审核日志列表")
async def list_audit_logs_page(
    request: Request,
    direction: str | None = Query(default=None, description="input/output"),
    audit_result: str | None = Query(default=None, description="pass/reject/review"),
    page: int = Query(default=1, ge=1),
    current_admin: AdminUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """审核日志列表：按时间倒序，支持按方向/审核结果筛选；被拒绝记录在模板里高亮展示。"""
    conditions = []
    if direction and direction in VALID_DIRECTIONS:
        conditions.append(ContentAuditLog.direction == direction)
    if audit_result and audit_result in VALID_AUDIT_RESULTS:
        conditions.append(ContentAuditLog.audit_result == audit_result)

    total = (
        await db.execute(select(func.count()).select_from(ContentAuditLog).where(*conditions))
    ).scalar_one()
    result = await db.execute(
        select(ContentAuditLog)
        .where(*conditions)
        .order_by(ContentAuditLog.created_at.desc())
        .offset((page - 1) * PAGE_SIZE)
        .limit(PAGE_SIZE)
    )
    logs = result.scalars().all()

    has_prev = page > 1
    has_next = page * PAGE_SIZE < total

    return templates.TemplateResponse(
        request,
        "audit_logs.html",
        {
            "current_admin": current_admin,
            "active_nav": "audit_logs",
            "logs": logs,
            "direction": direction or "",
            "audit_result": audit_result or "",
            "valid_directions": sorted(VALID_DIRECTIONS),
            "valid_audit_results": sorted(VALID_AUDIT_RESULTS),
            "page": page,
            "total": total,
            "has_prev": has_prev,
            "has_next": has_next,
            "prev_url": (
                build_page_url("/admin/audit-logs", page - 1, direction=direction, audit_result=audit_result)
                if has_prev
                else None
            ),
            "next_url": (
                build_page_url("/admin/audit-logs", page + 1, direction=direction, audit_result=audit_result)
                if has_next
                else None
            ),
        },
    )
