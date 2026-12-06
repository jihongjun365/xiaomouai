"""通用 FastAPI 依赖，包括 JWT 鉴权依赖，供各路由模块复用.

鉴权有两档，**只在预览模式（PREVIEW_MODE=true）下**才会启用第二档：

1. 标准档：`Authorization: Bearer <JWT>`，与生产环境完全一致；
2. 预览档（`X-Preview-Account: <演示账号>`）：仅在 `PREVIEW_MODE=true` 时生效。
   用于"浏览器里根本存不住 token"的场景——预览面板是第三方 iframe，浏览器可能直接
   拦截 localStorage，导致登录接口虽然返回了 JWT，但下一次请求就取不到 token，
   表现为「登录成功了却一直 401、看起来像登录不上」。

   这一档只认 `app/api/auth.py` 里预置的演示账号（preview-demo-a / preview-demo-b），
   用它的确定性 openid 查已有用户；账号不存在时直接 401，引导前端走一次 preview-login。

生产环境（PREVIEW_MODE=false）时第二档完全不生效，因为：
- `settings.preview_mode` 为假，函数第一步就返回 None；
- 演示账号接口本身也返回 404，不可能有正常用户走到这里。
"""
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)

# 预览模式下用于"免 token 鉴权"的请求头名（与前端 utils/request.ts 保持一致）。
PREVIEW_ACCOUNT_HEADER = "x-preview-account"


async def _resolve_preview_account_user(request: Request, db: AsyncSession) -> User | None:
    """预览模式专用：按 `X-Preview-Account` 头解析出演示账号对应的用户。

    非预览模式、或请求头缺失、或账号不存在时返回 None（由调用方决定返回 401）。
    """
    if not settings.preview_mode:
        return None

    account = (request.headers.get(PREVIEW_ACCOUNT_HEADER) or "").strip()
    if not account:
        return None

    # 只接受 app/api/auth.py 里声明的演示账号，避免被当成"任意 openid 任意登录"的后门。
    from app.api.auth import PREVIEW_ACCOUNTS, _preview_openid  # 局部导入，避免循环依赖

    allowed = {item["account"] for item in PREVIEW_ACCOUNTS}
    if account not in allowed:
        return None

    result = await db.execute(select(User).where(User.openid == _preview_openid(account)))
    return result.scalar_one_or_none()


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """从 `Authorization: Bearer <token>` 头中解析并返回当前登录用户.

    供其他接口以 `current_user: User = Depends(get_current_user)` 的方式复用。
    预览模式下额外支持 `X-Preview-Account` 兜底（见模块文档），生产环境不生效。
    """
    if credentials is None:
        # 没有 Bearer token：预览模式下尝试演示账号兜底
        preview_user = await _resolve_preview_account_user(request, db)
        if preview_user is not None:
            return preview_user
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少认证信息")

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        # token 失效：同样给预览模式一次兜底机会，而不是直接把用户踢到登录页
        preview_user = await _resolve_preview_account_user(request, db)
        if preview_user is not None:
            return preview_user
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="token无效或已过期")

    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="token无效")

    result = await db.execute(select(User).where(User.id == int(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        # token 指向的用户不存在（例如本地重建了 preview.db），预览模式下按演示账号恢复
        preview_user = await _resolve_preview_account_user(request, db)
        if preview_user is not None:
            return preview_user
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    return user
