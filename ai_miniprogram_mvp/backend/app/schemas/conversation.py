"""会话（Conversation）相关 Pydantic 模型."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ConversationCreate(BaseModel):
    """创建会话请求体."""

    title: str | None = None
    skill_id: int | None = None


class ConversationOut(BaseModel):
    """会话输出模型."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None
    skill_id: int | None
    status: int
    created_at: datetime
    updated_at: datetime
