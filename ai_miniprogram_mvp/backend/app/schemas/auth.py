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


# --- 预览模式专用：模拟微信一键登录（仅 PREVIEW_MODE=true 时路由才会注册） ---
class PreviewLoginRequest(BaseModel):
    """浏览器 / 无微信环境下模拟"微信一键登录"的请求体。

    - account：演示账号标识（前端给的是"微信昵称"之类的人类可读字符串），
      后端用它生成**确定性** openid，同一个人重复登录始终落到同一个用户上。
    - nickname / avatar_url：可选，登录后写回用户资料，便于在"个人中心"看到效果。
    """

    account: str
    nickname: str | None = None
    avatar_url: str | None = None


class PreviewAccountOut(BaseModel):
    """演示账号信息（供登录页直接展示"选一个账号登录"）。"""

    account: str
    nickname: str
    avatar_emoji: str
    description: str
    openid: str
    exists: bool


class PreviewAccountListOut(BaseModel):
    """演示账号列表。"""

    accounts: list[PreviewAccountOut]
    hint: str
