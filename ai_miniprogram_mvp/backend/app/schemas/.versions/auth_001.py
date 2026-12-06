"""认证相关 Pydantic 模型."""
from pydantic import BaseModel


class WxLoginRequest(BaseModel):
    """使用前端 wx.login 获取的 code 登录."""

    code: str


class WxLoginResponse(BaseModel):
    """登录成功返回的 JWT token 与用户信息."""

    access_token: str
    token_type: str = "bearer"
    user_id: int
    is_new_user: bool
