"""运营管理后台：登录 / 登出路由.

网页表单登录场景，使用服务端签发的会话Cookie（见 `app/core/admin_auth.py`），不是JWT。
"""
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.templating import templates
from app.core.admin_auth import create_session_cookie_value, require_admin, verify_password
from app.core.config import settings
from app.db.session import get_db
from app.models.admin import AdminUser

router = APIRouter(prefix="/admin", tags=["运营后台-登录"])


@router.get("/login", summary="管理后台登录页")
async def login_page(request: Request) -> templates.TemplateResponse:
    """展示登录表单。已登录状态下访问直接跳转到概览页，避免重复登录造成困惑。"""
    token = request.cookies.get(settings.admin_session_cookie_name)
    if token:
        from app.core.admin_auth import verify_session_cookie_value

        if verify_session_cookie_value(token) is not None:
            return RedirectResponse(url="/admin/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(request, "login.html", {"error": None})


@router.post("/login", summary="管理后台登录处理")
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db),
) -> templates.TemplateResponse:
    """校验用户名密码，成功则签发会话Cookie并跳转到概览页；失败原样返回登录页并提示错误。

    出于安全考虑，用户名不存在和密码错误返回同一句提示（"用户名或密码错误"），
    不向外暴露"这个用户名到底存不存在"这类可被用来枚举账号的信息。
    """
    result = await db.execute(select(AdminUser).where(AdminUser.username == username))
    admin = result.scalar_one_or_none()

    if admin is None or not admin.is_active or not verify_password(password, admin.password_hash):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "用户名或密码错误"},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token = create_session_cookie_value(admin.id, admin.username, admin.role)
    response = RedirectResponse(url="/admin/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key=settings.admin_session_cookie_name,
        value=token,
        max_age=settings.admin_session_expire_minutes * 60,
        httponly=True,  # 禁止JS读取，防XSS窃取会话
        secure=settings.admin_cookie_force_secure or settings.env == "production",  # 生产环境仅HTTPS下发送
        samesite="lax",  # 防CSRF：跨站请求（如第三方网站的表单/图片）不会带上这个Cookie
        path="/admin",  # 仅作用于管理后台路径，不会被 /api 下的任何响应读取或覆盖
    )
    return response


@router.post("/logout", summary="管理后台登出")
async def logout_submit(current_admin: AdminUser = Depends(require_admin)) -> RedirectResponse:
    """登出：清除会话Cookie并跳回登录页。

    当前是无状态签名Cookie方案（见 `app/core/admin_auth.py` 顶部说明），登出只能让浏览器
    删除本地Cookie，不能让服务端"提前吊销"这个尚未过期的签名——这是选型时已知的权衡。
    """
    response = RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(settings.admin_session_cookie_name, path="/admin")
    return response
