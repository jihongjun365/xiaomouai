"""用户相关 Pydantic 模型."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserOut(BaseModel):
    """当前用户信息输出模型."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    openid: str
    # 对外展示用的独立数字ID，不等于数据库自增主键 id，详见 models/user.py 中字段注释。
    digital_id: str
    nickname: str | None = None
    avatar_url: str | None = None
    credit_balance: int
    created_at: datetime
