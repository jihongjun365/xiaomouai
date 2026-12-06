"""消息（Message）相关 Pydantic 模型."""
from typing import Any

from pydantic import BaseModel


class MessageCreate(BaseModel):
    """发送消息请求体，支持传入技能ID与风格参数."""

    content: str
    skill_id: int | None = None
    style_params: dict[str, Any] | None = None
