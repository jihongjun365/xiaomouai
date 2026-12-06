"""认证相关路由：微信小程序登录."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import WxLoginRequest, WxLoginResponse
from app.services.wx_service import wx_service

router = APIRouter(prefix="/api/auth", tags=["认证"])


@router.post("/wx-login", response_model=WxLoginResponse, summary="微信小程序登录")
async def wx_login(payload: WxLoginRequest, db: AsyncSession = Depends(get_db)) -> WxLoginResponse:
    """用前端 wx.login 获取的 code 换取 openid，创建或查找用户并签发 JWT token."""
    session_info = await wx_service.code2session(payload.code)
    openid = session_info["openid"]

    result = await db.execute(select(User).where(User.openid == openid))
    user = result.scalar_one_or_none()
    is_new_user = False
    if user is None:
        # 新用户赠送初始积分，具体额度及活动规则按产品需求调整。
        user = User(openid=openid, unionid=session_info.get("unionid"), credit_balance=100)
        db.add(user)
        await db.commit()
        await db.refresh(user)
        is_new_user = True

    token = create_access_token(subject=str(user.id))
    return WxLoginResponse(access_token=token, user_id=user.id, is_new_user=is_new_user)
